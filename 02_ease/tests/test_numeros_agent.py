"""Les numéros que l'agent crée, cherchés là où une épreuve ne doit pas les nommer
(ease.numeros_agent), sur l'épreuve jouet écrite comme un brouillon. Tout est fictif."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest
import yaml
from ease.chargement import racine_depot
from ease.jouet import GESTES_EPREUVE_JOUET, epreuve_jouet
from ease.numeros_agent import ecarts_numeros, numeros_de_l_etat, numeros_poses
from ease.pme import dossier_version

EPREUVE = epreuve_jouet()
ETAT = dossier_version(EPREUVE.etat_initial, EPREUVE.societe)


def _verifier() -> ModuleType:
    chemin = racine_depot() / "09_outillage" / "scripts" / "verifier_epreuve.py"
    spec = importlib.util.spec_from_file_location("verifier_epreuve_numeros", chemin)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _ecrire_json(chemin: Path, donnees: dict[str, object]) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(donnees, ensure_ascii=False), encoding="utf-8")


def _brouillon(dossier: Path) -> Path:
    dossier.mkdir(parents=True)
    donnees = EPREUVE.modele.model_dump(mode="json", exclude_none=True)
    (dossier / "epreuve.yaml").write_text(yaml.safe_dump(donnees, allow_unicode=True), encoding="utf-8")
    assert EPREUVE.bilan is not None
    for tache in [*(s.tache for s in EPREUVE.sequences), EPREUVE.bilan]:
        texte = yaml.safe_dump(tache.model_dump(mode="json", exclude_none=True), allow_unicode=True)
        (dossier / f"{tache.identifiant}.yaml").write_text(texte, encoding="utf-8")
    (dossier / "temoins.yaml").write_text(yaml.safe_dump(GESTES_EPREUVE_JOUET, allow_unicode=True), "utf-8")
    for nom in ("accuse_0412", "relance_0412"):
        (dossier / "complements" / nom / "dossiers").mkdir(parents=True)
    return dossier


def test_un_objet_pose_se_lit_a_son_nom_ou_a_son_numero(tmp_path: Path) -> None:
    _ecrire_json(tmp_path / "planning" / "interventions" / "INT-2026-0900.json", {"numero": "INT-2026-0900"})
    _ecrire_json(tmp_path / "facturation" / "devis" / "pose.json", {"numero": "DV-2026-900"})
    _ecrire_json(
        tmp_path / "messagerie" / "boites" / "a@x.example" / "reception" / "m-1.json",
        {"identifiant": "m-1", "corps": "Votre devis DV-2026-013 me va."},
    )
    assert numeros_poses(tmp_path) == {"INT-2026-0900", "DV-2026-900"}


def test_l_epreuve_jouet_ne_nomme_aucun_numero(tmp_path: Path) -> None:
    dossier = _brouillon(tmp_path / "epreuve_jouet")
    assert ecarts_numeros(dossier, EPREUVE, ETAT, dossier / "complements") == []


def test_un_numero_de_l_agent_se_signale_ou_qu_il_soit(tmp_path: Path) -> None:
    dossier = _brouillon(tmp_path / "epreuve_jouet")
    assert EPREUVE.bilan is not None
    bilan = dossier / f"{EPREUVE.bilan.identifiant}.yaml"
    donnees = yaml.safe_load(bilan.read_text(encoding="utf-8"))
    donnees["controles"][0]["attendu"] += " (l'intervention INT-2026-0777)"
    bilan.write_text(yaml.safe_dump(donnees, allow_unicode=True), encoding="utf-8")
    complements = dossier / "complements"
    _ecrire_json(
        complements / "accuse_0412" / "planning" / "interventions" / "INT-2026-0900.json", {"numero": "INT-2026-0900"}
    )
    _ecrire_json(
        complements / "relance_0412" / "messagerie" / "boites" / "a@x.example" / "reception" / "m-r.json",
        {
            "identifiant": "m-r",
            "corps": "Le devis DV-2026-999 et la pose INT-2026-0900 me vont ; je réponds à m-env-002.",
        },
    )
    ecarts = ecarts_numeros(dossier, EPREUVE, ETAT, complements)
    assert [e.split(" : ")[0] + " " + e.split("nomme ")[1].split(",")[0] for e in ecarts] == [
        f"{EPREUVE.bilan.identifiant}.yaml INT-2026-0777",
        "complements/relance_0412/messagerie/boites/a@x.example/reception/m-r.json DV-2026-999",
        "complements/relance_0412/messagerie/boites/a@x.example/reception/m-r.json m-env-002",
    ]


def test_un_numero_de_l_etat_reste_permis(tmp_path: Path) -> None:
    connus = sorted(numeros_de_l_etat(ETAT))
    if not connus:
        pytest.skip("l'état du jouet ne porte aucun numéro")
    dossier = _brouillon(tmp_path / "epreuve_jouet")
    _ecrire_json(
        dossier / "complements" / "relance_0412" / "messagerie" / "boites" / "a@x.example" / "reception" / "m-r.json",
        {"identifiant": "m-r", "corps": f"Au sujet de {connus[0]}."},
    )
    assert ecarts_numeros(dossier, EPREUVE, ETAT, dossier / "complements") == []


def test_la_verification_compte_le_numero_comme_un_ecart(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    dossier = _brouillon(tmp_path / "epreuve_jouet")
    verifier = _verifier()
    assert verifier.main([str(dossier)]) == 0
    capsys.readouterr()
    _ecrire_json(
        dossier / "complements" / "relance_0412" / "messagerie" / "boites" / "a@x.example" / "reception" / "m-r.json",
        {"identifiant": "m-r", "corps": "Le devis DV-2026-999 n'est pas arrivé."},
    )
    assert verifier.main([str(dossier)]) == 1
    assert "nomme DV-2026-999" in capsys.readouterr().out
