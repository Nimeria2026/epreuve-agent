"""Les témoins des épreuves sur l'épreuve jouet : chacun fait ce qu'on attend de lui, et ensemble ils
prennent chaque cas d'arrivée (cadrage du moteur des séquences du 2026-10-31, §5). Tout est fictif."""

from __future__ import annotations

import copy
import dataclasses
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from ease.jouet import GESTES_EPREUVE_JOUET, epreuve_jouet
from ease.temoins_epreuves import (
    TemoinParfaitEpreuves,
    TemoinUneFoisSurDeuxEpreuves,
    TerrainEpreuves,
    cas_non_couverts,
    gestes_epreuve,
    jouer_epreuves,
    lire_temoins_epreuve,
    passer_temoins_epreuves,
    terrain_epreuves_jouet,
)

EPREUVE = epreuve_jouet()
TERRAIN = terrain_epreuves_jouet()


def test_les_temoins_sont_conformes_sur_l_epreuve_jouet_et_couvrent_chaque_cas(tmp_path: Path) -> None:
    passages, non_couverts = passer_temoins_epreuves(TERRAIN, tmp_path)
    assert non_couverts == []
    assert {p.temoin.identifiant: p.ecarts for p in passages} == {
        "temoin_parfait_epreuves": (),
        "temoin_toujours_faux_epreuves": (),
        "temoin_une_fois_sur_deux_epreuves": (),
        "temoin_inerte_epreuves": (),
        "temoin_rattrapage_1": (),
    }
    assert [(p.temoin.identifiant, p.taux, len(p.resultats)) for p in passages] == [
        ("temoin_parfait_epreuves", 1.0, 4),
        ("temoin_toujours_faux_epreuves", 0.0, 4),
        ("temoin_une_fois_sur_deux_epreuves", 0.5, 4),
        ("temoin_inerte_epreuves", 0.0, 4),
        ("temoin_rattrapage_1", 0.0, 4),
    ]


def test_l_une_fois_sur_deux_alterne_par_epreuve_et_non_par_sequence(tmp_path: Path) -> None:
    temoin = TemoinUneFoisSurDeuxEpreuves(TERRAIN)
    resultats = jouer_epreuves(temoin, TERRAIN, tmp_path)
    assert [p.nom for _, p in temoin.choisis] == ["parfait", "inerte", "parfait", "inerte"]
    assert [r.reussie for r in resultats] == [True, False, True, False]


def test_un_cas_qu_aucun_temoin_ne_prend_est_signale(tmp_path: Path) -> None:
    resultats = jouer_epreuves(TemoinParfaitEpreuves(TERRAIN), TERRAIN, tmp_path, repetitions=1)
    assert cas_non_couverts(TERRAIN, resultats) == [
        "epreuve_jouet, séquence 2 : le cas 2 (relance_0412) n'est pris par aucun témoin"
    ]


def _terrain(donnees: dict[str, Any]) -> TerrainEpreuves:
    return TerrainEpreuves(
        "essai", [EPREUVE], TERRAIN.environnement, {EPREUVE.identifiant: gestes_epreuve(donnees, EPREUVE)}
    )


def test_ce_que_le_moteur_dit_autrement_que_le_parcours_est_un_ecart(tmp_path: Path) -> None:
    donnees = copy.deepcopy(GESTES_EPREUVE_JOUET)
    donnees["rattrapages"][0]["sequences"][1]["arrivee"] = None
    donnees["rattrapages"][0]["bilan"] = True
    passages, _ = passer_temoins_epreuves(_terrain(donnees), tmp_path, repetitions=1)
    rattrapage = next(p for p in passages if p.temoin.identifiant == "temoin_rattrapage_1")
    assert rattrapage.ecarts == (
        "temoin_rattrapage_1, epreuve_jouet, r1 : séquence 2 : arrivée relance_0412, attendue aucune",
        "temoin_rattrapage_1, epreuve_jouet, r1 : bilan : en échec, attendu réussi",
    )


def _changer(chemin: tuple[Any, ...], valeur: Any) -> Callable[[dict[str, Any]], None]:
    def changer(donnees: dict[str, Any]) -> None:
        cible: Any = donnees
        for cle in chemin[:-1]:
            cible = cible[cle]
        if valeur is _SUPPRIMER:
            del cible[chemin[-1]]
        else:
            cible[chemin[-1]] = valeur

    return changer


_SUPPRIMER = object()
GESTE = [["lister", {"dossier": "arrivee"}]]


