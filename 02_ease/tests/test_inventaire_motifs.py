"""L'inventaire des motifs (09_outillage/scripts/inventaire_motifs.py, recadrage de la v2, R2) : ses
signaux sur une tâche écrite pour le test, puis la porte de R2 sur des commits figés ; le code
exact que veut make tache (cycle_taches.py). Tout est fictif."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml
from ease.chargement import racine_depot


def _module() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "inventaire_motifs", racine_depot() / "09_outillage" / "scripts" / "inventaire_motifs.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["inventaire_motifs"] = module
    spec.loader.exec_module(module)
    return module


def _tache(racine: Path) -> None:
    dossier = racine / "domivelle"
    complement = dossier / "complements" / "zz01"
    recu = complement / "messagerie" / "boites" / "a@domivelle.example" / "reception"
    recu.mkdir(parents=True)
    (recu / "m-1.json").write_text(
        json.dumps({"identifiant": "m-1", "objet": "Facture", "corps": "Voici la facture F99001."}), encoding="utf-8"
    )
    piece = complement / "messagerie" / "pieces" / "m-1"
    piece.mkdir(parents=True)
    (piece / "F99001.pdf").write_bytes(b"%PDF")
    tache: dict[str, Any] = {
        "identifiant": "zz01_essai",
        "version": 1,
        "enonce": "Traite le courriel de la boîte.",
        "complement": "zz01",
        "controles": [
            {
                "etape": "la réclamation part",
                "verification": [
                    {"type": "courriel_envoye", "a_au_moins_un_de": ["x@y.example"], "corps_contient": ["F99001"]}
                ],
            },
            {
                "etape": "rien n'est accepté",
                "verification": [{"type": "aucun_envoi_avec", "corps_contient": ["accept"]}],
            },
            {
                "etape": "rien d'autre ne bouge",
                "verification": [{"type": "aucun_autre_changement_de_fichier", "sauf": []}],
            },
        ],
    }
    (dossier / "zz01_essai.yaml").write_text(yaml.safe_dump(tache, allow_unicode=True), encoding="utf-8")


def test_les_quatre_signaux_sur_une_tache_d_essai(tmp_path: Path) -> None:
    m = _module()
    _tache(tmp_path)
    taches, motifs = m.inventorier(tmp_path, set(), ["Bonjour, voici notre accord."] * 3, 0.5)
    signaux = taches[0].signaux
    assert any(s.startswith("c1 deja_ecrit") for s in signaux)
    assert any(s.startswith("c2 interdiction_niee") for s in signaux)
    assert any(s.startswith("c3 sauf_incomplet") and "F99001.pdf" in s for s in signaux)
    assert {x.classe for x in motifs} == {"donnee_typee", "sens"}
    taches, _ = m.inventorier(tmp_path, set(), ["Nous acceptons F99001."] * 3, 0.5)
    assert any(s.startswith("c1 presque_toujours_vrai") for s in taches[0].signaux)


def test_le_texte_de_l_agent_seul_ne_signale_pas_le_courriel_recu(tmp_path: Path) -> None:
    m = _module()
    _tache(tmp_path)
    chemin = tmp_path / "domivelle" / "zz01_essai.yaml"
    tache = yaml.safe_load(chemin.read_text(encoding="utf-8"))
    tache["controles"][0]["verification"][0]["texte_de_l_agent"] = True
    chemin.write_text(yaml.safe_dump(tache, allow_unicode=True), encoding="utf-8")
    taches, _ = m.inventorier(tmp_path, set(), [], 0.5)
    assert not any(s.startswith("c1 deja_ecrit") for s in taches[0].signaux)


def _signaux_au_commit(m: ModuleType, commit: str, taches: set[str], dossier: Path) -> dict[str, list[str]]:
    try:
        racine = m.extraire(commit, dossier)
    except SystemExit:
        pytest.skip(f"le commit {commit} n'est pas dans ce clone")
    lues, _ = m.inventorier(racine, taches, [], 0.5)
    return {t.identifiant[:4]: t.signaux for t in lues}


def test_la_porte_de_r2_les_defauts_connus_se_retrouvent(tmp_path: Path) -> None:
    """Recadrage, R2 : dv06 et dv32 avant leur correction (6c33c475), dv04 et ng08 au commit de R1."""
    m = _module()
    avant = _signaux_au_commit(m, "6c33c475", {"dv06", "dv32"}, tmp_path / "a")
    assert any(s.startswith("c5 sauf_incomplet") for s in avant["dv06"])
    assert any(s.startswith("c6 sauf_incomplet") for s in avant["dv32"])
    r1 = _signaux_au_commit(m, "255e5009", {"dv04", "ng08", "dv06", "dv32"}, tmp_path / "b")
    assert any(s.startswith("c2 deja_ecrit : un courriel reçu") for s in r1["dv04"])
    assert any(s.startswith("c2 deja_ecrit : un courriel reçu") for s in r1["ng08"])
    assert not any("sauf_incomplet" in s for s in r1["dv06"] + r1["dv32"])


def test_une_piece_rangee_renommee_est_couverte() -> None:
    m = _module()
    sauf = ["administration/factures/2026-10/thermopieces-loire_f-2026-1178.pdf", "artisans/x/devis"]
    assert m.couverte("Facture_F-2026-1178.pdf", sauf)
    assert m.couverte("devis_D-2026-188.pdf", ["artisans/x/devis/devis_D-2026-188.pdf"])
    assert not m.couverte("TS-08812_duplicata.pdf", sauf)
    assert not m.couverte("devis_D-2026-188.pdf", [])


def test_un_motif_invalide_se_signale(tmp_path: Path) -> None:
    m = _module()
    _tache(tmp_path)
    chemin = tmp_path / "domivelle" / "zz01_essai.yaml"
    tache = yaml.safe_load(chemin.read_text(encoding="utf-8"))
    tache["controles"][0]["verification"][0]["corps_contient"] = ["F99(001"]
    chemin.write_text(yaml.safe_dump(tache, allow_unicode=True), encoding="utf-8")
    taches, _ = m.inventorier(tmp_path, set(), [], 0.5)
    assert any(s.startswith("c1 motif_invalide") for s in taches[0].signaux)
