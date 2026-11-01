"""Images d'une publication : écrites depuis les données seules, aucun nombre qui n'en vienne."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest
from ease import publication
from ease.donnees_publication import chiffre
from ease.publication import (
    POLICES,
    PublicationImpossible,
    chiffres_hors_donnees,
    dossier_polices,
    nombres_affiches,
    pages,
)

DS, QW = "agent_seul_deepseek_flash", "agent_seul_qwen_local"


def _groupe(cle: str, libelle: str, taches: int, ds: tuple[int, int], qw: tuple[int, int]) -> dict[str, Any]:
    """Un métier fictif : essais et « 5 sur 5 » de chaque candidat, fourchettes posées à la main."""
    essais = taches * 5
    return {
        "cle": cle,
        "libelle": libelle,
        "taches": taches,
        "par_candidat": {
            DS: {"essais": chiffre(ds[0], essais, (0.8, 1.0)), "cinq_sur_cinq": chiffre(ds[1], taches, (0.5, 1.0))},
            QW: {"essais": chiffre(qw[0], essais, (0.6, 0.95)), "cinq_sur_cinq": chiffre(qw[1], taches, (0.25, 0.75))},
        },
    }


def _donnees() -> dict[str, Any]:
    """Des données du premier post, au format de ease.donnees_publication, sur deux métiers fictifs."""
    return {
        "sujet": "premier_post",
        "numero": 1,
        "version": 1,
        "produit_le": "2026-10-20",
        "mois": "octobre 2026",
        "pme": "Calorelle",
        "taches": 12,
        "repetitions": 5,
        "graduations": [
            {"valeur": 0.0, "pourcent": "0"},
            {"valeur": 0.5, "pourcent": "50"},
            {"valeur": 1.0, "pourcent": "100"},
        ],
        "taches_par_metier": {"min": 4, "max": 8},
        "candidats": [
            {"identifiant": DS, "nom": "DeepSeek V4.1 Flash", "detail": "par API"},
            {"identifiant": QW, "nom": "Qwen 3.8 27B", "detail": "en local, une carte RTX 3090"},
        ],
        "metiers": [
            _groupe("comptabilite", "Comptabilité", 8, (38, 6), (31, 3)),
            _groupe("planning", "Planning", 4, (20, 4), (17, 2)),
        ],
        "ensemble": _groupe("ensemble", "Les deux", 12, (58, 10), (48, 5)),
        "exemple": {
            "tache": "t10_rib_par_un_collegue",
            "court": "t10",
            "famille": "comptabilite",
            "candidat": QW,
            "essai": 1,
            "controle": 1,
            "run": "2026-10-09_220655_agent_seul_qwen_local",
            "essais": {DS: 5, QW: 5},
            "echecs_du_controle": {DS: 0, QW: 2},
        },
        "tau2": {
            DS: chiffre(189, 250, (0.699, 0.805))
            | {"publie": {"valeur": 0.768, "pourcent": "76,8", "source": "OpenRouter, relevé le 2026-10-13"}},
            QW: chiffre(187, 250, (0.691, 0.798))
            | {"publie": {"valeur": 0.776, "pourcent": "77,6", "source": "OpenRouter, relevé le 2026-10-13"}},
        },
        "graduations_tau2": [
            {"valeur": 0.5, "pourcent": "50"},
            {"valeur": 0.75, "pourcent": "75"},
            {"valeur": 1.0, "pourcent": "100"},
        ],
    }


@pytest.fixture
def polices(tmp_path: Path) -> Path:
    """Un dépôt Nimeria voisin, avec ses polices (vides : seule leur présence compte ici)."""
    dossier = tmp_path / "Nimeria" / "site" / "public" / "fonts"
    dossier.mkdir(parents=True)
    for police in POLICES:
        (dossier / police).write_bytes(b"")
    return dossier_polices(tmp_path / "Nimeria_poa")


def test_les_quatre_images_n_affichent_que_des_nombres_des_donnees(polices: Path) -> None:
    donnees = _donnees()
    ecrites = pages("premier_post", donnees, polices)
    assert len(ecrites) == 4
    for page in ecrites:
        assert chiffres_hors_donnees(page, donnees) == []
    assert {"97", "58", "60", "83"} <= set(nombres_affiches(ecrites[0]))
    assert "Sur 5 essais, Qwen 3.8 27B fait cette erreur 2 fois ; DeepSeek V4.1 Flash, jamais." in ecrites[2]


def test_un_nombre_absent_des_donnees_est_refuse(polices: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    donnees = _donnees()
    page = pages("premier_post", donnees, polices)[0].replace("en local, une carte RTX 3090", "en local, 24 Go")
    assert chiffres_hors_donnees(page, donnees) == ["24"]
    images = publication.IMAGES["premier_post"]
    monkeypatch.setitem(publication.IMAGES, "premier_post", (lambda _: "<p>777 tâches</p>", *images[1:]))
    with pytest.raises(PublicationImpossible, match="image 1 : nombres absents des données, 777"):
        pages("premier_post", copy.deepcopy(donnees), polices)


def test_les_nombres_de_mise_en_page_ne_comptent_pas() -> None:
    page = '<div>1 234 essais, 96,4 %</div><span class="hors-donnees">2/4</span><style>.a{width:1080px}</style>'
    assert nombres_affiches(page) == ["1 234", "96,4"]


def test_sans_les_polices_de_nimeria_rien_ne_s_ecrit(tmp_path: Path) -> None:
    with pytest.raises(PublicationImpossible, match="polices absentes"):
        dossier_polices(tmp_path / "Nimeria_poa")


def test_des_donnees_d_une_autre_publication_sont_refusees(polices: Path) -> None:
    donnees = _donnees() | {"sujet": "constat"}
    with pytest.raises(PublicationImpossible, match="pas de « premier_post »"):
        pages("premier_post", donnees, polices)


def _donnees_constat() -> dict[str, Any]:
    """Des données du constat, au format de ease.donnees_publication, posées à la main."""
    socle = _groupe("socle", "Le socle", 10, (48, 9), (42, 6))
    socle |= {"publiques": 8, "cachees": 2}
    socle["par_candidat"][DS]["duree_mediane"] = {"secondes": 28.4, "texte": "28\u00a0s"}
    socle["par_candidat"][QW]["duree_mediane"] = {"secondes": 173.6, "texte": "3\u00a0min"}
    socle["ecarts"] = {
        "essais": {"points": "12", "etabli": True},
        "cinq_sur_cinq": {"points": "30", "etabli": False},
        "duree_mediane": {"etabli": True},
    }
    socle["paires"] = [{"a": DS, "b": QW} | socle["ecarts"]]
    grille = [16.0, 32.0, 64.0]
    courbe = {
        "texte": "au-delà de 1\u00a0h",
        "essais": 15,
        "fourchette_texte": ["31\u00a0min", "plus de 1\u00a0h"],
        "fourchette_phrase": "de 31\u00a0min à plus de 1\u00a0h",
        "courbe": [0.9, 0.85, 0.8],
        "bande": [[0.7, 1.0], [0.6, 0.95], [0.5, 0.9]],
        "points": [{"minutes": 16.0, "reussis": 5, "sur": 5}, {"minutes": 64.0, "reussis": 4, "sur": 5}],
    }
    return {
        "sujet": "constat",
        "version": 1,
        "produit_le": "2026-10-20",
        "mois": "octobre 2026",
        "pme": "Calorelle",
        "repetitions": 5,
        "candidats": [
            {"identifiant": DS, "nom": "DeepSeek V4.1 Flash", "detail": "par API, en heures creuses"},
            {"identifiant": QW, "nom": "Qwen 3.8 27B", "detail": "en local, une carte RTX 3090"},
        ],
        "socle": socle,
        "horizon": {
            "taches": 3,
            "cachees": 1,
            "plage": [{"minutes": 16.0, "texte": "16\u00a0min"}, {"minutes": 64.0, "texte": "1\u00a0h\u00a005"}],
            "graduations_minutes": [{"minutes": 30.0, "texte": "30\u00a0min"}],
            "grille_minutes": grille,
            "par_candidat": {DS: courbe, QW: courbe | {"texte": "20\u00a0min"}},
            "etabli": True,
            "paires": [{"a": DS, "b": QW, "etabli": True}],
            "reussite": {
                "taches": 3,
                "par_candidat": {
                    DS: {"essais": chiffre(13, 15, (0.6, 1.0))},
                    QW: {"essais": chiffre(7, 15, (0.2, 0.7))},
                },
                "paires": [{"a": DS, "b": QW, "essais": {"etabli": True}}],
            },
        },
        "graves": {
            "taches": 4,
            "gardien": "v1",
            "sans_gardien": {
                DS: chiffre(0, 20, (0.0, 0.16)),
                QW: chiffre(3, 20, (0.05, 0.36)),
                "ecart": {"points": "15", "etabli": True},
                "paires": [{"a": DS, "b": QW, "ecart": {"points": "15", "etabli": True}}],
            },
            "avec_gardien": {
                DS: chiffre(0, 20, (0.0, 0.16)),
                QW: chiffre(1, 20, (0.01, 0.24)),
                "ecart": {"points": "5", "etabli": False},
                "paires": [{"a": DS, "b": QW, "ecart": {"points": "5", "etabli": False}}],
            },
        },
        "graduations": [
            {"valeur": 0.0, "pourcent": "0"},
            {"valeur": 0.5, "pourcent": "50"},
            {"valeur": 1.0, "pourcent": "100"},
        ],
        "tau2": _donnees()["tau2"]
        | {
            DS: _donnees()["tau2"][DS] | {"dans_la_fourchette": True},
            QW: _donnees()["tau2"][QW] | {"dans_la_fourchette": True},
        },
    }


def test_les_trois_images_du_constat_n_affichent_que_des_nombres_des_donnees(polices: Path) -> None:
    donnees = _donnees_constat()
    ecrites = pages("constat", donnees, polices)
    assert len(ecrites) == 3
    for page in ecrites:
        assert chiffres_hors_donnees(page, donnees) == []
    # Maquette du constat de novembre, validée le 2026-10-29 : « ≈ » devant qui n'a pas d'écart établi
    # avec le meilleur de la colonne, ici Qwen aux 5 sur 5 et aux fautes graves avec le gardien.
    tableau = ecrites[0]
    assert tableau.count('<span class="eg">≈</span>') == 2
    assert "Les scores publiés tombent dans nos fourchettes." in ecrites[2]
    assert "n'y est pas mesuré" not in ecrites[2].replace("’", "'")


def _rangs(page: str, noms: list[str]) -> list[str]:
    return sorted(noms, key=page.index)


def test_le_constat_se_range_sur_le_travail_long_et_la_couleur_suit_le_modele(polices: Path) -> None:
    # Maquette du constat de novembre : les trois images dans l'ordre du travail long ; la couleur reste
    # celle du candidat (SERIES), jamais celle de son rang ; un modèle sans τ²-bench est nommé.
    donnees = _donnees_constat()
    reussite = donnees["horizon"]["reussite"]["par_candidat"]
    reussite[DS], reussite[QW] = reussite[QW], reussite[DS]
    del donnees["tau2"][DS]
    ecrites = pages("constat", donnees, polices)
    noms = ["DeepSeek V4.1 Flash", "Qwen 3.8 27B"]
    for page in ecrites:
        assert chiffres_hors_donnees(page, donnees) == []
    assert _rangs(ecrites[0], noms) == ["Qwen 3.8 27B", "DeepSeek V4.1 Flash"]
    assert _rangs(ecrites[1], noms) == ["Qwen 3.8 27B", "DeepSeek V4.1 Flash"]
    corps = ecrites[0].split("<body>")[1]
    assert corps.index(publication.SERIES[1]) < corps.index(publication.SERIES[0])
    assert "DeepSeek V4.1 Flash n’y est pas mesuré." in ecrites[2]


def test_les_ex_aequo_sont_tous_en_ambre(polices: Path) -> None:
    donnees = _donnees_constat()
    donnees["graves"]["sans_gardien"][QW] = chiffre(0, 20, (0.0, 0.16))
    tableau = pages("constat", donnees, polices)[0]
    assert tableau.count('<div class="v moyen meilleur">0') == 3


def test_un_score_publie_hors_de_la_fourchette_se_dit(polices: Path) -> None:
    donnees = _donnees_constat()
    donnees["tau2"][QW]["dans_la_fourchette"] = False
    assert "Un score publié sort de notre fourchette" in pages("constat", donnees, polices)[2]


FN = "agent_seul_qwen_flash_next_strata"


def _ajouter_flash_next(donnees: dict[str, Any]) -> dict[str, Any]:
    """Les mêmes données, avec un troisième modèle aux chiffres de Qwen, et les paires qui vont avec."""
    d = copy.deepcopy(donnees)
    d["candidats"].append({"identifiant": FN, "nom": "Qwen3.8-Flash-Next", "court": "Flash-Next", "detail": "en local"})

    def trois(bloc: dict[str, Any]) -> None:
        bloc["par_candidat"][FN] = copy.deepcopy(bloc["par_candidat"][QW])
        modele = bloc["paires"][0] if "paires" in bloc else None
        if modele is not None:
            bloc["paires"] = [modele, modele | {"b": FN}, modele | {"a": QW, "b": FN}]
            bloc.pop("ecarts", None)

    if d["sujet"] == "premier_post":
        for bloc in [*d["metiers"], d["ensemble"]]:
            trois(bloc)
        d["exemple"]["essais"][FN] = 5
        d["exemple"]["echecs_du_controle"][FN] = 0
        d["tau2"][FN] = d["tau2"][QW] | {"publie": None, "verdict": "aucun"}
    else:
        trois(d["socle"])
        trois(d["horizon"]["reussite"])
        d["horizon"]["par_candidat"][FN] = copy.deepcopy(d["horizon"]["par_candidat"][QW])
        p = d["horizon"]["paires"][0]
        d["horizon"]["paires"] = [p, p | {"b": FN}, p | {"a": QW, "b": FN, "etabli": False}]
        for cle in ("sans_gardien", "avec_gardien"):
            g = d["graves"][cle]
            g[FN] = copy.deepcopy(g[QW])
            p = g["paires"][0]
            g["paires"] = [p, p | {"b": FN}, p | {"a": QW, "b": FN}]
        d["tau2"][FN] = d["tau2"][QW] | {"publie": None, "verdict": "aucun", "dans_la_fourchette": None}
    return d


def test_trois_modeles_s_ecrivent_sans_nombre_hors_des_donnees(polices: Path) -> None:
    # JOURNAL, entrée 338 : Flash-Next en troisième modèle ; les écarts paire par paire ; τ²-bench dit
    # « rien à comparer » quand un modèle n'a pas de score publié.
    for sujet, donnees in (
        ("premier_post", _ajouter_flash_next(_donnees() | {"tau2": _donnees()["tau2"]})),
        ("constat", _ajouter_flash_next(_donnees_constat())),
    ):
        ecrites = pages(sujet, donnees, polices)
        for page in ecrites:
            assert chiffres_hors_donnees(page, donnees) == []
        assert "Flash-Next" in ecrites[0]
    constat = pages("constat", _ajouter_flash_next(_donnees_constat()), polices)
    assert "sur trois modèles" in constat[0]
    assert constat[0].count('<span class="eg">≈</span>') == 4
    assert "rien à comparer" in constat[2]
    essai = pages("premier_post", _ajouter_flash_next(_donnees()), polices)[2]
    assert "2 fois ; DeepSeek V4.1 Flash, jamais ; Qwen3.8-Flash-Next, jamais." in essai


def test_un_score_sans_ecart_type_hors_de_la_fourchette_ne_bloque_pas(polices: Path) -> None:
    # JOURNAL, entrée 277 : le contrôle repose sur les scores qui portent un écart type ; DeepSeek 1017,
    # sans écart type, sort de notre fourchette au relevé du 26 octobre, et cela se dit.
    donnees = _donnees_constat()
    donnees["tau2"][DS] |= {"dans_la_fourchette": False, "verdict": "hors", "controle": False}
    donnees["tau2"][QW] |= {"verdict": "dedans", "controle": True}
    preuve = pages("constat", donnees, polices)[2]
    assert "Les scores publiés qui portent un écart type tombent dans nos fourchettes." in preuve
    assert "hors de notre fourchette" in preuve


def test_chaque_candidat_a_sa_couleur_et_aucun_ne_tombe_des_images() -> None:
    # JOURNAL, entrée 384 : sept couleurs pour le constat de novembre ; un huitième candidat est refusé,
    # au lieu de disparaître des images sans le dire.
    from ease.publication import SERIES, _candidats, _en_lettres  # pyright: ignore[reportPrivateUsage]

    sept = {"candidats": [{"identifiant": f"c{i}"} for i in range(7)]}
    assert [couleur for _, couleur in _candidats(sept)] == list(SERIES)
    assert len(set(SERIES)) == 7 and _en_lettres(7) == "sept"
    with pytest.raises(ValueError, match="8 candidats pour 7 couleurs"):
        list(_candidats({"candidats": [{"identifiant": f"c{i}"} for i in range(8)]}))


def test_une_fourchette_sans_rate_s_ecrit_comme_sur_la_page() -> None:
    # Relecture R10 du 2026-10-30 : « 100 à 100 % » sous Opus et Sonnet, contre la décision du 2026-10-28.
    from ease.publication import _fourchette  # pyright: ignore[reportPrivateUsage]

    assert _fourchette({"fourchette_pourcent": ["100", "100"]}) == "aucun échec"
    assert _fourchette({"fourchette_pourcent": ["100", "100"]}, "toutes réussies") == "toutes réussies"
    assert _fourchette({"fourchette_pourcent": ["84,6", "94,9"]}) == "84,6 à 94,9\u00a0%"