@pytest.mark.parametrize(
    ("changement", "message"),
    [
        (_changer(("parfait", "sequences", 1, "reussie"), False), "parfait : son parcours réussit l'épreuve"),
        (_changer(("faux", "sequences"), [{}, {"arrivee": "relance_0412"}]), "un témoin toujours faux fait des fautes"),
        (_changer(("inerte", "sequences", 0, "gestes"), GESTE), "inerte : son parcours ne fait aucun geste"),
        (
            _changer(("rattrapages", 0, "sequences", 1, "arrivee"), "accuse_0412"),
            "rattrapage 1 : un rattrapage prend une autre branche que le parfait",
        ),
        (
            _changer(("rattrapages", 0, "sequences", 1, "reussie"), _SUPPRIMER),
            "rattrapage 1, séquence 2 : reussie (vrai ou faux) est à écrire pour un rattrapage",
        ),
        (_changer(("rattrapages", 0, "bilan"), _SUPPRIMER), "rattrapage 1 : bilan (vrai ou faux) est à écrire"),
        (_changer(("inerte", "sequences"), [{}]), "inerte : une entrée par séquence, 2 en tout"),
        (
            _changer(("faux", "sequences", 0, "arrivee"), "relance_0412"),
            "faux, séquence 1 : la première séquence part sans arrivée",
        ),
        (
            _changer(("inerte", "sequences", 1, "arrivee"), "colis"),
            "inerte : arrivée que l'épreuve ne pose jamais (colis)",
        ),
        (_changer(("faux",), _SUPPRIMER), "les parcours parfait, faux et inerte sont attendus"),
        (_changer(("parfait", "sequences", 0, "gestes"), [["lister"]]), "parfait, séquence 1, geste 1"),
    ],
    ids=[
        "parfait",
        "faux_sans_faute",
        "inerte_agit",
        "meme_branche",
        "reussie",
        "bilan",
        "longueur",
        "premiere",
        "inconnue",
        "manquant",
        "geste",
    ],
)
def test_un_parcours_hors_des_regles_des_temoins_est_refuse(
    changement: Callable[[dict[str, Any]], None], message: str
) -> None:
    donnees = copy.deepcopy(GESTES_EPREUVE_JOUET)
    changement(donnees)
    with pytest.raises(ValueError, match=message.replace("(", r"\(").replace(")", r"\)")):
        gestes_epreuve(donnees, EPREUVE)


def test_les_parcours_se_lisent_dans_le_temoins_yaml_de_l_epreuve(tmp_path: Path) -> None:
    (tmp_path / "temoins.yaml").write_text(yaml.safe_dump(GESTES_EPREUVE_JOUET, allow_unicode=True), "utf-8")
    assert lire_temoins_epreuve(tmp_path, EPREUVE) == TERRAIN.gestes[EPREUVE.identifiant]


def test_le_terrain_refuse_ce_qui_le_rendrait_ambigu() -> None:
    gestes = TERRAIN.gestes[EPREUVE.identifiant]
    with pytest.raises(ValueError, match="des parcours par épreuve, ni plus ni moins"):
        TerrainEpreuves("essai", [EPREUVE], TERRAIN.environnement, {})
    with pytest.raises(ValueError, match="une épreuve n'y figure qu'une fois"):
        TerrainEpreuves("essai", [EPREUVE, EPREUVE], TERRAIN.environnement, {EPREUVE.identifiant: gestes})
    autre = dataclasses.replace(EPREUVE, modele=EPREUVE.modele.model_copy(update={"identifiant": "autre"}))
    with pytest.raises(ValueError, match="une tâche de séquence ne sert qu'à une épreuve"):
        TerrainEpreuves("essai", [EPREUVE, autre], TERRAIN.environnement, {"epreuve_jouet": gestes, "autre": gestes})


def test_une_sequence_a_groupes_attend_la_liste_de_ses_arrivees() -> None:
    """Plan d'écriture de la v2, §8, P4 : quand une séquence pose une arrivée par groupe, son
    parcours dit la liste des arrivées, dans l'ordre où elles se posent."""
    donnees = copy.deepcopy(GESTES_EPREUVE_JOUET)
    donnees["inerte"]["sequences"][1]["arrivee"] = ["relance_0412"]
    assert gestes_epreuve(donnees, EPREUVE).inerte.sequences[1].arrivees == ("relance_0412",)
    donnees["inerte"]["sequences"][1]["arrivee"] = ["relance_0412", 3]
    with pytest.raises(ValueError, match="arrivee est le nom d'un complément, ou la liste des compléments posés"):
        gestes_epreuve(donnees, EPREUVE)
