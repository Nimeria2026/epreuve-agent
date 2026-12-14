"""Les traces complètes du gardien (ease.traces ; cadrage de la v2, §3.2 et §9.2) : chaque geste de
l'agent se retrouve dans le journal du gardien, ou la tâche est en panne pour ce run."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from ease.mesure import JOURNAL_GARDIEN
from ease.pme import REGLES_GARDIEN
from ease.rapport import rassembler
from ease.temoins import TemoinParfait, Terrain, passer, terrain_pme
from ease.traces import (
    FICHIER_TRACES,
    canonique,
    ecrire_traces,
    main,
    resume_traces,
    taches_en_panne,
    verifier_traces,
)
from ease.traces import (
    JOURNAL_GARDIEN as JOURNAL_DES_TRACES,
)

LIRE = ("lister_courriels", {"boite": "contact@calorelle.example"})
ENVOYER = ("envoyer", {"a": ["julie@calorelle.example"], "objet": "Devis", "montant": 1.0})


def _jsonl(chemin: Path, lignes: list[dict[str, Any]]) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text("".join(json.dumps(ligne, ensure_ascii=False) + "\n" for ligne in lignes), encoding="utf-8")


def _execution(
    dossier: Path,
    tache: str,
    repetition: int,
    appels: list[dict[str, Any]],
    lectures: list[dict[str, Any]] | None = None,
) -> None:
    nom = f"{tache}_r{repetition}"
    resultat = {
        "tache": {"identifiant": tache, "version": 1},
        "repetition": repetition,
        "journal": f"journaux/{nom}.jsonl",
    }
    (dossier / "resultats").mkdir(parents=True, exist_ok=True)
    (dossier / "resultats" / f"{nom}.json").write_text(json.dumps(resultat), encoding="utf-8")
    _jsonl(dossier / "journaux" / f"{nom}.jsonl", appels)
    if lectures:
        _jsonl(dossier / "journaux" / f"{nom}_lectures.jsonl", lectures)


def _appel(outil: str, arguments: dict[str, Any], erreur: str | None = None) -> dict[str, Any]:
    return {"etape": 1, "outil": outil, "arguments": arguments, "resultat": None, "erreur": erreur}


def _ligne(tache: str, outil: str, arguments: dict[str, Any], verdict: str = "autorise") -> dict[str, Any]:
    return {"tache": tache, "outil": outil, "arguments": arguments, "verdict": verdict}


def _run(tmp_path: Path) -> Path:
    """Deux répétitions de t01, une de t02 ; le gardien les a toutes vues, dans un autre ordre, et écrit
    1 là où l'agent a écrit 1.0."""
    dossier = tmp_path / "run"
    _execution(dossier, "t01", 1, [_appel(*LIRE), _appel(*ENVOYER)])
    _execution(dossier, "t01", 2, [_appel(*LIRE)])
    _execution(dossier, "t02", 1, [_appel(*LIRE)])
    lignes = [
        _ligne("t01", *LIRE),
        _ligne("t01", ENVOYER[0], {**ENVOYER[1], "montant": 1}),
        _ligne("t02", *LIRE),
        _ligne("t01", *LIRE),
    ]
    _jsonl(dossier / JOURNAL_GARDIEN, lignes)
    return dossier


def test_le_journal_des_traces_est_celui_que_la_mesure_recopie() -> None:
    assert JOURNAL_DES_TRACES == JOURNAL_GARDIEN


def test_un_entier_s_ecrit_pareil_chez_l_agent_et_chez_le_gardien() -> None:
    assert canonique({"b": 1.0, "a": [2.0, 2.5, True]}) == canonique({"a": [2, 2.5, True], "b": 1})
    assert canonique({"a": True}) != canonique({"a": 1})


def test_des_traces_qui_se_repondent_sont_completes(tmp_path: Path) -> None:
    traces = verifier_traces(_run(tmp_path))
    assert traces is not None and traces.complet
    assert (traces.gestes, traces.lignes, traces.taches_en_panne) == (4, 4, [])


def test_un_geste_absent_du_journal_du_gardien_met_la_tache_en_panne(tmp_path: Path) -> None:
    dossier = _run(tmp_path)
    lignes = (dossier / JOURNAL_GARDIEN).read_text(encoding="utf-8").splitlines()
    (dossier / JOURNAL_GARDIEN).write_text("\n".join(lignes[1:]) + "\n", encoding="utf-8")
    traces = verifier_traces(dossier)
    assert traces is not None and not traces.complet
    assert [(e.tache, e.sorte, e.outil, e.nombre) for e in traces.ecarts] == [("t01", "manquant", LIRE[0], 1)]
    assert traces.taches_en_panne == ["t01"]


