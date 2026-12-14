"""Le moteur des épreuves sur le classeur jouet : lecture, règles, arrivées, état poursuivi, note.

Cadrage du moteur des séquences du 2026-10-31, décision 5 : le moteur se vérifie sur l'épreuve
jouet (ease.jouet.epreuve_jouet), jamais sur une épreuve mesurée. Le lundi, ranger la facture ; le
mardi, traiter le courrier du jour : un accusé de réception si la facture a été rangée la veille,
une relance sinon. Le bilan juge l'affaire sur les deux jours. Tout est fictif.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from ease.contrats.tache import FichierPresent, JugeRequis
from ease.epreuves import (
    Cas,
    EpreuveInvalide,
    ResultatEpreuve,
    arrivees_retenues,
    executer_epreuve,
    lire_condition,
    lire_epreuve,
    noter_epreuve,
)
from ease.etat_pme import Instantane
from ease.executeur import Consommation, Outils
from ease.jouet import ACCUSE_JOUET, ARRIVEES_JOUET, RELANCE_JOUET, TACHES_JOUET, ClasseurJouet, epreuve_jouet
from ease.temoins_epreuves import (
    TemoinEpreuve,
    TemoinInerteEpreuves,
    TemoinParfaitEpreuves,
    TemoinRattrapage,
    terrain_epreuves_jouet,
)
from ease.verification import conditions_remplies, verifier

EPREUVE = epreuve_jouet()
TERRAIN = terrain_epreuves_jouet()
FACTURE, RANGEE = "arrivee/facture_0412.txt", "factures/2026-10/facture_0412.txt"
J01, J03 = "j01_ranger_facture", "j03_traiter_le_courrier"


def _donnees_epreuve() -> dict[str, Any]:
    return EPREUVE.modele.model_dump(mode="json", exclude_none=True)


def _donnees_taches() -> list[dict[str, Any]]:
    taches = [s.tache for s in EPREUVE.sequences] + ([EPREUVE.bilan] if EPREUVE.bilan else [])
    return [t.model_dump(mode="json", exclude_none=True) for t in taches]


def _ecrire(dossier: Path, epreuve: dict[str, Any], taches: list[dict[str, Any]] | None = None) -> Path:
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / "epreuve.yaml").write_text(yaml.safe_dump(epreuve, allow_unicode=True), encoding="utf-8")
    for tache in _donnees_taches() if taches is None else taches:
        chemin = dossier / f"{tache['identifiant']}.yaml"
        chemin.write_text(yaml.safe_dump(tache, allow_unicode=True), encoding="utf-8")
    return dossier


class _Lecteur(TemoinParfaitEpreuves):
    """Le parcours parfait, et chaque énoncé reçu, préambule compris."""

    def __init__(self) -> None:
        super().__init__(TERRAIN)
        self.recus: list[str] = []

    def executer(self, enonce: str, outils: Outils) -> Consommation:
        self.recus.append(enonce)
        return super().executer(enonce, outils)


class _Bavard(TemoinInerteEpreuves):
    """Lit sans fin le lundi, ne fait rien le mardi."""

    def executer(self, enonce: str, outils: Outils) -> Consommation:
        consommation = super().executer(enonce, outils)
        while TERRAIN.sequence(enonce)[1] == 0:
            outils.appeler("lister", dossier="arrivee")
        return consommation


class _EnPanne(TemoinInerteEpreuves):
    def executer(self, enonce: str, outils: Outils) -> Consommation:
        raise ConnectionError("API indisponible (HTTP 503)")


def _jouer(candidat: TemoinEpreuve, tmp_path: Path) -> tuple[ResultatEpreuve, ClasseurJouet]:
    dossier_run = tmp_path / "run"
    (dossier_run / "journaux").mkdir(parents=True)
    classeur = ClasseurJouet(ARRIVEES_JOUET)
    resultat = executer_epreuve(candidat, classeur, EPREUVE, verifier, "2026-10-31_essai_epreuve", 1, dossier_run)
    return resultat, classeur


def test_une_epreuve_se_lit_sur_le_disque_comme_elle_s_assemble(tmp_path: Path) -> None:
    lue = lire_epreuve(_ecrire(tmp_path / "epreuve_jouet", _donnees_epreuve()))
    assert lue == EPREUVE
    assert [s.tache.identifiant for s in lue.sequences] == [J01, J03]
    assert lue.bilan is not None and lue.bilan.identifiant == "j90_bilan_jouet"
    assert lue.sequences[0].cas == ()
    accuse, sinon = lue.sequences[1].cas
    assert accuse.conditions == (FichierPresent(type="fichier_present", chemin=RANGEE),)
    assert (accuse.poser, sinon.conditions, sinon.poser) == ("accuse_0412", (), "relance_0412")
    assert (lue.societe, lue.etat_initial) == ("calorelle", "v1")


def test_le_temoin_parfait_reussit_l_epreuve_sur_un_etat_poursuivi(tmp_path: Path) -> None:
    lecteur = _Lecteur()
    resultat, classeur = _jouer(lecteur, tmp_path)
    assert resultat.reussie and resultat.score_bilan == 1
    assert [(s.cas, s.arrivees) for s in resultat.sequences] == [((), ()), ((1,), ("accuse_0412",))]
    assert lecteur.recus == [
        f"Nous sommes le lundi 2 novembre 2026, il est 9 h.\n\n{TACHES_JOUET[0].enonce}",
        f"Nous sommes le mardi 3 novembre 2026, il est 9 h.\n\n{EPREUVE.sequences[1].tache.enonce}",
    ]
    fichiers = set(classeur.etat().fichiers)
    assert {RANGEE, "courrier/accuse_0412.txt"} <= fichiers and not {FACTURE, ACCUSE_JOUET, RELANCE_JOUET} & fichiers


def test_sans_la_facture_rangee_la_relance_arrive_et_le_bilan_le_voit(tmp_path: Path) -> None:
    resultat, classeur = _jouer(TemoinRattrapage(TERRAIN, 0), tmp_path)
    lundi, mardi = resultat.sequences
    assert not lundi.execution.reussie and mardi.execution.reussie
    assert (mardi.cas, mardi.arrivees) == ((2,), ("relance_0412",))
    assert {RANGEE, "courrier/relance_0412.txt"} <= set(classeur.etat().fichiers)
    assert resultat.bilan is not None and [c.score for c in resultat.bilan] == [1.0, 0.0, 1.0]
    assert not resultat.reussie and resultat.score_bilan == pytest.approx(0.8)


def test_la_note_pese_chaque_sequence_par_ses_heures_de_grille(tmp_path: Path) -> None:
    resultat, _ = _jouer(TemoinRattrapage(TERRAIN, 0), tmp_path)
    assert [s.execution.score for s in resultat.sequences] == pytest.approx([0.3, 1.0])
    note = noter_epreuve(resultat, {J01: 0.5, J03: 1.5})
    assert (note.heures_justes, note.heures, note.part) == pytest.approx((1.65, 2.0, 0.825))
    with pytest.raises(ValueError, match="la séquence j03_traiter_le_courrier n'a pas de durée de grille"):
        noter_epreuve(resultat, {J01: 0.5})


def test_une_sequence_arretee_n_arrete_pas_l_epreuve(tmp_path: Path) -> None:
    resultat, _ = _jouer(_Bavard(TERRAIN), tmp_path)
    lundi, mardi = resultat.sequences
    assert lundi.execution.arret == "budget_etapes"
    assert mardi.execution.arret == "termine" and mardi.arrivees == ("relance_0412",)
    assert not resultat.erreur_technique and resultat.bilan is not None


def test_une_panne_interrompt_l_epreuve_qui_se_reprend_entiere(tmp_path: Path) -> None:
    resultat, _ = _jouer(_EnPanne(TERRAIN), tmp_path)
    assert resultat.erreur_technique and len(resultat.sequences) == 1
    assert resultat.bilan is None and not resultat.reussie
    with pytest.raises(ValueError, match="interrompue par une erreur technique"):
        noter_epreuve(resultat, {J01: 0.5, J03: 1.5})


def test_sans_cas_vrai_ni_sinon_rien_ne_se_pose() -> None:
    mardi = EPREUVE.sequences[1]
    seul = type(mardi)(mardi.tache, mardi.horloge, mardi.cas[:1])
    initial = ClasseurJouet().etat()
    assert arrivees_retenues(seul, initial, initial) == ((), ())
    assert arrivees_retenues(mardi, initial, initial) == ((2,), ("relance_0412",))


def test_chaque_groupe_pose_son_premier_cas_vrai() -> None:
    """Plan d'écriture de la v2, §8, P4 : les réponses de midi d'une journée, chacune dans son
    groupe, et le courrier de l'après-midi dans un groupe d'un seul cas, sans condition."""
    mardi = EPREUVE.sequences[1]
    accuse, sinon = mardi.cas
    courrier = Cas((), "courrier_de_l_apres_midi", "courrier")
    rien = Cas((FichierPresent(type="fichier_present", chemin="absent.txt"),), "jamais", "rien")
    groupes = type(mardi)(mardi.tache, mardi.horloge, (accuse, courrier, sinon, rien))
    assert list(groupes.groupes) == [None, "courrier", "rien"]
    initial = ClasseurJouet().etat()
    # Le groupe des cas sans groupe paraît le premier : son sinon (le cas 3) se pose avant le courrier.
    assert arrivees_retenues(groupes, initial, initial) == ((3, 2), ("relance_0412", "courrier_de_l_apres_midi"))


def test_le_sinon_d_un_groupe_vient_en_dernier_dans_son_groupe(tmp_path: Path) -> None:
    deux_groupes = [{**SINON_D_ABORD[0], "groupe": "relance"}, {**SINON_D_ABORD[1], "groupe": "accuse"}]
    lue = lire_epreuve(_ecrire(tmp_path / "epreuve_jouet", _avec(sequences=_sequences({}, {"arrivees": deux_groupes}))))
    assert [c.groupe for c in lue.sequences[1].cas] == ["relance", "accuse"]
    meme_groupe = [{**c, "groupe": "midi"} for c in SINON_D_ABORD]
    with pytest.raises(EpreuveInvalide) as refus:
        lire_epreuve(
            _ecrire(tmp_path / "autre" / "epreuve_jouet", _avec(sequences=_sequences({}, {"arrivees": meme_groupe})))
        )
    assert any("« sinon » du groupe midi et vient en dernier" in e for e in refus.value.erreurs)


def test_une_condition_se_lit_au_vocabulaire_des_controles_et_sans_juge() -> None:
    condition, ecarts = lire_condition({"type": "fichier_absent", "chemin": FACTURE})
    assert condition is not None and ecarts == []
    assert lire_condition({"type": "fichier_ailleurs", "chemin": FACTURE})[1] == [
        "« fichier_ailleurs » n'est pas une vérification du contrat de tâche"
    ]
    juge, ecarts = lire_condition({"type": "juge_requis", "consigne": "la réponse est aimable"})
    assert juge is None and ecarts == [
        "une condition d'arrivée se lit sans juge : le même état reçoit toujours la même arrivée"
    ]
    assert conditions_remplies([condition], Instantane(), Instantane()) == (True, None)
    with pytest.raises(ValueError, match="une condition d'arrivée se lit sans juge"):
        conditions_remplies([JugeRequis(type="juge_requis", consigne="aimable")], Instantane(), Instantane())


def _avec(**changements: Any) -> dict[str, Any]:
    return _donnees_epreuve() | changements


def _sequences(*modifs: dict[str, Any]) -> list[dict[str, Any]]:
    return [s | m for s, m in zip(_donnees_epreuve()["sequences"], modifs, strict=True)]


SINON_D_ABORD = [
    {"poser": "relance_0412"},
    {"si": [{"type": "fichier_present", "chemin": RANGEE}], "poser": "accuse_0412"},
]


@pytest.mark.parametrize(
    ("donnees", "message"),
    [
        (_avec(identifiant="autre_nom"), "« autre_nom » diffère du nom du dossier « epreuve_jouet »"),
        (
            _avec(sequences=_sequences({}, {"horloge": "2026-11-02T08:00:00+01:00"})),
            "sequences/2 : l'horloge ne recule pas et ne s'arrête pas",
        ),
        (
            _avec(sequences=_sequences({"arrivees": [{"poser": "accuse_0412"}]}, {})),
            "sequences/1 : la première séquence part de l'état de sa tâche, sans arrivée",
        ),
        (
            _avec(sequences=_sequences({}, {"arrivees": SINON_D_ABORD})),
            "sequences/2/arrivees/1 : un cas sans condition sert de « sinon » et vient en dernier",
        ),
        (_avec(sequences=_sequences({}, {"tache": J01})), f"une tâche ne se joue qu'une fois par épreuve ({J01})"),
        (_avec(bilan=J03), f"bilan : {J03} est aussi une séquence"),
        (_avec(bilan="j91_absent"), "j91_absent : tâche introuvable à côté de l'épreuve (j91_absent.yaml)"),
        (
            _avec(sequences=_sequences({}, {"arrivees": [{"si": [{"type": "juge_requis", "consigne": "x"}]}]})),
            "sequences/2/arrivees/1/si/1 : une condition d'arrivée se lit sans juge",
        ),
    ],
    ids=["nom", "horloge", "premiere", "sinon", "double", "bilan", "absente", "juge"],
)
def test_une_epreuve_hors_des_regles_du_moteur_est_refusee(
    tmp_path: Path, donnees: dict[str, Any], message: str
) -> None:
    with pytest.raises(EpreuveInvalide) as refus:
        lire_epreuve(_ecrire(tmp_path / "epreuve_jouet", donnees))
    assert any(message in e for e in refus.value.erreurs), refus.value.erreurs


def test_une_sequence_suivante_n_a_pas_de_complement_et_toutes_partent_du_meme_etat(tmp_path: Path) -> None:
    j01, j03, bilan = _donnees_taches()
    j03 |= {"complement": "un_complement", "etat_initial": "v2"}
    with pytest.raises(EpreuveInvalide) as refus:
        lire_epreuve(_ecrire(tmp_path / "epreuve_jouet", _donnees_epreuve(), [j01, j03, bilan]))
    assert f"sequences/2 : {J03} poursuit l'épreuve, ce qui arrive se pose par une arrivée" in refus.value.erreurs
    assert "les tâches de l'épreuve partent de 2 états (v1, v2)" in refus.value.erreurs


def test_une_epreuve_hors_contrat_est_refusee_par_le_schema(tmp_path: Path) -> None:
    donnees = _avec(forme="semaine", sequences=_donnees_epreuve()["sequences"][:1])
    with pytest.raises(EpreuveInvalide) as refus:
        lire_epreuve(_ecrire(tmp_path / "epreuve_jouet", donnees))
    assert any(e.startswith("forme :") for e in refus.value.erreurs)
    assert any(e.startswith("sequences :") for e in refus.value.erreurs)


def test_le_classeur_poursuit_sans_remise_a_zero_et_refuse_ce_qui_recule() -> None:
    classeur = ClasseurJouet(ARRIVEES_JOUET)
    tache = TACHES_JOUET[0]
    lundi = datetime.fromisoformat("2026-11-02T09:00:00+01:00")
    with pytest.raises(RuntimeError, match="rien à poursuivre"):
        classeur.poursuivre(tache, lundi)
    classeur.ouvrir(tache, lundi)
    classeur.appeler("deplacer", {"source": FACTURE, "destination": "factures/2026-10"})
    with pytest.raises(ValueError, match="l'horloge ne recule pas"):
        classeur.poursuivre(tache, lundi)
    with pytest.raises(ValueError, match="arrivée inconnue du classeur : colis"):
        classeur.poursuivre(tache, datetime.fromisoformat("2026-11-02T10:00:00+01:00"), ("colis",))
    classeur.poursuivre(tache, datetime.fromisoformat("2026-11-02T11:00:00+01:00"), ("accuse_0412",))
    assert {RANGEE, ACCUSE_JOUET} <= set(classeur.etat().fichiers)
    assert classeur.preambule() == "Nous sommes le lundi 2 novembre 2026, il est 11 h."
    assert classeur.empreinte_arrivee("accuse_0412") != classeur.empreinte_arrivee("relance_0412")
