"""Agent seul : la boucle entre le modèle et les outils, avec un modèle et des outils simulés."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import anyio
import httpx2
import pytest
from jsonschema import Draft202012Validator
from orchestrations import modele as module_modele
from orchestrations.agent_seul import CONSIGNE, Bilan, boucle, ecrire_sortie, outil_openai
from orchestrations.modele import (
    ConfigurationModele,
    ContexteDepasse,
    DelaiAppelDepasse,
    ErreurModele,
    Modele,
    cle_api,
    lire_configuration,
    lire_usage,
    refus_de_contexte,
)

RACINE = Path(__file__).resolve().parents[2]
CONFIGURATIONS = RACINE / "03_orchestrations" / "src" / "orchestrations" / "configurations"
SCHEMA_SORTIE = json.loads((RACINE / "01_contrats" / "sortie_candidat.schema.json").read_text(encoding="utf-8"))


def _configuration(**changements: Any) -> ConfigurationModele:
    valeurs: dict[str, Any] = {
        "role": "agent",
        "modele": "modele-essai",
        "adresse": "http://modele.essai/v1",
        "cle_env": None,
        "parametres": {},
        "raisonnement_renvoye": None,
        "delai_appel_secondes": 5,
        "tours_max": 5,
    }
    return ConfigurationModele(**(valeurs | changements))


def _reponse(message: dict[str, Any], usage: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"model": "modele-annonce", "choices": [{"message": message}], "usage": usage or {}}


def _appel(nom: str, arguments: str, identifiant: str = "a1") -> dict[str, Any]:
    return {"id": identifiant, "type": "function", "function": {"name": nom, "arguments": arguments}}


class ModeleScripte:
    """Rend les réponses prévues, dans l'ordre, et garde une copie des messages reçus."""

    def __init__(self, reponses: Sequence[dict[str, Any] | Exception]) -> None:
        self._reponses = list(reponses)
        self.recus: list[list[dict[str, Any]]] = []

    async def repondre(self, messages: list[dict[str, Any]], outils: list[dict[str, Any]]) -> dict[str, Any]:
        self.recus.append([dict(m) for m in messages])
        reponse = self._reponses.pop(0)
        if isinstance(reponse, Exception):
            raise reponse
        return reponse


class OutilsSimules:
    def __init__(self) -> None:
        self.appels: list[tuple[str, dict[str, Any]]] = []

    async def lister(self) -> list[dict[str, Any]]:
        return [outil_openai("lister_boites", "Liste les boîtes.", {"type": "object", "properties": {}})]

    async def appeler(self, nom: str, arguments: dict[str, Any]) -> tuple[str, bool]:
        self.appels.append((nom, arguments))
        return ("outil inconnu", True) if nom != "lister_boites" else ("contact@calorelle.example", False)


RECITS: list[str] = []


def _tourner(modele: ModeleScripte, configuration: ConfigurationModele) -> tuple[Bilan, OutilsSimules, list[Bilan]]:
    outils, notes = OutilsSimules(), list[Bilan]()

    async def executer() -> Bilan:
        return await boucle("Énoncé.", "Consigne.", outils, modele, configuration, notes.append, RECITS.append)

    return anyio.run(executer), outils, notes


def test_l_agent_appelle_l_outil_puis_rend_la_main() -> None:
    modele = ModeleScripte(
        [
            _reponse(
                {"content": None, "tool_calls": [_appel("lister_boites", "{}")]},
                {"prompt_tokens": 300, "completion_tokens": 20},
            ),
            _reponse({"content": "Une boîte : contact@."}, {"prompt_tokens": 340, "completion_tokens": 12}),
        ]
    )
    bilan, outils, notes = _tourner(modele, _configuration())
    assert (bilan.fin, bilan.appels_modele, bilan.entree, bilan.sortie, bilan.entree_en_cache) == (
        "termine",
        2,
        640,
        32,
        "?",
    )
    assert outils.appels == [("lister_boites", {})]
    second = modele.recus[1]
    assert [m["role"] for m in second] == ["system", "user", "assistant", "tool"]
    assert second[3] == {"role": "tool", "tool_call_id": "a1", "content": "contact@calorelle.example"}
    assert notes[-1].fin == "termine"


