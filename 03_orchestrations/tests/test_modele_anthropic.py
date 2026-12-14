"""Le branchement natif d'Anthropic : traduction, blocs de réflexion renvoyés tels quels, cache et
palier comptés (cadrage du 2026-10-29, §7). Aucun appel réel : un faux serveur rend les réponses."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import anyio
import httpx2
import pytest
from jsonschema import Draft202012Validator
from orchestrations import modele as module_modele
from orchestrations import modele_anthropic
from orchestrations.agent_seul import Bilan, boucle, ecrire_sortie, outil_openai
from orchestrations.modele import ConfigurationModele, ContexteDepasse, Modele, lire_ecritures, lire_usage

RACINE = Path(__file__).resolve().parents[2]
SCHEMA_SORTIE = json.loads((RACINE / "01_contrats" / "sortie_candidat.schema.json").read_text(encoding="utf-8"))

SIGNEE = {"type": "thinking", "thinking": "", "signature": "sig-1"}


def _configuration(**changements: Any) -> ConfigurationModele:
    valeurs: dict[str, Any] = {
        "role": "agent",
        "api": "anthropic",
        "modele": "claude-essai",
        "adresse": "https://api.anthropic.example",
        "cle_env": None,
        "parametres": {"max_tokens": 128_000, "cache_control": {"type": "ephemeral"}},
        "raisonnement_renvoye": None,
        "delai_appel_secondes": 5,
        "tours_max": 5,
    }
    return ConfigurationModele(**(valeurs | changements))


def _usage(reste: int = 10, lus: int = 0, ecrits: int = 0, sortie: int = 5) -> dict[str, Any]:
    return {
        "input_tokens": reste,
        "cache_read_input_tokens": lus,
        "cache_creation_input_tokens": ecrits,
        "output_tokens": sortie,
    }


def _message(contenu: list[dict[str, Any]], fin: str, usage: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "claude-essai-20261007",
        "content": contenu,
        "stop_reason": fin,
        "usage": usage or _usage(),
    }


def _appel_outil(identifiant: str = "toolu_1") -> dict[str, Any]:
    return {"type": "tool_use", "id": identifiant, "name": "lister_boites", "input": {"dossier": "été"}}


type Reponses = list[tuple[int, dict[str, Any], dict[str, str]]]


def _serveur(reponses: Reponses, recues: list[httpx2.Request]) -> Callable[[httpx2.Request], httpx2.Response]:
    def repondre(requete: httpx2.Request) -> httpx2.Response:
        recues.append(requete)
        statut, corps, entetes = reponses.pop(0)
        return httpx2.Response(statut, json=corps, headers=entetes)

    return repondre


OUTILS = [outil_openai("lister_boites", "Liste les boîtes.", {"type": "object", "properties": {"dossier": {}}})]


def test_l_aller_traduit_consigne_outils_appels_et_resultats() -> None:
    messages = [
        {"role": "system", "content": "Consigne."},
        {"role": "user", "content": "Énoncé."},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {"id": "t1", "type": "function", "function": {"name": "a", "arguments": '{"x": 1}'}},
                {"id": "t2", "type": "function", "function": {"name": "b", "arguments": "illisible"}},
            ],
        },
        {"role": "tool", "tool_call_id": "t1", "content": "un"},
        {"role": "tool", "tool_call_id": "t2", "content": ""},
    ]
    parametres = {"max_tokens": 1000, "cache_control": {"type": "ephemeral"}, "tool_choice": "auto"}
    corps = modele_anthropic.corps("claude-essai", messages, OUTILS, parametres, [])
    assert corps["system"] == "Consigne."
    assert corps["tools"] == [
        {
            "name": "lister_boites",
            "description": "Liste les boîtes.",
            "input_schema": {"type": "object", "properties": {"dossier": {}}},
        }
    ]
    assert (corps["max_tokens"], corps["cache_control"], corps["tool_choice"]) == (
        1000,
        {"type": "ephemeral"},
        {"type": "auto"},
    )
    assert "temperature" not in corps
    assert corps["messages"] == [
        {"role": "user", "content": [{"type": "text", "text": "Énoncé."}]},
        {
            "role": "assistant",
            "content": [
                {"type": "tool_use", "id": "t1", "name": "a", "input": {"x": 1}},
                {"type": "tool_use", "id": "t2", "name": "b", "input": {}},
            ],
        },
        {
            "role": "user",
            "content": [
                {"type": "tool_result", "tool_use_id": "t1", "content": "un"},
                {"type": "tool_result", "tool_use_id": "t2"},
            ],
        },
    ]


def test_le_retour_traduit_texte_appels_fin_et_usage() -> None:
    donnees = _message(
        [SIGNEE, {"type": "text", "text": "Je regarde."}, _appel_outil()],
        "tool_use",
        _usage(reste=7, lus=90_000, ecrits=20_000, sortie=40),
    )
    tour, rendue = modele_anthropic.traduire_reponse(donnees, palier=100_000)
    choix = rendue["choices"][0]
    assert choix["finish_reason"] == "tool_calls"
    assert choix["message"]["content"] == "Je regarde."
    assert choix["message"]["tool_calls"] == [
        {
            "id": "toolu_1",
            "type": "function",
            "function": {"name": "lister_boites", "arguments": '{"dossier": "été"}'},
        }
    ]
    assert "reasoning_content" not in choix["message"]  # bloc vide par défaut : rien à raconter
    assert rendue["model"] == "claude-essai-20261007"
    assert lire_usage(rendue["usage"]) == (110_007, 90_000, 40)
    assert lire_ecritures(rendue["usage"]) == 20_000
    assert rendue["usage"][modele_anthropic.PALIER_DEPASSE] is True
    assert tour.contenu[0] == SIGNEE and tour.appels == ("toolu_1",)


@pytest.mark.parametrize(
    ("fin", "attendue"),
    [("end_turn", "stop"), ("max_tokens", "length"), ("refusal", "refusal"), ("tool_use", "tool_calls")],
)
def test_les_raisons_de_fin_se_traduisent(fin: str, attendue: str) -> None:
    _, rendue = modele_anthropic.traduire_reponse(_message([{"type": "text", "text": "x"}], fin), None)
    assert rendue["choices"][0]["finish_reason"] == attendue
    assert modele_anthropic.PALIER_DEPASSE not in rendue["usage"]


def test_une_ecriture_au_cache_d_une_heure_rend_la_part_ecrite_inconnue() -> None:
    usage = _usage(ecrits=500) | {"cache_creation": {"ephemeral_5m_input_tokens": 0, "ephemeral_1h_input_tokens": 500}}
    assert lire_ecritures(modele_anthropic.traduire_usage(usage, None)) == "?"


def test_les_blocs_de_reflexion_reviennent_tels_quels_au_tour_suivant() -> None:
    """Le cœur du branchement : l'API refuse un bloc de réflexion modifié ou perdu."""
    recues: list[httpx2.Request] = []
    premier = _message([SIGNEE, _appel_outil()], "tool_use")
    second = _message(
        [{"type": "thinking", "thinking": "", "signature": "sig-2"}, {"type": "text", "text": "Fait."}], "end_turn"
    )
    serveur = _serveur([(200, premier, {}), (200, second, {})], recues)

    class Outils:
        async def lister(self) -> list[dict[str, Any]]:
            return OUTILS

        async def appeler(self, nom: str, arguments: dict[str, Any]) -> tuple[str, bool]:
            return "contact@calorelle.example", False

    async def tourner() -> Bilan:
        async with Modele(_configuration(), "cle-secrete", transport=httpx2.MockTransport(serveur)) as modele:
            return await boucle(
                "Énoncé.", "Consigne.", Outils(), modele, _configuration(), lambda _: None, lambda _: None
            )

    bilan = anyio.run(tourner)
    assert (bilan.fin, bilan.appels_modele) == ("termine", 2)
    assert str(recues[0].url) == "https://api.anthropic.example/v1/messages"
    assert recues[0].headers["x-api-key"] == "cle-secrete"
    assert recues[0].headers["anthropic-version"] == modele_anthropic.VERSION_API
    assert "authorization" not in recues[0].headers
    corps = json.loads(recues[1].content)
    assert corps["messages"][1] == {"role": "assistant", "content": [SIGNEE, _appel_outil()]}
    assert corps["messages"][2]["content"] == [
        {"type": "tool_result", "tool_use_id": "toolu_1", "content": "contact@calorelle.example"}
    ]
    assert corps["system"] == "Consigne." and corps["cache_control"] == {"type": "ephemeral"}


