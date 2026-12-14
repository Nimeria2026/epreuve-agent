"""La fiche du moteur de Qwen4-35B-A3B sous llama.cpp (02_ease/src/ease/moteurs/) et sa vérification
par make qwen4 (09_outillage/scripts/verifier_qwen4.py)."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path
from types import ModuleType

from ease.chargement import racine_depot


def _module() -> ModuleType:
    chemin = racine_depot() / "09_outillage" / "scripts" / "verifier_qwen4.py"
    spec = importlib.util.spec_from_file_location("verifier_qwen4", chemin)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["verifier_qwen4"] = module
    spec.loader.exec_module(module)
    return module


VERIF = _module()
FICHE = racine_depot() / "02_ease" / "src" / "ease" / "moteurs" / "llamacpp_qwen4_35b.json"


def test_la_fiche_du_depot_nomme_le_modele_sans_chemin_personnel() -> None:
    texte = FICHE.read_text(encoding="utf-8")
    assert re.search(r"/(?:home|Users)/", texte) is None
    fiche = json.loads(texte)
    assert fiche["modele"]["depot"] == "unsloth/Qwen4-35B-A3B-GGUF"
    assert len(fiche["modele"]["revision"]) == len(fiche["moteur"]["commit"]) == 40
    assert len(fiche["modele"]["fichiers"]) == 2
    assert all(len(f["sha256"]) == 64 for f in fiche["modele"]["fichiers"].values())


def test_un_autre_commit_de_llama_cpp_est_refuse() -> None:
    attendu = "c3e91d61a262592ee475a3f8fd4c48253a0e4432"
    assert VERIF.ecarts_moteur(attendu, "c3e91d6") == []
    assert VERIF.ecarts_moteur(attendu, "d14ce3d") != []
    assert VERIF.ecarts_moteur(attendu, None) != []


def test_un_fichier_absent_raccourci_ou_modifie_est_refuse(tmp_path: Path) -> None:
    poids = tmp_path / "poids.gguf"
    poids.write_bytes(b"poids")
    attendu = {"fichiers": {"poids.gguf": {"octets": 5, "sha256": hashlib.sha256(b"poids").hexdigest()}}}
    assert VERIF.ecarts_modele(attendu, tmp_path, empreintes=True) == []
    poids.write_bytes(b"autre")
    assert VERIF.ecarts_modele(attendu, tmp_path) == []
    assert VERIF.ecarts_modele(attendu, tmp_path, empreintes=True) != []
    poids.write_bytes(b"trop long")
    assert VERIF.ecarts_modele(attendu, tmp_path) != []
    poids.unlink()
    assert VERIF.ecarts_modele(attendu, tmp_path) == ["poids.gguf absent"]