def test_un_refus_et_des_arguments_illisibles_reviennent_au_modele_comme_erreurs() -> None:
    appels = [_appel("supprimer", "{}", "a1"), _appel("lister_boites", "{pas du json", "a2")]
    modele = ModeleScripte([_reponse({"content": None, "tool_calls": appels}), _reponse({"content": "Fini."})])
    _, outils, _ = _tourner(modele, _configuration())
    retours = [m["content"] for m in modele.recus[1] if m["role"] == "tool"]
    assert retours == ["Erreur : outil inconnu", "Erreur : arguments illisibles, un objet JSON est attendu"]
    assert outils.appels == [("supprimer", {})]


@pytest.mark.parametrize(("renvoye", "attendu"), [(None, False), ("reasoning_content", True)])
def test_le_raisonnement_n_est_renvoye_que_si_la_configuration_le_demande(renvoye: str | None, attendu: bool) -> None:
    pense = {"content": None, "reasoning": "Je liste.", "tool_calls": [_appel("lister_boites", "{}")]}
    modele = ModeleScripte([_reponse(pense), _reponse({"content": "Fini."})])
    _tourner(modele, _configuration(raisonnement_renvoye=renvoye))
    tour = modele.recus[1][2]
    assert ("reasoning_content" in tour) is attendu
    assert "reasoning" not in tour


def test_les_blocs_thinking_d_un_contenu_ne_sont_pas_renvoyes_dans_un_champ() -> None:
    # L'API de Mistral rend le raisonnement en blocs thinking du contenu et refuse reasoning_content en
    # entrée (HTTP 422, 2026-12-14) : le contenu recopié tel quel le porte déjà.
    blocs = [
        {"type": "thinking", "thinking": [{"type": "text", "text": "Je liste."}]},
        {"type": "text", "text": "Voyons."},
    ]
    pense = {"content": blocs, "tool_calls": [_appel("lister_boites", "{}")]}
    modele = ModeleScripte([_reponse(pense), _reponse({"content": "Fini."})])
    _tourner(modele, _configuration(raisonnement_renvoye="reasoning_content"))
    tour = modele.recus[1][2]
    assert "reasoning_content" not in tour
    assert tour["content"] == blocs


def test_la_limite_de_tours_arrete_la_boucle() -> None:
    boucle_sans_fin = [_reponse({"content": None, "tool_calls": [_appel("lister_boites", "{}")]}) for _ in range(3)]
    bilan, _, _ = _tourner(ModeleScripte(boucle_sans_fin), _configuration(tours_max=3))
    assert (bilan.fin, bilan.appels_modele) == ("tours_max", 3)


def test_une_panne_du_modele_finit_en_erreur_et_garde_la_consommation() -> None:
    premiere = _reponse(
        {"content": None, "tool_calls": [_appel("lister_boites", "{}")]}, {"prompt_tokens": 100, "completion_tokens": 5}
    )
    bilan, _, _ = _tourner(ModeleScripte([premiere, ErreurModele("HTTP 503")]), _configuration())
    assert (bilan.fin, bilan.detail, bilan.entree) == ("erreur", "HTTP 503", 100)


VLLM_TROP_LONG = (
    "This model's maximum context length is 40960 tokens. However, you requested 41234 tokens "
    "(41234 in the messages, 0 in the completion). Please reduce the length of the messages or completion."
)


def test_un_contexte_depasse_finit_sous_son_arret_et_garde_la_consommation() -> None:
    """Choix T3 du cadrage du 2026-10-14 : un échec de l'agent, sous un arrêt à part, pas une panne."""
    premiere = _reponse(
        {"content": None, "tool_calls": [_appel("lister_boites", "{}")]}, {"prompt_tokens": 100, "completion_tokens": 5}
    )
    trop_long = ContexteDepasse(f"HTTP 400 : {VLLM_TROP_LONG}")
    bilan, _, _ = _tourner(ModeleScripte([premiere, trop_long]), _configuration())
    assert (bilan.fin, bilan.entree) == ("contexte_depasse", 100)
    assert "maximum context length" in (bilan.detail or "")