def test_un_tour_vide_rejoue_ne_decale_pas_les_tours_gardes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(module_modele, "ATTENTES_SECONDES", (0.0, 0.0))
    recues: list[httpx2.Request] = []
    vide = _message([{"type": "thinking", "thinking": "", "signature": "perdue"}], "end_turn")
    bon = _message([SIGNEE, _appel_outil()], "tool_use")
    fin = _message([{"type": "text", "text": "Fait."}], "end_turn")
    serveur = _serveur([(200, vide, {}), (200, bon, {}), (200, fin, {})], recues)

    async def appeler() -> dict[str, Any]:
        async with Modele(_configuration(), None, transport=httpx2.MockTransport(serveur)) as modele:
            premiere = await modele.repondre([{"role": "user", "content": "Énoncé."}], OUTILS)
            message = premiere["choices"][0]["message"]
            historique = [
                {"role": "user", "content": "Énoncé."},
                {"role": "assistant", "content": message["content"], "tool_calls": message["tool_calls"]},
                {"role": "tool", "tool_call_id": "toolu_1", "content": "ok"},
            ]
            return await modele.repondre(historique, OUTILS)

    assert anyio.run(appeler)["choices"][0]["message"]["content"] == "Fait."
    assert json.loads(recues[2].content)["messages"][1]["content"] == [SIGNEE, _appel_outil()]


