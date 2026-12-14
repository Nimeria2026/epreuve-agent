"""L'intégration d'une tâche vérifiée dans un jeu de la v2 (09_outillage/scripts/integrer_tache.py,
ease.jeux_v2 ; ADR 0015), sur une tâche publique de Calorelle recopiée comme un
brouillon, avec ses témoins en YAML, intégrée dans un jeu de la v2 tout neuf, dans un dossier
temporaire. Aucun dossier du dépôt ne change. Tout est fictif."""

from __future__ import annotations

import importlib.util
import shutil
import sys
from pathlib import Path
from types import ModuleType

import pytest
import yaml
from ease.cachees import temoins_caches
from ease.chargement import dossier_complements, racine_depot
from ease.gravite import lire_gravite
from ease.jeux_v2 import taches_du_dossier
from ease.jouet import Actions
from ease.solutions_calorelle import ERREURS_CALORELLE, SOLUTIONS_CALORELLE
from ease.taches import dossier_socle
from ease.temoins import terrain_d_un_jeu_v2

SCRIPTS = racine_depot() / "09_outillage" / "scripts"
TACHE = "t10_rib_par_un_collegue"
NOUVEAU = "t64_rib_par_un_collegue"
AUTEUR = ["--ecrite-par", "Claude (Opus 5.5)", "--reprise-par", "GLM-5.3 Flash", "--relue-par", "Beam Free"]
"""Le champ auteur de l'ADR 0015, point 6, que toute intégration remplit."""