@pytest.mark.parametrize(("parametres", "fin"), [({}, "contexte_depasse"), ({"max_tokens": 4096}, "termine")])
def test_un_tour_coupe_faute_de_place_est_un_contexte_depasse(parametres: dict[str, Any], fin: str) -> None:
    """Essai de Qwen du 2026-10-18 : sans plafond de sortie, vLLM laisse le tour écrire jusqu'à remplir
    le contexte, puis le coupe (fin length), sans appel d'outil ; ce n'est pas une réponse finale."""
    coupe = _reponse({"content": None}, {"prompt_tokens": 28609, "completion_tokens": 12351})
    coupe["choices"][0]["finish_reason"] = "length"
    bilan, _, _ = _tourner(ModeleScripte([coupe]), _configuration(parametres=parametres))
    assert bilan.fin == fin
    if fin == "contexte_depasse":
        assert "fin length" in (bilan.detail or "") and "12351 jetons écrits" in (bilan.detail or "")


@pytest.mark.parametrize(
    ("statut", "texte", "attendu"),
    [
        (400, json.dumps({"object": "error", "message": VLLM_TROP_LONG, "code": 400}), True),
        (400, "The decoder prompt (length 41234) is longer than the maximum model length of 40960.", True),
        (400, json.dumps({"error": {"code": "context_length_exceeded"}}), True),
        (400, json.dumps({"erreur": "outil mal décrit"}), False),
        (500, VLLM_TROP_LONG, False),
    ],
)
def test_le_refus_d_une_conversation_trop_longue_se_reconnait(statut: int, texte: str, attendu: bool) -> None:
    assert refus_de_contexte(statut, texte) is attendu


def test_le_client_leve_un_contexte_depasse_sans_reessayer() -> None:
    recues: list[httpx2.Request] = []

    def refuser(requete: httpx2.Request) -> httpx2.Response:
        recues.append(requete)
        return httpx2.Response(400, json={"object": "error", "message": VLLM_TROP_LONG, "code": 400})

    async def appeler() -> None:
        async with Modele(_configuration(), None, transport=httpx2.MockTransport(refuser)) as modele:
            await modele.repondre([{"role": "user", "content": "Bonjour"}], [])

    with pytest.raises(ContexteDepasse, match="maximum context length"):
        anyio.run(appeler)
    assert len(recues) == 1


def test_un_appel_trop_lent_finit_en_delai_depasse_sans_reessayer() -> None:
    """Choix S1 du cadrage du second Qwen local : un appel qui dépasse son délai est un échec de
    l'agent, sous son arrêt, et ne se rejoue pas."""
    recues: list[httpx2.Request] = []

    def trop_lent(requete: httpx2.Request) -> httpx2.Response:
        recues.append(requete)
        raise httpx2.ReadTimeout("lecture trop longue", request=requete)

    async def appeler() -> None:
        async with Modele(_configuration(), None, transport=httpx2.MockTransport(trop_lent)) as modele:
            await modele.repondre([{"role": "user", "content": "Bonjour"}], [])

    with pytest.raises(DelaiAppelDepasse, match="pas de réponse en"):
        anyio.run(appeler)
    assert len(recues) == 1
    premiere = _reponse(
        {"content": None, "tool_calls": [_appel("lister_boites", "{}")]}, {"prompt_tokens": 100, "completion_tokens": 5}
    )
    bilan, _, _ = _tourner(ModeleScripte([premiere, DelaiAppelDepasse("pas de réponse en 900 s")]), _configuration())
    assert (bilan.fin, bilan.entree) == ("delai_depasse", 100)


def test_la_sortie_respecte_son_contrat(tmp_path: Path) -> None:
    bilan = Bilan(role="agent", fin="termine", appels_modele=2, entree=640, entree_en_cache="?", sortie=32)
    bilan.modeles_renvoyes.add("modele-annonce")
    chemin = tmp_path / "sortie.json"
    ecrire_sortie(chemin, bilan)
    donnees = json.loads(chemin.read_text(encoding="utf-8"))
    # Les annotations de jsonschema laissent is_valid partiellement inconnu, comme dans ease.chargement.
    valide: Callable[[Any], bool] = Draft202012Validator(SCHEMA_SORTIE).is_valid  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    assert valide(donnees)
    assert donnees["modeles_renvoyes"] == {"agent": "modele-annonce"}
    assert not (tmp_path / "sortie.json.tmp").exists()


