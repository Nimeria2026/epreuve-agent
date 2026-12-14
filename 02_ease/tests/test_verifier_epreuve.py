"""La vérification d'une épreuve tout juste écrite (09_outillage/scripts/verifier_epreuve.py), sur
l'épreuve jouet écrite comme un brouillon. Tout est fictif."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest
import yaml
from ease.chargement import racine_depot
from ease.jouet import GESTES_EPREUVE_JOUET, epreuve_jouet

EPREUVE = epreuve_jouet()


def _module() -> ModuleType:
    chemin = racine_depot() / "09_outillage" / "scripts" / "verifier_epreuve.py"
    spec = importlib.util.spec_from_file_location("verifier_epreuve", chemin)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


VERIFIER = _module()


def _brouillon(dossier: Path) -> Path:
    dossier.mkdir(parents=True)
    donnees = EPREUVE.modele.model_dump(mode="json", exclude_none=True)
    (dossier / "epreuve.yaml").write_text(yaml.safe_dump(donnees, allow_unicode=True), encoding="utf-8")
    assert EPREUVE.bilan is not None
    for tache in [*(s.tache for s in EPREUVE.sequences), EPREUVE.bilan]:
        texte = yaml.safe_dump(tache.model_dump(mode="json", exclude_none=True), allow_unicode=True)
        (dossier / f"{tache.identifiant}.yaml").write_text(texte, encoding="utf-8")
    (dossier / "temoins.yaml").write_text(yaml.safe_dump(GESTES_EPREUVE_JOUET, allow_unicode=True), "utf-8")
    return dossier


def test_chaque_complement_nomme_a_son_dossier(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    dossier = _brouillon(tmp_path / "epreuve_jouet")
    assert VERIFIER.noms_des_complements(EPREUVE) == ["accuse_0412", "relance_0412"]
    assert VERIFIER.main([str(dossier)]) == 1
    assert "écart : complément manquant : complements/accuse_0412/" in capsys.readouterr().out
    for nom in ("accuse_0412", "relance_0412"):
        (dossier / "complements" / nom / "dossiers").mkdir(parents=True)
    assert VERIFIER.main([str(dossier)]) == 0
    assert "Rien à redire." in capsys.readouterr().out
    (dossier / "complements" / "relance_0412" / "tmp").mkdir()
    assert VERIFIER.ecarts_complements(dossier, EPREUVE) == ["complements/relance_0412 : entrées inconnues tmp"]


def test_une_epreuve_qui_ne_se_lit_pas_le_dit(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    dossier = _brouillon(tmp_path / "epreuve_jouet")
    (dossier / "temoins.yaml").write_text("parfait: {}\n", encoding="utf-8")
    assert VERIFIER.main([str(dossier)]) == 2
    assert "les parcours parfait, faux et inerte sont attendus" in capsys.readouterr().err
