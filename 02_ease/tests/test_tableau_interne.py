"""Le tableau interne de tous les modèles mesurés (JOURNAL, entrées 373 et 374) : chaque candidat a sa
ligne, mesuré ou non, et aucune tâche cachée n'y est nommée."""

from __future__ import annotations

from pathlib import Path

from ease.cachees import cachees_du_jeu
from ease.candidats import declarations, lire_candidat
from ease.mesure_tau2 import declarations_tau2, lire_candidat_tau2
from ease.tableau_interne import EXCLUS, main, tableau


def test_sans_run_chaque_candidat_a_sa_ligne_et_n_est_pas_mesure(tmp_path: Path) -> None:
    texte = tableau(tmp_path / "runs", tmp_path / "runs_tau2", "2026-10-29")
    candidats = [d for d in declarations() if not d.startswith(EXCLUS)]
    for identifiant in candidats:
        nom = lire_candidat(identifiant).fiche.nom
        assert texte.count(f"| {nom}") >= 2, identifiant  # le socle et la tranche
    for identifiant in declarations_tau2():
        assert f"| {lire_candidat_tau2(identifiant).fiche.nom} | pas mesuré |" in texte
    assert "| Agent seul sur Claude Haiku 5.5 | pas mesuré |" in texte
    assert "## Les fautes graves" in texte and "## τ²-bench, airline" in texte


def test_aucune_tache_cachee_n_est_nommee(tmp_path: Path) -> None:
    texte = tableau(tmp_path / "runs", tmp_path / "runs_tau2", "2026-10-29")
    cachees = [t.identifiant for t in cachees_du_jeu("public") + cachees_du_jeu("dure")]
    # Un échec ne doit pas afficher le nom : on ne compare que des booléens.
    assert not any(c in texte or c.split("_")[0] + "_" in texte for c in cachees)


def test_le_tableau_s_ecrit_ou_on_le_demande(tmp_path: Path) -> None:
    sortie = tmp_path / "tableau.md"
    vides = ["--runs", str(tmp_path / "runs"), "--runs-tau2", str(tmp_path / "runs_tau2")]
    assert main(["--sortie", str(sortie), *vides]) == 0
    assert sortie.read_text(encoding="utf-8").startswith("# Tableau interne de tous les modèles mesurés")
