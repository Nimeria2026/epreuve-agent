"""Le run d'épreuves sur le disque, son rejeu et la durée de grille de ses séquences, sur l'épreuve
jouet (cadrage du moteur des séquences du 2026-10-31, §5 et §8). Tout est fictif."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pytest
from ease.chargement import ContratInvalide, dossier_etat
from ease.classement import appels_du_journal, durees_des_sequences, heures_de_grille, run_du_temoin_epreuve
from ease.contrats.epreuve import Epreuve
from ease.contrats.fiche_de_run import Configuration, Modele, Tarif
from ease.contrats.resultat_epreuve import ResultatEpreuve as ContratResultatEpreuve
from ease.contrats.resultat_execution import Jetons
from ease.epreuves import (
    EpreuveChargee,
    assembler_epreuve,
    lancer_epreuves,
    lire_pannes,
    lire_resultats_epreuves,
    noter_epreuve,
)
from ease.executeur import Consommation, Outils, lancer_run
from ease.fiches import lire_fiche_de_run, regles_fiche_de_run, regles_resultat_epreuve
from ease.grille import estimer
from ease.jouet import ARRIVEES_JOUET, TACHES_JOUET, ClasseurJouet, epreuve_jouet
from ease.rejeu import main as rejeu_main
from ease.rejeu_epreuves import afficher_epreuves, rejouer_epreuves
from ease.temoins import TemoinParfait, terrain_jouet
from ease.temoins_epreuves import TemoinEpreuve, TemoinInerteEpreuves, TemoinParfaitEpreuves, terrain_epreuves_jouet
from ease.verification import verifier

EPREUVE = epreuve_jouet()
TERRAIN = terrain_epreuves_jouet()
J01, J03, BILAN = "j01_ranger_facture", "j03_traiter_le_courrier", "j90_bilan_jouet"


def _sans_pause(secondes: float) -> None:
    raise AssertionError(f"pause de {secondes} s inattendue")


def _run(
    temoin: TemoinEpreuve,
    dossier_runs: Path,
    repetitions: int = 2,
    epreuve: EpreuveChargee = EPREUVE,
    attendre: Callable[[float], None] = _sans_pause,
) -> Path:
    return lancer_epreuves(
        candidat=temoin,
        environnement=ClasseurJouet(ARRIVEES_JOUET),
        epreuves=[epreuve],
        controleur=verifier,
        repetitions=repetitions,
        nom_jeu="epreuves_jouet",
        dossier_runs=dossier_runs,
        attendre=attendre,
    )


class _EnPanne(TemoinInerteEpreuves):
    def executer(self, enonce: str, outils: Outils) -> Consommation:
        raise ConnectionError("API indisponible (HTTP 503)")


class _PanneUneFois(TemoinParfaitEpreuves):
    """Tombe en panne au premier appel, puis joue le parcours parfait."""

    def __init__(self) -> None:
        super().__init__(TERRAIN)
        self.pannes = 0

    def executer(self, enonce: str, outils: Outils) -> Consommation:
        if self.pannes == 0:
            self.pannes += 1
            raise ConnectionError("API indisponible (HTTP 500)")
        return super().executer(enonce, outils)


class _Couteux(TemoinParfaitEpreuves):
    """Le parcours parfait, à 0,60 $ par séquence : un million de jetons de sortie à 0,60 $."""

    @property
    def configuration(self) -> Configuration:
        tarif = Tarif.model_validate(
            {
                "entree_dollars_par_million": 0.15,
                "entree_en_cache_dollars_par_million": 0.015,
                "sortie_dollars_par_million": 0.60,
                "source": "https://api-docs.deepseek.com/quick_start/pricing",
                "releve_le": "2026-10-05",
            }
        )
        modele = Modele(
            role="agent", nom="essai", fournisseur="Essai", version_renvoyee="?", parametres={}, tarif=tarif
        )
        return Configuration(modeles=[modele])

    def executer(self, enonce: str, outils: Outils) -> Consommation:
        super().executer(enonce, outils)
        return Consommation(par_role={"agent": Jetons(entree=0, entree_en_cache=0, sortie=1_000_000)})


def _autre_condition() -> EpreuveChargee:
    """L'épreuve jouet dont l'accusé de réception arrive si la facture est rangée en septembre."""
    donnees = EPREUVE.modele.model_dump(mode="json", exclude_none=True)
    donnees["version"] = 2
    donnees["sequences"][1]["arrivees"][0]["si"] = [
        {"type": "fichier_present", "chemin": "factures/2026-09/facture_0412.txt"}
    ]
    assert EPREUVE.bilan is not None
    taches = {s.tache.identifiant: s.tache for s in EPREUVE.sequences} | {BILAN: EPREUVE.bilan}
    epreuve, ecarts = assembler_epreuve(Epreuve.model_validate(donnees), taches)
    assert epreuve is not None, ecarts
    return epreuve


def test_le_run_d_epreuves_s_ecrit_et_se_relit(tmp_path: Path) -> None:
    dossier = _run(TemoinParfaitEpreuves(TERRAIN), tmp_path)
    fiche = lire_fiche_de_run(dossier / "fiche_de_run.json")
    assert fiche.statut == "termine" and fiche.jeu_epreuves is not None
    (jouee,) = fiche.jeu_epreuves.epreuves
    assert (jouee.identifiant, jouee.version, jouee.sequences, jouee.bilan) == ("epreuve_jouet", 1, [J01, J03], BILAN)
    classeur = ClasseurJouet(ARRIVEES_JOUET)
    assert [(a.nom, a.empreinte) for a in jouee.arrivees] == [
        (nom, classeur.empreinte_arrivee(nom)) for nom in ("accuse_0412", "relance_0412")
    ]
    assert [t.identifiant for t in fiche.jeu_taches.taches] == [J01, J03, BILAN]
    assert sorted(p.name for p in (dossier / "resultats").iterdir()) == [
        f"{t}_r{k}.json" for t in (J01, J03) for k in (1, 2)
    ]
    assert sorted(p.name for p in (dossier / "epreuves").iterdir()) == [
        "epreuve_jouet_r1.json",
        "epreuve_jouet_r2.json",
    ]
    relus = lire_resultats_epreuves(dossier)
    assert [(r.repetition, r.reussie, [s.arrivees for s in r.sequences]) for r in relus] == [
        (1, True, [(), ("accuse_0412",)]),
        (2, True, [(), ("accuse_0412",)]),
    ]


def test_un_resultat_d_epreuve_qui_contredit_ses_sequences_est_refuse(tmp_path: Path) -> None:
    dossier = _run(TemoinParfaitEpreuves(TERRAIN), tmp_path, repetitions=1)
    chemin = dossier / "epreuves" / "epreuve_jouet_r1.json"
    donnees = json.loads(chemin.read_text(encoding="utf-8"))
    donnees["sequences"][1]["cas"] = [2]
    resultat = ContratResultatEpreuve.model_validate(donnees | {"reussie": False})
    chemin.write_text(resultat.model_dump_json(), encoding="utf-8")
    with pytest.raises(ContratInvalide, match="ne s'accorde pas avec les résultats des séquences"):
        lire_resultats_epreuves(dossier)


def test_une_panne_se_reprend_apres_une_pause_et_se_garde_a_part(tmp_path: Path) -> None:
    pauses: list[float] = []
    dossier = _run(_PanneUneFois(), tmp_path, repetitions=1, attendre=pauses.append)
    assert pauses == [900.0]
    (relu,) = lire_resultats_epreuves(dossier)
    assert relu.reussie and relu.reprises == 1
    panne = dossier / "pannes" / "epreuve_jouet_r1_p1"
    assert sorted(p.name for p in (panne / "journaux").iterdir()) == [f"{J01}_r1.jsonl"]
    assert sorted(p.name for p in (dossier / "journaux").iterdir()) == [f"{J01}_r1.jsonl", f"{J03}_r1.jsonl"]
    (en_panne,) = lire_pannes(dossier)
    assert en_panne.erreur_technique and en_panne.bilan is None and len(en_panne.sequences) == 1
    assert "HTTP 500" in (en_panne.sequences[0].execution.detail_arret or "")


def test_apres_deux_reprises_en_panne_l_essai_manque(tmp_path: Path) -> None:
    pauses: list[float] = []
    dossier = _run(_EnPanne(TERRAIN), tmp_path, repetitions=1, attendre=pauses.append)
    assert pauses == [900.0, 900.0]
    assert lire_resultats_epreuves(dossier) == []
    assert sorted(p.name for p in (dossier / "pannes").iterdir()) == [f"epreuve_jouet_r1_p{n}" for n in (1, 2, 3)]
    assert len(lire_pannes(dossier)) == 3
    assert lire_fiche_de_run(dossier / "fiche_de_run.json").statut == "termine"


def test_le_plafond_de_l_epreuve_l_arrete_entre_deux_sequences(tmp_path: Path) -> None:
    donnees = EPREUVE.modele.model_dump(mode="json", exclude_none=True) | {"cout_max_dollars": 0.5}
    assert EPREUVE.bilan is not None
    taches = {s.tache.identifiant: s.tache for s in EPREUVE.sequences} | {BILAN: EPREUVE.bilan}
    plafonnee, _ = assembler_epreuve(Epreuve.model_validate(donnees), taches)
    assert plafonnee is not None and plafonnee.plafond_dollars == 0.5 and EPREUVE.plafond_dollars == pytest.approx(0.1)
    (relu,) = lire_resultats_epreuves(_run(_Couteux(TERRAIN), tmp_path, repetitions=1, epreuve=plafonnee))
    assert relu.plafond_atteint and not relu.reussie and len(relu.sequences) == 1
    assert relu.sequences[0].execution.arret == "budget_cout" and relu.sequences[0].execution.score == 1
    assert relu.bilan is not None
    note = noter_epreuve(relu, {J01: 0.5, J03: 1.5})
    assert (note.heures_justes, note.heures) == pytest.approx((0.5, 2.0))


def test_les_regles_du_run_et_du_resultat_d_epreuve(tmp_path: Path) -> None:
    dossier = _run(TemoinParfaitEpreuves(TERRAIN), tmp_path, repetitions=1)
    fiche = lire_fiche_de_run(dossier / "fiche_de_run.json")
    de_trop = fiche.jeu_taches.taches[0].model_copy(update={"identifiant": "j02_archiver_devis"})
    autre = fiche.model_copy(
        update={"jeu_taches": fiche.jeu_taches.model_copy(update={"taches": [*fiche.jeu_taches.taches, de_trop]})}
    )
    assert (
        "jeu_taches : un run d'épreuves joue leurs séquences et leurs bilans, ni plus ni moins"
        in regles_fiche_de_run(autre)
    )
    donnees = json.loads((dossier / "epreuves" / "epreuve_jouet_r1.json").read_text(encoding="utf-8"))
    donnees["sequences"][0]["arrivees"] = ["accuse_0412"]
    donnees["erreur_technique"] = True
    erreurs = regles_resultat_epreuve(ContratResultatEpreuve.model_validate(donnees))
    assert "sequences/1 : la première séquence part sans arrivée" in erreurs
    assert "erreur_technique : une épreuve interrompue n'est pas réussie et n'a pas de bilan" in erreurs


def test_le_rejeu_redonne_les_verdicts_du_run(tmp_path: Path) -> None:
    dossier = _run(TemoinParfaitEpreuves(TERRAIN), tmp_path)
    lignes, hors_jeu = rejouer_epreuves(
        dossier, {EPREUVE.identifiant: EPREUVE}, ClasseurJouet(ARRIVEES_JOUET), verifier
    )
    assert hors_jeu == 0 and len(lignes) == 2
    assert all(not ligne.change and ligne.hors_chemin is None and ligne.reussie_rejeu for ligne in lignes)
    assert all(s.divergences == 0 for ligne in lignes for s in ligne.sequences)
    assert "Rejoué : 2 épreuve(s) ; verdicts changés : 0" in afficher_epreuves(lignes, hors_jeu)


def test_une_condition_changee_mene_hors_du_chemin_du_run(tmp_path: Path) -> None:
    dossier = _run(TemoinParfaitEpreuves(TERRAIN), tmp_path, repetitions=1)
    lignes, _ = rejouer_epreuves(
        dossier, {EPREUVE.identifiant: _autre_condition()}, ClasseurJouet(ARRIVEES_JOUET), verifier
    )
    (ligne,) = lignes
    assert ligne.change and not ligne.reussie_rejeu and ligne.hors_chemin == 2
    lundi, mardi = ligne.sequences
    assert lundi.reussie_rejeu and (mardi.arrivees_run, mardi.arrivees_rejeu) == (("accuse_0412",), ("relance_0412",))
    assert mardi.divergences == 2 and not mardi.reussie_rejeu
    texte = afficher_epreuves(lignes, 0)
    assert "CHANGE epreuve_jouet r1 v1 → v2 : réussie → échouée, bilan 1,00 → 0,80" in texte
    assert "arrivée accuse_0412 → relance_0412, 2 appel(s) refusé(s) au rejeu, hors du chemin du run" in texte


def test_une_epreuve_qu_on_ne_donne_pas_au_rejeu_est_comptee_sans_etre_ouverte(tmp_path: Path) -> None:
    dossier = _run(TemoinParfaitEpreuves(TERRAIN), tmp_path, repetitions=1)
    lignes, hors_jeu = rejouer_epreuves(dossier, {}, ClasseurJouet(ARRIVEES_JOUET), verifier)
    assert (lignes, hors_jeu) == ([], 1)
    assert "1 épreuve(s) du run non données au rejeu" in afficher_epreuves(lignes, hors_jeu)


def test_le_rejeu_des_taches_renvoie_un_run_d_epreuves_au_sien(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    dossier = _run(TemoinParfaitEpreuves(TERRAIN), tmp_path, repetitions=1)
    assert rejeu_main([str(dossier)]) == 2
    assert "c'est un run d'épreuves" in capsys.readouterr().err


def test_la_grille_d_une_sequence_est_celle_de_sa_tache_jouee_seule(tmp_path: Path) -> None:
    dossier = _run(TemoinParfaitEpreuves(TERRAIN), tmp_path, repetitions=1)
    assert run_du_temoin_epreuve(tmp_path, EPREUVE) == dossier
    assert run_du_temoin_epreuve(tmp_path, _autre_condition()) is None
    durees = durees_des_sequences(dossier, EPREUVE, {})
    assert sorted(durees) == [J01, J03] and all(p.total > 0 for p in durees.values())
    seule = lancer_run(
        candidat=TemoinParfait(terrain_jouet()),
        environnement=ClasseurJouet(),
        taches=TACHES_JOUET[:1],
        controleur=verifier,
        repetitions=1,
        nom_jeu="jouet",
        dossier_runs=tmp_path / "taches",
    )
    texte_manuel = (dossier_etat("v1", "calorelle") / "dossiers" / "commun" / "manuel_procedures.md").read_text(
        encoding="utf-8"
    )
    assert durees[J01] == estimer(appels_du_journal(seule / "journaux" / f"{J01}_r1.jsonl"), texte_manuel, ())
    heures = heures_de_grille(durees)
    assert heures[J03] == pytest.approx(durees[J03].total / 3600)
    resultat = lire_resultats_epreuves(dossier)[0]
    assert noter_epreuve(resultat, heures).part == 1


def test_la_grille_refuse_le_chemin_d_un_temoin_qui_echoue(tmp_path: Path) -> None:
    dossier = _run(TemoinInerteEpreuves(TERRAIN), tmp_path, repetitions=1)
    assert run_du_temoin_epreuve(tmp_path, EPREUVE) is None
    with pytest.raises(ValueError, match="le témoin parfait n'a pas réussi l'épreuve"):
        durees_des_sequences(dossier, EPREUVE, {})