@pytest.mark.parametrize(
    ("usage", "attendu"),
    [
        ({"prompt_tokens": 50, "completion_tokens": 7, "prompt_tokens_details": {"cached_tokens": 30}}, (50, 30, 7)),
        ({"prompt_tokens": 50, "completion_tokens": 7, "prompt_cache_hit_tokens": 40}, (50, 40, 7)),
        ({"prompt_tokens": 50, "completion_tokens": 7, "prompt_tokens_details": None}, (50, "?", 7)),
        (None, ("?", "?", "?")),
    ],
    ids=["openai", "deepseek", "vllm", "absent"],
)
def test_l_usage_se_lit_dans_les_formats_des_fournisseurs(usage: Any, attendu: tuple[Any, Any, Any]) -> None:
    assert lire_usage(usage) == attendu


def test_le_client_reessaie_apres_une_panne_passagere_et_envoie_les_parametres(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(module_modele, "ATTENTES_SECONDES", (0.0, 0.0))
    recues: list[httpx2.Request] = []
    statuts = [503, 200]

    def repondre(requete: httpx2.Request) -> httpx2.Response:
        recues.append(requete)
        statut = statuts.pop(0)
        return httpx2.Response(statut, json=_reponse({"content": "ok"}) if statut == 200 else {"erreur": "occupé"})

    configuration = _configuration(parametres={"temperature": 0.2})

    async def appeler() -> dict[str, Any]:
        async with Modele(configuration, "cle-secrete", transport=httpx2.MockTransport(repondre)) as modele:
            return await modele.repondre([{"role": "user", "content": "Bonjour"}], [])

    assert anyio.run(appeler)["choices"][0]["message"]["content"] == "ok"
    corps = json.loads(recues[-1].content)
    assert (len(recues), corps["temperature"], "tools" in corps) == (2, 0.2, False)
    assert str(recues[-1].url) == "http://modele.essai/v1/chat/completions"
    assert recues[-1].headers["Authorization"] == "Bearer cle-secrete"


def _corps_envoye(configuration: ConfigurationModele) -> dict[str, Any]:
    recues: list[httpx2.Request] = []

    def repondre(requete: httpx2.Request) -> httpx2.Response:
        recues.append(requete)
        return httpx2.Response(200, json=_reponse({"content": "ok"}))

    async def appeler() -> None:
        async with Modele(configuration, None, transport=httpx2.MockTransport(repondre)) as modele:
            await modele.repondre([{"role": "user", "content": "Bonjour"}], [])

    anyio.run(appeler)
    return json.loads(recues[-1].content)


def test_la_graine_est_le_numero_de_la_repetition_quand_la_configuration_la_demande(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("POA_REPETITION", "3")
    assert _corps_envoye(_configuration(graine_par_repetition=True))["seed"] == 3
    assert "seed" not in _corps_envoye(_configuration())


def test_une_graine_demandee_sans_numero_de_repetition_est_refusee(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("POA_REPETITION", raising=False)
    with pytest.raises(ValueError, match="POA_REPETITION"):
        _corps_envoye(_configuration(graine_par_repetition=True))


def _vide(ecrits: int) -> dict[str, Any]:
    """Un tour vide comme chez DeepInfra : fin stop, ni réponse ni appel, des jetons écrits."""
    return {
        "choices": [{"message": {"content": "", "reasoning_content": "x", "tool_calls": []}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 100, "completion_tokens": ecrits},
    }


def _en_blocs(pensee: str, reponse: str) -> dict[str, Any]:
    """Une réponse de l'API de Mistral pour zai-glm-5-3 : le contenu en blocs typés, le
    raisonnement dans les blocs thinking (appel direct du 2026-11-24)."""
    return {
        "choices": [
            {
                "message": {
                    "content": [
                        {
                            "type": "thinking",
                            "thinking": [{"type": "text", "text": pensee}],
                            "closed": True,
                        },
                        {"type": "text", "text": reponse},
                    ],
                    "tool_calls": [],
                },
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 100, "completion_tokens": 40},
    }


def test_une_reponse_en_blocs_est_une_reponse_pas_un_tour_vide() -> None:
    """Les six runs du 2026-11-24 contre l'API de Mistral finissaient tous en erreur technique :
    le contenu en blocs de zai-glm-5-3 n'était jamais lu comme une réponse."""
    RECITS.clear()
    bilan, _, _ = _tourner(ModeleScripte([_en_blocs("Je réponds.", "bonjour")]), _configuration())
    assert bilan.fin == "termine"
    assert RECITS == ["--- tour 1 (fin stop, 40 jetons écrits) ---\nraisonnement :\nJe réponds.\nréponse :\nbonjour"]


def test_un_contenu_en_blocs_sans_texte_reste_un_tour_vide() -> None:
    assert module_modele.tour_vide(_en_blocs("Je cherche.", ""))


def _client(reponses: list[dict[str, Any]]) -> Callable[[httpx2.Request], httpx2.Response]:
    return lambda requete: httpx2.Response(200, json=reponses.pop(0))


def test_un_tour_vide_se_rejoue_et_ses_jetons_restent_comptes(monkeypatch: pytest.MonkeyPatch) -> None:
    """JOURNAL, entrée 120 : gpt-oss-120b chez DeepInfra perdait l'appel d'outil d'un tour sur deux."""
    monkeypatch.setattr(module_modele, "ATTENTES_SECONDES", (0.0, 0.0))
    bon = _reponse({"content": "Fait."}, usage={"prompt_tokens": 100, "completion_tokens": 20})
    bon["choices"][0]["finish_reason"] = "stop"
    reponses = [_vide(60), bon]

    async def appeler() -> dict[str, Any]:
        async with Modele(_configuration(), None, transport=httpx2.MockTransport(_client(reponses))) as modele:
            return await modele.repondre([{"role": "user", "content": "Bonjour"}], [])

    rendue = anyio.run(appeler)
    assert rendue[module_modele.TOURS_VIDES] == [{"prompt_tokens": 100, "completion_tokens": 60}]
    bilan = Bilan(role="agent")
    bilan.compter(rendue)
    assert (bilan.appels_modele, bilan.entree, bilan.sortie) == (1, 200, 80)


def test_trois_tours_vides_font_une_erreur_technique_comptee(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(module_modele, "ATTENTES_SECONDES", (0.0, 0.0))
    reponses = [_vide(60), _vide(70), _vide(80)]

    class ClientVide:
        async def repondre(self, messages: list[dict[str, Any]], outils: list[dict[str, Any]]) -> dict[str, Any]:
            async with Modele(_configuration(), None, transport=httpx2.MockTransport(_client(reponses))) as modele:
                return await modele.repondre(messages, outils)

    outils, notes = OutilsSimules(), list[Bilan]()

    async def executer() -> Bilan:
        return await boucle("Énoncé.", "Consigne.", outils, ClientVide(), _configuration(), notes.append, RECITS.append)

    bilan = anyio.run(executer)
    assert bilan.fin == "erreur" and "tour vide" in (bilan.detail or "")
    assert (bilan.entree, bilan.sortie) == (300, 210)


def test_une_requete_refusee_par_l_api_n_est_pas_reessayee() -> None:
    recues: list[httpx2.Request] = []

    def refuser(requete: httpx2.Request) -> httpx2.Response:
        recues.append(requete)
        return httpx2.Response(400, json={"erreur": "outil mal décrit"})

    async def appeler() -> None:
        async with Modele(_configuration(), None, transport=httpx2.MockTransport(refuser)) as modele:
            await modele.repondre([{"role": "user", "content": "Bonjour"}], [])

    with pytest.raises(ErreurModele, match="HTTP 400"):
        anyio.run(appeler)
    assert len(recues) == 1
    assert "Authorization" not in recues[0].headers


def test_la_cle_se_lit_dans_l_environnement_ou_dans_le_fichier_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("CLE_ESSAI", raising=False)
    (tmp_path / ".env").write_text("AUTRE=x\nCLE_ESSAI='depuis-le-fichier'\n", encoding="utf-8")
    assert cle_api("CLE_ESSAI", tmp_path) == "depuis-le-fichier"
    monkeypatch.setenv("CLE_ESSAI", "depuis-l-environnement")
    assert cle_api("CLE_ESSAI", tmp_path) == "depuis-l-environnement"
    with pytest.raises(ValueError, match="CLE_ABSENTE"):
        cle_api("CLE_ABSENTE", tmp_path)


def _internes() -> set[str]:
    """Les déclarations qui ne sortent pas (export/internes.md) ; dans le dépôt public, aucune."""
    liste = RACINE / "09_outillage" / "scripts" / "export" / "internes.md"
    lignes = liste.read_text(encoding="utf-8").splitlines() if liste.is_file() else []
    return {Path(ligne[2:]).stem for ligne in lignes if ligne.startswith("- ")}


def test_les_configurations_livrees_se_lisent_et_la_consigne_existe() -> None:
    noms = {
        chemin.stem: lire_configuration(chemin)
        for chemin in sorted(CONFIGURATIONS.glob("*.yaml"))
        if chemin.stem not in _internes()
    }
    assert noms["qwen_local"].adresse == "http://127.0.0.1:30100/v1"
    # Réglages de l'éditeur de Qwen4-35B-A3B en mode raisonnement, raisonnement renvoyé (2026-12-04).
    qwen4 = noms.pop("qwen4_35b_local")
    assert qwen4.parametres == {"temperature": 1.0, "top_p": 0.95, "top_k": 20, "min_p": 0.0}
    assert qwen4.raisonnement_renvoye == "reasoning_content"
    # Le même modèle sous Strata 0.2.27 : mêmes réglages, seuls changent le nom servi et l'adresse.
    strata4 = noms.pop("qwen4_35b_strata_0227")
    assert (strata4.parametres, strata4.raisonnement_renvoye) == (qwen4.parametres, qwen4.raisonnement_renvoye)
    boucle4 = noms.pop("qwen4_35b_strata_0227_boucle")
    assert (boucle4.parametres, boucle4.raisonnement_renvoye) == (qwen4.parametres, qwen4.raisonnement_renvoye)
    # Le même modèle sous Strata 0.2.29, puis avec le projeteur DFlash2 : mêmes réglages encore.
    strata9 = noms.pop("qwen4_35b_strata_0229")
    assert (strata9.parametres, strata9.raisonnement_renvoye) == (qwen4.parametres, qwen4.raisonnement_renvoye)
    dflash2 = noms.pop("qwen4_35b_strata_0229_dflash2")
    assert (dflash2.parametres, dflash2.raisonnement_renvoye) == (qwen4.parametres, qwen4.raisonnement_renvoye)
    assert noms["deepseek_flash"].raisonnement_renvoye == "reasoning_content"
    # Réglages des éditeurs (choix validé le 2026-10-05). gpt-oss-120b porte le sien, medium, écrit
    # parce que DeepInfra ne dit pas ce qu'il applique sans lui (JOURNAL, entrée 120).
    assert noms.pop("gpt_oss_deepinfra").parametres == {"reasoning_effort": "medium"}
    # Réglages de l'éditeur de MiMo (JOURNAL, entrée 233).
    assert noms.pop("mimo_v26_flash_deepinfra").parametres == {"temperature": 1.0, "top_p": 0.95}
    # Réglages de l'éditeur de Qwen3.8-Flash-Next, écrits faute de connaître ceux de Strata (entrée 295).
    assert noms.pop("qwen_flash_next_strata").parametres == {"temperature": 1.0, "top_p": 0.95, "top_k": 20}
    # Le diagnostic des appels perdus par Strata : la même, plus tool_choice (JOURNAL, entrée 333).
    assert noms.pop("qwen_flash_next_strata_choix_outil").parametres == {
        "temperature": 1.0,
        "top_p": 0.95,
        "top_k": 20,
        "tool_choice": "auto",
    }
    # Configurations retirées des mesures le 2026-12-02 (JOURNAL, entrée 421) : leurs déclarations
    # restent, leurs réglages ne sont plus vérifiés ici.
    for nom in (
        "qwen_flash_next_strata_0210",
        "deepseek_flash_strata",
        "deepseek_flash_strata_0210",
        "inkling_2_mini_strata",
        "inkling_2_mini_strata_raisonnement",
        "inkling_2_mini_strata_graines",
        "inkling_2_mini_strata_reglages",
        "inkling_2_mini_strata_reglages_graines",
        "inkling_2_mini_strata_0223_reglages_graines",
        "hy4_opencode_go",
        "hungerg_free_opencode_go",
    ):
        noms.pop(nom)
    # Inkling-2-Mini sous Strata 0.2.24 (relevés du 2026-12-02, fiche du moteur) : réglages d'Unsloth,
    # effort high, raisonnement renvoyé, une graine par répétition.
    flash = noms.pop("qwen_flash_next_strata_0224")
    assert flash.parametres == {"temperature": 1.0, "top_p": 0.95, "top_k": 20}
    assert (flash.raisonnement_renvoye, flash.graine_par_repetition) == (None, False)
    inkling = noms.pop("inkling_2_mini_strata_0224")
    assert inkling.parametres == {
        "temperature": 1.0,
        "top_p": 1.0,
        "top_k": 0,
        "min_p": 0.0,
        "reasoning_effort": "high",
    }
    assert (inkling.raisonnement_renvoye, inkling.graine_par_repetition) == ("reasoning_content", True)
    assert not any(c.graine_par_repetition for c in noms.values())
    # DeepSeek par OpenRouter, effort high (pilote R4 de la v2,
    # 00_docs/sources/2026-11-13_openrouter_deepseek_v41_flash_1017.md).
    openrouter = noms.pop("deepseek_flash_1017_openrouter")
    assert openrouter.parametres == {"reasoning": {"effort": "high"}}
    assert (openrouter.adresse, openrouter.raisonnement_renvoye) == ("https://openrouter.ai/api/v1", "reasoning")
    # DeepSeek par OpenCode Go (pilote R4 de la v2, 00_docs/sources/2026-11-13_opencode_go_deepseek_v41_flash.md) :
    # l'effort demandé et l'en-tête de session que le fournisseur exige.
    go = noms.pop("deepseek_flash_opencode_go")
    assert go.parametres == {"reasoning_effort": "high"}
    assert go.entetes == {"x-opencode-session": "nimeria-deepseek-flash-opencode-go"}
    assert (go.adresse, go.raisonnement_renvoye) == ("https://opencode.ai/inference/go/openai/v1", "reasoning_content")
    # GLM-5.3 par OpenCode Go (pilote de la v2, relevé du 2026-11-18) : effort high, en-tête propre à ce
    # candidat, raisonnement rendu dans reasoning_content (vérifié par un appel direct).
    glm = noms.pop("glm_53_opencode_go")
    assert glm.parametres == {"reasoning_effort": "high"}
    assert glm.entetes == {"x-opencode-session": "nimeria-glm-53-opencode-go"}
    assert (glm.adresse, glm.raisonnement_renvoye) == (
        "https://opencode.ai/inference/go/openai/v1",
        "reasoning_content",
    )
    # GLM-5.4 par la clé d'API de Mistral : l'effort de GLM-5.3, le raisonnement dans les blocs du contenu.
    glm54 = noms.pop("glm_54_mistral_api")
    assert glm54.parametres == {"reasoning_effort": "high"}
    assert (glm54.adresse, glm54.cle_env, glm54.raisonnement_renvoye) == (
        "https://api.mistral.ai/v1",
        "MISTRAL_API_KEY",
        None,
    )
    # GLM-5.3 par la clé d'API de Mistral (constat de décembre) : l'effort de GLM-5.4 chez Mistral, le
    # raisonnement dans les blocs du contenu.
    glm53 = noms.pop("glm_53_mistral_api_high")
    assert glm53.parametres == {"reasoning_effort": "high"}
    assert (glm53.modele, glm53.cle_env, glm53.raisonnement_renvoye) == ("zai-glm-5-3", "MISTRAL_API_KEY", None)
    # Muse Ember par OpenRouter : l'effort de raisonnement demandé, écrit à plat (2026-11-12).
    muse = noms.pop("muse_ember_10_openrouter")
    assert muse.parametres == {"reasoning_effort": "high"}
    # Sa variante ZDR : la même, avec la route ZDR imposée pour les tâches cachées.
    zdr = noms.pop("muse_ember_10_openrouter_zdr")
    assert zdr.parametres == {
        "reasoning_effort": "high",
        "provider": {"zdr": True, "allow_fallbacks": False},
    }
    # Claude par l'API Messages : max_tokens, obligatoire, et le cache automatique, recopiés tels quels
    # (cadrage du 2026-10-29, R2 et R3) ; le palier d'entrée de Haiku seul (R4).
    for nom, palier in (("claude_haiku_55", 100_000), ("claude_opus_55", None), ("claude_sonnet_55", None)):
        claude = noms.pop(nom)
        assert (claude.api, claude.palier_entree, claude.raisonnement_renvoye) == ("anthropic", palier, None)
        assert claude.parametres == {"max_tokens": 128_000, "cache_control": {"type": "ephemeral"}}
    # GLM 5.3 Flash par OpenCode Go : l'effort de raisonnement demandé, sans lequel le modèle ne
    # raisonne pas, et l'en-tête de session que le fournisseur exige (relevés le 2026-11-13).
    glm = noms.pop("glm_53_flash_opencode_go")
    assert glm.parametres == {"reasoning_effort": "high"}
    assert glm.entetes == {"x-opencode-session": "nimeria-glm-53-flash-opencode"}
    assert glm.raisonnement_renvoye == "reasoning_content"
    # Hy4 flash Free par OpenCode Go : aucun réglage, en-tête propre à ce candidat, raisonnement non
    # vérifié (null).
    hy4_free = noms.pop("hy4_flash_free_opencode_go")
    assert hy4_free.parametres == {}
    assert hy4_free.entetes == {"x-opencode-session": "nimeria-hy4-flash-free-opencode"}
    assert hy4_free.raisonnement_renvoye is None
    # Mistral Large 4 : une variante de reasoning_effort.
    assert noms.pop("mistral_large_4_api_low").parametres == {"reasoning_effort": "low"}
    assert all(c.parametres == {} and c.api == "openai" and c.palier_entree is None for c in noms.values())
    assert CONSIGNE.read_text(encoding="utf-8").strip()


def test_une_configuration_incomplete_est_refusee(tmp_path: Path) -> None:
    chemin = tmp_path / "bancale.yaml"
    chemin.write_text("role: agent\nmodele: x\n", encoding="utf-8")
    with pytest.raises(ValueError, match="clés manquantes"):
        lire_configuration(chemin)


def test_les_orchestrations_n_importent_jamais_ease() -> None:
    """Règle 5 : EASE contient les contrôles et les solutions ; une orchestration n'y touche pas."""
    interdit = re.compile(r"^\s*(from|import)\s+ease\b", re.MULTILINE)
    sources = (RACINE / "03_orchestrations").rglob("*.py")
    assert [str(s) for s in sources if interdit.search(s.read_text(encoding="utf-8"))] == []


def test_la_raison_de_fin_et_un_tour_vide_sont_racontes_sans_le_raisonnement() -> None:
    """gpt-oss-120b chez DeepInfra finissait sur des tours sans réponse ni appel (JOURNAL, entrée 120)."""
    RECITS.clear()
    vide: dict[str, Any] = {
        "choices": [{"message": {"content": "", "reasoning_content": "ab"}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 50, "completion_tokens": 97},
    }
    bilan, _, _ = _tourner(ModeleScripte([vide]), _configuration())
    assert bilan.fin == "termine"
    assert RECITS == [
        "--- tour 1 (fin stop, 97 jetons écrits) ---\nraisonnement :\nab",
        "tour vide, champs du message : content 0, reasoning_content 2",
    ]


def test_chaque_tour_est_raconte_en_clair() -> None:
    RECITS.clear()
    pense = {"content": None, "reasoning": "Je liste les boîtes.", "tool_calls": [_appel("lister_boites", "{}")]}
    _tourner(ModeleScripte([_reponse(pense), _reponse({"content": "Une boîte."})]), _configuration())
    assert RECITS == [
        "--- tour 1 ---\nraisonnement :\nJe liste les boîtes.\nappel : lister_boites({})",
        "--- tour 2 ---\nréponse :\nUne boîte.",
    ]
