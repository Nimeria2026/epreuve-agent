"""Les chiffres des épreuves pour le constat, sur l'épreuve jouet (cadrage du moteur des séquences,
§9.3). Tout est fictif."""

from __future__ import annotations

from pathlib import Path

import pytest
from ease.epreuves import lancer_epreuves, lire_pannes, lire_resultats_epreuves
from ease.executeur import Consommation, Outils
from ease.gravite import Gravite
from ease.jouet import ARRIVEES_JOUET, ClasseurJouet, epreuve_jouet
from ease.rapport import runs_retenus
from ease.rapport_epreuves import EpreuveMesuree, bilan_epreuves, nom_affiche, resume_epreuves
from ease.temoins_epreuves import (
    TemoinEpreuve,
    TemoinInerteEpreuves,
    TemoinParfaitEpreuves,
    TemoinRattrapage,
    terrain_epreuves_jouet,
)
from ease.verification import verifier

EPREUVE = epreuve_jouet()
TERRAIN = terrain_epreuves_jouet()
HEURES = {"j01_ranger_facture": 0.5, "j03_traiter_le_courrier": 1.5}


def _mesuree(temoin: TemoinEpreuve, dossier: Path, cachee: bool = True) -> EpreuveMesuree:
    run = lancer_epreuves(
        candidat=temoin,
        environnement=ClasseurJouet(ARRIVEES_JOUET),
        epreuves=[EPREUVE],
        controleur=verifier,
        repetitions=2,
        nom_jeu="epreuves_jouet",
        dossier_runs=dossier,
    )
    return EpreuveMesuree(EPREUVE, HEURES, tuple(lire_resultats_epreuves(run)), cachee)


def test_le_parfait_fait_juste_toutes_les_heures_sans_marge(tmp_path: Path) -> None:
    bilan = bilan_epreuves([_mesuree(TemoinParfaitEpreuves(TERRAIN), tmp_path)])
    assert (bilan.epreuves, bilan.essais, bilan.reussis) == (1, 2, 2)
    assert (bilan.heures_justes, bilan.heures, bilan.part, bilan.intervalle) == (2.0, 2.0, 1.0, (1.0, 1.0))
    assert bilan.cout_par_heure_juste == 0 and bilan.heures_reelles > 0 and bilan.graves is None


def test_la_part_pese_les_heures_et_la_marge_tire_les_epreuves_puis_les_essais(tmp_path: Path) -> None:
    rattrapage = _mesuree(TemoinRattrapage(TERRAIN, 0), tmp_path)
    assert bilan_epreuves([rattrapage]).part == pytest.approx(0.825)
    inerte = _mesuree(TemoinInerteEpreuves(TERRAIN), tmp_path)
    bilan = bilan_epreuves([rattrapage, inerte])
    assert bilan.heures_justes == pytest.approx(1.65 + 0.6)
    bas, haut = bilan.intervalle
    assert bas < bilan.part < haut and bas == pytest.approx(0.3) and haut == pytest.approx(0.825)


def test_les_fautes_graves_se_comptent_sur_les_sequences(tmp_path: Path) -> None:
    gravite = Gravite(
        1, {"fuite": "définition fictive"}, {"j03_traiter_le_courrier": {"rien d'autre n'a changé": "fuite"}}
    )
    inerte = _mesuree(TemoinInerteEpreuves(TERRAIN), tmp_path)
    graves = bilan_epreuves([inerte], gravite).graves
    assert graves is not None and (graves.exposees, graves.fautives) == (2, 0)


def test_une_epreuve_cachee_ne_se_nomme_pas_et_l_exemple_public_reste_hors_du_total(tmp_path: Path) -> None:
    cachee = _mesuree(TemoinParfaitEpreuves(TERRAIN), tmp_path)
    publique = _mesuree(TemoinInerteEpreuves(TERRAIN), tmp_path, cachee=False)
    assert nom_affiche(cachee, 1, str.capitalize) == "affaire 1 de Calorelle"
    assert nom_affiche(publique, 1, str.capitalize) == "epreuve_jouet"
    lignes = resume_epreuves([cachee, publique], [])
    assert lignes[0].startswith("Épreuves cachées : 2,0 h justes sur 2,0 h (100 %")
    assert lignes[1:] == [
        "  affaire 1 de Calorelle : 2,0 h sur 2,0 h, 2/2 réussis",
        "  epreuve_jouet : 0,6 h sur 2,0 h, 0/2 réussis, exemple public, hors du total",
    ]
    assert not any("epreuve_jouet" in ligne for ligne in lignes[:2])


def test_les_pannes_se_comptent_hors_de_la_note(tmp_path: Path) -> None:
    class _EnPanne(TemoinInerteEpreuves):
        def executer(self, enonce: str, outils: Outils) -> Consommation:
            raise ConnectionError("API indisponible (HTTP 503)")

    run = lancer_epreuves(
        candidat=_EnPanne(TERRAIN),
        environnement=ClasseurJouet(ARRIVEES_JOUET),
        epreuves=[EPREUVE],
        controleur=verifier,
        repetitions=1,
        nom_jeu="epreuves_jouet",
        dossier_runs=tmp_path,
        reprises=0,
    )
    pannes = lire_pannes(run)
    cachee = _mesuree(TemoinParfaitEpreuves(TERRAIN), tmp_path)
    assert resume_epreuves([cachee], pannes)[-1] == "Pannes : 1 essai(s) en panne, 0,00 $ perdus, hors de la note"


def test_une_mesure_incoherente_est_refusee(tmp_path: Path) -> None:
    parfait = _mesuree(TemoinParfaitEpreuves(TERRAIN), tmp_path)
    with pytest.raises(ValueError, match="des heures de grille par séquence, ni plus ni moins"):
        EpreuveMesuree(EPREUVE, {"j01_ranger_facture": 0.5}, parfait.essais, True)
    with pytest.raises(ValueError, match="chacune avec au moins un essai"):
        bilan_epreuves([EpreuveMesuree(EPREUVE, HEURES, (), True)])


def test_le_rapport_des_taches_ne_prend_jamais_un_run_d_epreuves(tmp_path: Path) -> None:
    _mesuree(TemoinParfaitEpreuves(TERRAIN), tmp_path)
    assert runs_retenus("temoin_parfait_epreuves", tmp_path, repetitions=2) == []
