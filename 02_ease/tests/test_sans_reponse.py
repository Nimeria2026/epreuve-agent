"""Un appel au modèle resté sans réponse : la tâche se refait une fois (protocole, partie 3 ; JOURNAL,
entrée 387). Ce qui est à refaire, refait ou compté en échec ; les cachées sans nom ; le refus de la
publication tant qu'une tâche reste à refaire."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import pytest
from ease.chargement import racine_depot
from ease.contrats.tache import Tache
from ease.donnees_publication import _rassembler_tout  # pyright: ignore[reportPrivateUsage]
from ease.rapport import RapportImpossible
from ease.sans_reponse import DETAIL, a_refaire, bilan, cas_du_lot
from ease.taches import lire_taches

EXEMPLES = racine_depot() / "01_contrats" / "exemples"
TACHES = lire_taches(racine_depot() / "07_taches" / "public")
T01, T02 = TACHES[0], TACHES[1]
CANDIDAT = "agent_essai"
SANS_REPONSE = f"{DETAIL} : pas de réponse en 600 s (ReadTimeout)"


def _resultat(tache: Tache, run: str, repetition: int, arret: str, detail: str | None) -> dict[str, Any]:
    reussie = arret == "termine"
    controles: list[dict[str, Any]] = [
        {
            "numero": i,
            "famille": c.famille,
            "poids": c.poids,
            "score": 1.0 if reussie or i > 1 else 0.0,
            "detail": None if reussie or i > 1 else "contrôle manqué",
        }
        for i, c in enumerate(tache.controles, start=1)
    ]
    return {
        "run": run,
        "tache": {"identifiant": tache.identifiant, "version": tache.version},
        "repetition": repetition,
        "debut_utc": "2026-10-29T18:00:00Z",
        "fin_utc": "2026-10-29T18:01:00Z",
        "arret": arret,
        "detail_arret": detail,
        "controles": controles,
        "score": math.fsum(c["poids"] * c["score"] for c in controles),
        "reussie": reussie,
        "etapes": 7,
        "jetons": {"entree": 1000, "entree_en_cache": 800, "sortie": 100},
        "cout_dollars": 0.001,
        "energie_wh": None,
        "duree_secondes": 60.0,
        "journal": f"journaux/{tache.identifiant}_r{repetition}.jsonl",
    }


def _run(
    dossier_runs: Path, heure: str, essais: list[tuple[Tache, list[str | None]]], candidat: str = CANDIDAT
) -> None:
    """Un run fictif ; chaque essai est None (réussi) ou le détail d'un délai dépassé."""
    identifiant = f"2026-10-29_{heure}_{candidat}"
    dossier = dossier_runs / identifiant
    (dossier / "resultats").mkdir(parents=True)
    (dossier / "journaux").mkdir()
    fiche: dict[str, Any] = json.loads((EXEMPLES / "fiche_de_run_api.json").read_text(encoding="utf-8"))
    fiche.update(
        identifiant=identifiant,
        debut_utc=f"2026-10-29T{heure[:2]}:{heure[2:4]}:{heure[4:]}Z",
        fin_utc="2026-10-29T23:00:00Z",
        statut="termine",
        raison_interruption=None,
        candidat={"identifiant": candidat, "version": "0.1.0"},
        empreinte_prompts=f"sha256:{'3' * 64}",
        repetitions=len(essais[0][1]),
    )
    fiche["jeu_taches"]["taches"] = [{"identifiant": t.identifiant, "version": t.version} for t, _ in essais]
    fiche["juge"] = None
    (dossier / "fiche_de_run.json").write_text(json.dumps(fiche), encoding="utf-8")
    for tache, details in essais:
        for repetition, detail in enumerate(details, start=1):
            arret = "termine" if detail is None else "delai_depasse"
            contenu = _resultat(tache, identifiant, repetition, arret, detail)
            chemin = dossier / "resultats" / f"{tache.identifiant}_r{repetition}.json"
            chemin.write_text(json.dumps(contenu), encoding="utf-8")


def _etats(dossier: Path, taches: list[Tache], cachees: frozenset[str] = frozenset()) -> dict[str, str]:
    return {c.tache.identifiant: c.etat for c in cas_du_lot(CANDIDAT, taches, dossier, cachees, repetitions=2)}


def test_un_appel_sans_reponse_fait_refaire_la_tache(tmp_path: Path) -> None:
    _run(tmp_path, "100000", [(T01, [None, None]), (T02, [None, SANS_REPONSE])])
    assert _etats(tmp_path, [T01, T02]) == {T02.identifiant: "a_refaire"}


def test_le_delai_du_candidat_entier_reste_un_echec_sans_reprise(tmp_path: Path) -> None:
    _run(tmp_path, "100000", [(T01, [None, "candidat arrêté après 7200 s ; voir t01.log"])])
    assert _etats(tmp_path, [T01]) == {}


def test_une_tache_refaite_dans_un_run_plus_recent_n_est_plus_a_refaire(tmp_path: Path) -> None:
    _run(tmp_path, "100000", [(T01, [None, SANS_REPONSE]), (T02, [None, None])])
    _run(tmp_path, "120000", [(T01, [None, None])])
    assert _etats(tmp_path, [T01, T02]) == {T01.identifiant: "refaite"}


def test_l_absence_revenue_dans_le_run_refait_compte_en_echec(tmp_path: Path) -> None:
    _run(tmp_path, "100000", [(T01, [SANS_REPONSE, None])])
    _run(tmp_path, "120000", [(T01, [None, SANS_REPONSE])])
    assert _etats(tmp_path, [T01]) == {T01.identifiant: "en_echec"}
    assert a_refaire(CANDIDAT, [T01], tmp_path, repetitions=2) == []


def test_le_bilan_donne_la_commande_et_ne_nomme_pas_une_tache_cachee(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from ease import sans_reponse
    from ease.sans_reponse import Lot

    _run(tmp_path, "100000", [(T01, [None, SANS_REPONSE]), (T02, [SANS_REPONSE, None])])
    lot = Lot("socle", "le socle", [T01, T02], frozenset({T02.identifiant}), False, "")
    monkeypatch.setattr(sans_reponse, "lots", lambda: [lot])
    texte = bilan(tmp_path, tmp_path / "cachees", [CANDIDAT], repetitions=2)
    court = T01.identifiant.split("_")[0]
    assert f"{CANDIDAT}, le socle : à refaire : {court} et 1 tâche cachée" in texte
    assert f"make mesure CANDIDAT={CANDIDAT} TACHES={court}" in texte
    assert T02.identifiant not in texte and T02.identifiant.split("_")[0] not in texte
    fichier = tmp_path / "cachees" / f"{CANDIDAT}_socle.txt"
    assert fichier.read_text(encoding="utf-8").strip() == T02.identifiant
    assert f"CACHEES=seules TACHES=$(cat {fichier})" in texte


def test_la_publication_refuse_un_lot_qui_a_une_tache_a_refaire(tmp_path: Path) -> None:
    _run(tmp_path, "100000", [(T01, [None, None]), (T02, [None, SANS_REPONSE])])
    with pytest.raises(RapportImpossible, match="à refaire, un appel au modèle resté sans réponse"):
        _rassembler_tout([(CANDIDAT, "Modèle")], [T01, T02], tmp_path, 2, set())
    _run(tmp_path, "120000", [(T02, [None, None])])
    assert len(_rassembler_tout([(CANDIDAT, "Modèle")], [T01, T02], tmp_path, 2, set())) == 1
