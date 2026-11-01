"""L'instantané daté d'OpenRouter pour les scores publiés de τ²-bench (protocole, partie 6 ; JOURNAL,
entrées 367 et 369), essayé sans réseau."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from ease.instantane_tau2 import (
    URL,
    InstantaneImpossible,
    chemin_instantane,
    dossier_des_instantanes,
    scores_publies,
    telecharger,
    verifier_instantane,
)


def _classement(date: str, **remplace: object) -> bytes:
    contenu: dict[str, object] = {
        "dataset": "benchmark-leaderboard",
        "snapshot_date": date,
        "license": {"name": "CC BY 4.0"},
        "attribution": "Source: OpenRouter (openrouter.ai), licensed under CC BY 4.0",
        "rows": [
            {
                "benchmark": "gpqa_diamond",
                "model_permaslug": "qw/v",
                "provider_name": "auto-routing",
                "accuracy": 0.5,
                "accuracy_std_dev": 0.1,
            },
            {
                "benchmark": "tau_bench_verified_airline",
                "model_permaslug": "qw/v",
                "provider_name": "auto-routing",
                "accuracy": 0.78,
                "accuracy_std_dev": 0.024,
            },
            {
                "benchmark": "tau_bench_verified_airline",
                "model_permaslug": "qw/v",
                "provider_name": "Cerebras",
                "accuracy": 0.77,
                "accuracy_std_dev": 0.05,
            },
            {
                "benchmark": "tau_bench_verified_airline",
                "model_permaslug": "ds/v",
                "provider_name": "auto-routing",
                "accuracy": 0.733333,
                "accuracy_std_dev": None,
            },
        ],
    }
    contenu.update(remplace)
    return json.dumps(contenu).encode()


def test_un_instantane_se_garde_tel_qu_openrouter_le_sert(tmp_path: Path) -> None:
    appels: list[str] = []

    def lire(url: str) -> bytes:
        appels.append(url)
        return _classement("2026-11-03")

    chemin = telecharger("2026-11-03", tmp_path, lire)
    assert chemin == dossier_des_instantanes(tmp_path) / "2026-11-03.json"
    assert chemin.read_bytes() == _classement("2026-11-03")
    assert appels == [URL.format(date="2026-11-03")]
    # Déjà gardé : il ne se retélécharge pas.
    assert telecharger("2026-11-03", tmp_path, lire) == chemin
    assert len(appels) == 1
    assert chemin_instantane(racine=tmp_path) == chemin
    assert chemin_instantane("2026-11-03", tmp_path) == chemin


def test_seule_compte_la_ligne_du_routage(tmp_path: Path) -> None:
    chemin = telecharger("2026-11-03", tmp_path, lambda _: _classement("2026-11-03"))
    jour, scores = scores_publies(chemin)
    assert jour == "2026-11-03"
    assert scores == {"qw/v": (0.78, 0.024), "ds/v": (0.733333, None)}


@pytest.mark.parametrize(
    ("contenu", "motif"),
    [
        (b"<html>pas encore</html>", "pas du JSON"),
        (_classement("2026-11-03", dataset="benchmark-runs"), "pas le classement"),
        (_classement("2026-11-02"), "daté du 2026-11-02"),
        (_classement("2026-11-03", license={"name": "tous droits réservés"}, attribution=""), "CC BY 4.0"),
        (_classement("2026-11-03", rows=[]), "aucune ligne tau_bench_verified_airline"),
    ],
)
def test_un_instantane_douteux_est_refuse_et_rien_ne_s_ecrit(tmp_path: Path, contenu: bytes, motif: str) -> None:
    with pytest.raises(InstantaneImpossible, match=motif):
        telecharger("2026-11-03", tmp_path, lambda _: contenu)
    assert not dossier_des_instantanes(tmp_path).exists()


def test_un_instantane_qui_manque_se_dit(tmp_path: Path) -> None:
    def lire(_: str) -> bytes:
        raise OSError("HTTP Error 404: Not Found")

    with pytest.raises(InstantaneImpossible, match="n'a pas servi l'instantané du 2026-11-03"):
        telecharger("2026-11-03", tmp_path, lire)
    with pytest.raises(InstantaneImpossible, match="make instantane-tau2 DATE=2026-11-03"):
        chemin_instantane("2026-11-03", tmp_path)
    with pytest.raises(InstantaneImpossible, match="aucun instantané"):
        chemin_instantane(racine=tmp_path)
    with pytest.raises(InstantaneImpossible, match="date illisible"):
        telecharger("3 novembre", tmp_path, lire)
    assert verifier_instantane(_classement("2026-11-03"), "2026-11-03")["snapshot_date"] == "2026-11-03"


def test_l_instantane_du_28_octobre_redonne_les_scores_publies_ce_jour_la() -> None:
    # Remarque 47 de la relecture de la sortie : les scores publiés le 28/10, relevés à la main le 26,
    # sont ceux de l'instantané de ce jour, sur la ligne du routage.
    jour, scores = scores_publies(chemin_instantane("2026-10-28"))
    assert jour == "2026-10-28"
    assert round(scores["deepseek/deepseek-v4.1-flash-20261017"][0], 3) == 0.733
    assert scores["deepseek/deepseek-v4.1-flash-20261017"][1] is None
    score, ecart = scores["qwen/qwen3.8-27b-20260814"]
    assert (round(score, 3), round(ecart or 0, 3)) == (0.780, 0.024)