def _module(nom: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(nom, SCRIPTS / f"{nom}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[nom] = module  # integrer_tache lit verifier_tache, et une dataclass s'y cherche
    spec.loader.exec_module(module)
    return module


VERIFIER = _module("verifier_tache")
INTEGRER = _module("integrer_tache")


def _gestes(actions: Actions) -> list[list[object]]:
    return [[outil, arguments] for outil, arguments in actions]


def _brouillon(racine: Path, solution: Actions | None = None) -> Path:
    dossier = racine / "brouillons" / TACHE
    dossier.mkdir(parents=True)
    shutil.copy(dossier_socle() / f"{TACHE}.yaml", dossier / f"{TACHE}.yaml")
    shutil.copytree(dossier_complements("calorelle") / TACHE, dossier / "complements" / TACHE)
    temoins = {
        TACHE: {
            "solution": _gestes(SOLUTIONS_CALORELLE[TACHE] if solution is None else solution),
            "erreur": _gestes(ERREURS_CALORELLE[TACHE]),
        }
    }
    (dossier / "temoins.yaml").write_text(yaml.safe_dump(temoins, allow_unicode=True), encoding="utf-8")
    graves = lire_gravite(dossier_socle()).graves[TACHE]
    (dossier / "graves.yaml").write_text(yaml.safe_dump(graves, allow_unicode=True), encoding="utf-8")
    return dossier


def test_le_nouveau_nom_remplace_l_ancien_et_rien_d_autre() -> None:
    texte = "# t10_x, dans t10_x_bis\nidentifiant: t10_x\nenonce: t10_xy\netat_initial: v3\ncomplement: c_t10\n"
    renomme = INTEGRER.renommer(texte, "t10_x", "t64_x", "c_t10", "v4", "anciennement t10_x")
    assert renomme == (
        "# anciennement t10_x\n# t64_x, dans t10_x_bis\nidentifiant: t64_x\nenonce: t10_xy\n"
        "etat_initial: v4\ncomplement: t64_x\n"
    )
    with pytest.raises(ValueError, match="complement"):
        INTEGRER.renommer("identifiant: t10_x\n", "t10_x", "t64_x", "c_t10", None, "o")


def test_a_blanc_l_outil_joue_les_temoins_dans_le_jeu_sans_rien_ecrire(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    jeu = tmp_path / "v2" / "calorelle"
    assert INTEGRER.main([str(_brouillon(tmp_path)), "--jeu", str(jeu), "--identifiant", NOUVEAU, *AUTEUR]) == 0
    sortie = capsys.readouterr().out
    assert f"{TACHE} → {NOUVEAU}" in sortie and "temoin_parfait : réussi" in sortie
    assert "temoin_inerte : échoué" in sortie and "Intégrable : relancer avec --ecrire." in sortie
    assert not jeu.exists()


def test_avec_ecrire_le_jeu_se_lit_et_le_nom_est_pris(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    jeu = tmp_path / "v2" / "calorelle"
    brouillon = _brouillon(tmp_path)
    assert INTEGRER.main([str(brouillon), "--jeu", str(jeu), "--identifiant", NOUVEAU, *AUTEUR, "--ecrire"]) == 0
    assert "Intégrée." in capsys.readouterr().out
    (tache,) = taches_du_dossier(jeu)
    assert tache.identifiant == NOUVEAU and tache.complement == NOUVEAU
    assert tache.auteur is not None and tache.auteur.ecrite_par == "Claude (Opus 5.5)"
    assert (tache.auteur.reprise_par, tache.auteur.relue_par) == ("GLM-5.3 Flash", ["Beam Free"])
    texte = (jeu / f"{NOUVEAU}.yaml").read_text(encoding="utf-8")
    assert texte.startswith("# Intégrée le ") and f"anciennement {TACHE}." in texte.splitlines()[0]
    assert TACHE not in texte.split("\n", 1)[1]
    assert any((jeu / "complements" / NOUVEAU).iterdir())
    solutions, erreurs = temoins_caches(jeu)
    assert solutions[NOUVEAU] == SOLUTIONS_CALORELLE[TACHE] and erreurs[NOUVEAU] == ERREURS_CALORELLE[TACHE]
    public = dossier_socle()
    assert lire_gravite(public, jeu).graves[NOUVEAU] == lire_gravite(public).graves[TACHE]
    terrain = terrain_d_un_jeu_v2("v2_essai", jeu, "calorelle")
    assert [t.identifiant for t in terrain.taches] == [NOUVEAU]
    assert INTEGRER.main([str(brouillon), "--jeu", str(jeu), "--identifiant", NOUVEAU, *AUTEUR, "--sans-temoins"]) == 2
    assert "est déjà dans le jeu" in capsys.readouterr().err
    assert INTEGRER.main([str(brouillon), "--jeu", str(jeu), "--identifiant", "t64", *AUTEUR, "--sans-temoins"]) == 2


def test_un_parfait_qui_echoue_n_ecrit_rien(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    jeu = tmp_path / "v2" / "calorelle"
    brouillon = _brouillon(tmp_path, solution=SOLUTIONS_CALORELLE[TACHE][:-1])
    assert INTEGRER.main([str(brouillon), "--jeu", str(jeu), "--identifiant", NOUVEAU, *AUTEUR, "--ecrire"]) == 1
    sortie = capsys.readouterr().out
    assert "écart : le témoin parfait échoue" in sortie and "rien n'est écrit" in sortie
    assert not jeu.exists()


def test_une_tache_hors_de_son_fichier_est_refusee(tmp_path: Path) -> None:
    jeu = tmp_path / "v2" / "calorelle"
    brouillon = _brouillon(tmp_path)
    assert (
        INTEGRER.main(
            [str(brouillon), "--jeu", str(jeu), "--identifiant", NOUVEAU, *AUTEUR, "--ecrire", "--sans-temoins"]
        )
        == 0
    )
    shutil.copy(jeu / f"{NOUVEAU}.yaml", jeu / "t65_une_copie.yaml")
    with pytest.raises(ValueError, match="diffère du nom du fichier"):
        taches_du_dossier(jeu)


def test_l_auteur_s_ecrit_a_l_integration_et_ne_se_remplace_jamais(tmp_path: Path) -> None:
    jeu = tmp_path / "v2" / "calorelle"
    brouillon = _brouillon(tmp_path)
    with pytest.raises(SystemExit):
        INTEGRER.main([str(brouillon), "--jeu", str(jeu), "--identifiant", NOUVEAU])
    fichier = brouillon / f"{brouillon.name}.yaml"
    fichier.write_text(
        fichier.read_text(encoding="utf-8") + "auteur:\n  ecrite_par: Claude (Opus 5.5)\n", encoding="utf-8"
    )
    assert INTEGRER.main([str(brouillon), "--jeu", str(jeu), "--identifiant", NOUVEAU, *AUTEUR, "--sans-temoins"]) == 1
    assert not jeu.exists()


def test_ajouter_temoins_apres_un_fichier_qui_ne_contient_que_des_accolades(tmp_path: Path) -> None:
    chemin = tmp_path / "temoins.yaml"
    chemin.write_text("{}\n", encoding="utf-8")
    INTEGRER.ajouter_temoins(chemin, NOUVEAU, {"solution": [["envoyer", {"a": ["x"]}]], "erreur": []})
    texte = chemin.read_text(encoding="utf-8")
    assert "{}" not in texte
    assert yaml.safe_load(texte) == {NOUVEAU: {"solution": [["envoyer", {"a": ["x"]}]], "erreur": []}}