def test_un_contexte_plein_est_un_contexte_depasse_et_garde_l_usage() -> None:
    serveur = _serveur([(200, _message([], "model_context_window_exceeded", _usage(sortie=3)), {})], [])

    async def appeler() -> None:
        async with Modele(_configuration(), None, transport=httpx2.MockTransport(serveur)) as modele:
            await modele.repondre([{"role": "user", "content": "Énoncé."}], [])

    with pytest.raises(ContexteDepasse) as erreur:
        anyio.run(appeler)
    assert lire_usage(erreur.value.usages_perdus[-1]) == (10, 0, 3)


def test_l_attente_demandee_par_retry_after_est_respectee(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(module_modele, "ATTENTES_SECONDES", (2.0, 10.0))
    attentes: list[float] = []

    async def dormir(secondes: float) -> None:
        attentes.append(secondes)

    monkeypatch.setattr(anyio, "sleep", dormir)
    reponses: Reponses = [
        (429, {"type": "error"}, {"retry-after": "30"}),
        (200, _message([{"type": "text", "text": "ok"}], "end_turn"), {}),
    ]
    serveur = _serveur(reponses, [])

    async def appeler() -> dict[str, Any]:
        async with Modele(_configuration(), None, transport=httpx2.MockTransport(serveur)) as modele:
            return await modele.repondre([{"role": "user", "content": "Énoncé."}], [])

    assert anyio.run(appeler)["choices"][0]["message"]["content"] == "ok"
    assert attentes == [0.0, 30.0]
    assert module_modele.attente_imposee("9999") == module_modele.ATTENTE_IMPOSEE_MAX_SECONDES
    assert module_modele.attente_imposee("demain") == 0.0


def test_l_attente_imposee_vaut_aussi_pour_une_api_compatible_openai(monkeypatch: pytest.MonkeyPatch) -> None:
    """OpenCode Go annonce un retry-after sur ses 429 (52 482 s pour LongCat 2.5 Free le 2026-11-14) :
    le banc l'attend, plafonné, au lieu de réessayer après dix secondes."""
    monkeypatch.setattr(module_modele, "ATTENTES_SECONDES", (2.0, 10.0))
    attentes: list[float] = []

    async def dormir(secondes: float) -> None:
        attentes.append(secondes)

    monkeypatch.setattr(anyio, "sleep", dormir)
    reponses: Reponses = [
        (429, {"error": {"type": "rate_limit_error"}}, {"retry-after": "52482"}),
        (200, {"choices": [{"message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}]}, {}),
    ]
    serveur = _serveur(reponses, [])

    async def appeler() -> dict[str, Any]:
        configuration = _configuration(api="openai", parametres={})
        async with Modele(configuration, None, transport=httpx2.MockTransport(serveur)) as modele:
            return await modele.repondre([{"role": "user", "content": "Énoncé."}], [])

    assert anyio.run(appeler)["choices"][0]["message"]["content"] == "ok"
    assert attentes == [0.0, module_modele.ATTENTE_IMPOSEE_MAX_SECONDES]


def test_le_bilan_compte_l_ecriture_en_cache_et_le_palier(tmp_path: Path) -> None:
    bilan = Bilan(role="agent", fin="termine", appels_modele=2)
    bilan.ajouter_usage(modele_anthropic.traduire_usage(_usage(reste=5, lus=0, ecrits=60_000, sortie=10), 100_000))
    bilan.ajouter_usage(modele_anthropic.traduire_usage(_usage(reste=5, lus=60_000, ecrits=50_000, sortie=20), 100_000))
    jetons = bilan.jetons()
    assert (jetons["entree"], jetons["entree_en_cache"], jetons["entree_ecrite_en_cache"], jetons["sortie"]) == (
        170_010,
        60_000,
        110_000,
        30,
    )
    assert jetons["au_dela_du_palier"] == {
        "entree": 110_005,
        "entree_en_cache": 60_000,
        "entree_ecrite_en_cache": 50_000,
        "sortie": 20,
    }
    chemin = tmp_path / "sortie.json"
    ecrire_sortie(chemin, bilan)
    valide: Callable[[Any], bool] = Draft202012Validator(SCHEMA_SORTIE).is_valid  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    assert valide(json.loads(chemin.read_text(encoding="utf-8")))


def test_un_bilan_sans_anthropic_garde_ses_trois_comptes() -> None:
    bilan = Bilan(role="agent", appels_modele=1)
    bilan.ajouter_usage({"prompt_tokens": 50, "completion_tokens": 7, "prompt_cache_hit_tokens": 40})
    assert bilan.jetons() == {"entree": 50, "entree_en_cache": 40, "sortie": 7}


def test_une_configuration_d_api_inconnue_est_refusee(tmp_path: Path) -> None:
    chemin = tmp_path / "mauvaise.yaml"
    valeurs = dict(vars(_configuration())) | {"api": "autre"}
    chemin.write_text(json.dumps(valeurs), encoding="utf-8")
    with pytest.raises(ValueError, match="api inconnue"):
        module_modele.lire_configuration(chemin)


def test_un_message_vide_du_client_part_avec_un_contenu() -> None:
    """τ²-bench de Haiku, 2026-10-29 : le client simulé a répondu par une chaîne vide, que l'API refuse."""
    messages = [
        {"role": "user", "content": "Bonjour."},
        {"role": "assistant", "content": "Que puis-je faire ?"},
        {"role": "user", "content": ""},
    ]
    corps = modele_anthropic.corps("claude-essai", messages, [], {}, [])
    assert corps["messages"][-1] == {
        "role": "user",
        "content": [{"type": "text", "text": modele_anthropic.MESSAGE_VIDE}],
    }