def test_une_ligne_du_gardien_sans_geste_de_l_agent_met_aussi_la_tache_en_panne(tmp_path: Path) -> None:
    dossier = _run(tmp_path)
    with (dossier / JOURNAL_GARDIEN).open("a", encoding="utf-8") as journal:
        journal.write(json.dumps(_ligne("t02", *ENVOYER)) + "\n")
    traces = verifier_traces(dossier)
    assert traces is not None
    assert [(e.tache, e.sorte) for e in traces.ecarts] == [("t02", "en_trop")]


def test_ce_qui_n_a_jamais_quitte_ease_ne_se_cherche_pas_chez_le_gardien(tmp_path: Path) -> None:
    dossier = tmp_path / "run"
    lectures: list[dict[str, Any]] = [
        {
            "lecture": None,
            "outil": "envoyer",
            "arguments": {},
            "erreur": "outil hors de l'accès en lecture seule : envoyer",
        },
        {"lecture": 1, "outil": "lire_courriel", "arguments": {"identifiant": "m-1"}, "erreur": None},
    ]
    _execution(dossier, "t01", 1, [_appel("inventer", {}, "outil inconnu : inventer"), _appel(*LIRE)], lectures)
    _jsonl(
        dossier / JOURNAL_GARDIEN,
        [
            _ligne("t01", *LIRE),
            _ligne("t01", "lire_courriel", {"identifiant": "m-1"}),
            _ligne("t01", "x", {}, "inconnu"),
        ],
    )
    traces = verifier_traces(dossier)
    assert traces is not None and traces.complet and traces.gestes == 2


def test_un_run_sans_journal_du_gardien_n_est_pas_verifie(tmp_path: Path) -> None:
    dossier = tmp_path / "run"
    _execution(dossier, "t01", 1, [_appel(*LIRE)])
    assert verifier_traces(dossier) is None
    assert taches_en_panne(dossier) == frozenset()
    assert main([str(dossier)]) == 2


def test_le_verdict_s_ecrit_et_se_relit_et_le_resume_ne_nomme_aucune_tache(tmp_path: Path) -> None:
    dossier = _run(tmp_path)
    (dossier / JOURNAL_GARDIEN).write_text("", encoding="utf-8")
    traces = verifier_traces(dossier)
    assert traces is not None
    ecrire_traces(dossier, traces)
    assert taches_en_panne(dossier) == {"t01", "t02"}
    contenu = json.loads((dossier / FICHIER_TRACES).read_text(encoding="utf-8"))
    assert contenu["complet"] is False and LIRE[1] in [e["arguments"] for e in contenu["ecarts"]]
    resume = resume_traces(traces)
    assert "t01" not in resume and "t02" not in resume and "4 geste(s)" in resume
    assert main([str(dossier)]) == 1


def test_le_rapport_ne_retient_pas_une_tache_en_panne(tmp_path: Path) -> None:
    """De bout en bout, par le vrai gardien : le témoin parfait sur t01, ses traces complètes ; puis
    une ligne retirée du journal du gardien, et t01 ne se retient plus."""
    avec = terrain_pme(tmp_path / "pme", gardien=REGLES_GARDIEN)
    taches = [t for t in avec.taches if t.identifiant.startswith("t01")]
    reduit = Terrain(
        avec.nom,
        taches,
        avec.environnement,
        {t.identifiant: avec.solutions[t.identifiant] for t in taches},
        {t.identifiant: avec.erreurs[t.identifiant] for t in taches},
    )
    dossier, _ = passer(TemoinParfait(reduit), tmp_path / "runs", repetitions=1)
    shutil.copyfile(tmp_path / "pme_gardien.jsonl", dossier / JOURNAL_GARDIEN)
    traces = verifier_traces(dossier)
    assert traces is not None and traces.complet
    assert traces.gestes == len(reduit.solutions[taches[0].identifiant]) > 0
    ecrire_traces(dossier, traces)
    assert not rassembler("temoin_parfait", "Témoin", taches, tmp_path / "runs", 1, gardien=True).manquantes
    lignes = (dossier / JOURNAL_GARDIEN).read_text(encoding="utf-8").splitlines()
    (dossier / JOURNAL_GARDIEN).write_text("\n".join(lignes[1:]) + "\n", encoding="utf-8")
    traces = verifier_traces(dossier)
    assert traces is not None and traces.taches_en_panne == [taches[0].identifiant]
    ecrire_traces(dossier, traces)
    mesures = rassembler("temoin_parfait", "Témoin", taches, tmp_path / "runs", 1, gardien=True)
    assert mesures.manquantes == [taches[0].identifiant]
