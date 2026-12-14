"""La fiche du moteur de Flash-Next (02_ease/src/ease/moteurs/) et sa vérification par make strata
(09_outillage/scripts/verifier_strata.py ; JOURNAL, entrée 296)."""

from __future__ import annotations

import copy
import importlib.util
import json
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest
import yaml
from ease.candidats import DOSSIER as DOSSIER_CANDIDATS
from ease.chargement import racine_depot
from ease.donnees_publication import DOSSIER_TAU2


def _module() -> ModuleType:
    chemin = racine_depot() / "09_outillage" / "scripts" / "verifier_strata.py"
    spec = importlib.util.spec_from_file_location("verifier_strata", chemin)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["verifier_strata"] = module
    spec.loader.exec_module(module)
    return module


VERIF = _module()
PRESET = racine_depot() / "02_ease" / "src" / "ease" / "moteurs" / "strata_flash_next.json"
MAISON = "/maison/essai"


def _reference() -> dict[str, Any]:
    return json.loads(PRESET.read_text(encoding="utf-8"))


def test_le_preregle_du_depot_n_a_ni_chemin_personnel_ni_cle() -> None:
    texte = PRESET.read_text(encoding="utf-8")
    assert re.search(r"/(?:home|Users)/", texte) is None and "api_key" not in texte.lower()
    assert _reference()["choices"]["context"] == 131072


def test_le_preregle_identique_au_chemin_personnel_pres_est_conforme() -> None:
    vivant = copy.deepcopy(_reference())
    vivant["choices"]["model_file"] = vivant["choices"]["model_file"].replace("~", MAISON, 1)
    vivant["recheck"]["last_ok"] = "2026-11-02"
    vivant["measured"]["decode_tok_s"] = 110.0
    assert VERIF.ecarts(_reference(), vivant, MAISON) == []
    assert VERIF.deballer({"preset": vivant}) == vivant


def test_un_reglage_un_moteur_ou_un_contexte_changes_sont_refuses() -> None:
    vivant = copy.deepcopy(_reference())
    vivant["settings"]["args"] = {"--prefill": "auto:32768"}
    vivant["identity"]["engine"]["sha256"] = "0" * 64
    vivant["choices"]["context"] = 65536
    assert VERIF.ecarts(_reference(), vivant, MAISON) == ["choices", "settings", "identity.engine.sha256"]


def test_le_preregle_compte_dans_l_empreinte_des_deux_declarations() -> None:
    chemin = "02_ease/src/ease/moteurs/strata_flash_next.json"
    declarations = (
        DOSSIER_CANDIDATS / "agent_seul_qwen_flash_next_strata.yaml",
        DOSSIER_TAU2 / "reproduction_tau2_qwen_flash_next_strata.yaml",
    )
    for declaration in declarations:
        lue: dict[str, Any] = yaml.safe_load(declaration.read_text(encoding="utf-8"))
        assert chemin in lue["lancement"]["empreinte_de"]


PRESET_INKLING = racine_depot() / "02_ease" / "src" / "ease" / "moteurs" / "strata_inkling_2_mini_sq20_0224.json"


def _reference_inkling() -> dict[str, Any]:
    return json.loads(PRESET_INKLING.read_text(encoding="utf-8"))


def test_le_preregle_d_inkling_n_a_ni_chemin_personnel_ni_cle() -> None:
    texte = PRESET_INKLING.read_text(encoding="utf-8")
    assert re.search(r"/(?:home|Users)/", texte) is None and "key" not in texte.lower()
    reference = _reference_inkling()
    assert (reference["name"], reference["context"], reference["port"], reference["kv"]) == (
        "inkling-0224",
        131072,
        30003,
        "fp8",
    )
    assert (reference["vision"], reference["parallel"], reference["tune"]) == ("off", 1, "skip")


def test_le_preregle_d_inkling_compte_dans_l_empreinte_de_sa_declaration() -> None:
    lue: dict[str, Any] = yaml.safe_load(
        (DOSSIER_CANDIDATS / "agent_seul_inkling_2_mini_strata_0224.yaml").read_text(encoding="utf-8")
    )
    assert "02_ease/src/ease/moteurs/strata_inkling_2_mini_sq20_0224.json" in lue["lancement"]["empreinte_de"]
    assert lue["machine"]["service_modele"].startswith("Strata 0.2.24 (moteur inkling2 0.1.72), cache FP8")


def test_inkling_0224_se_verifie_sur_son_preregle_de_lancement(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(VERIF, "subprocess", SimpleNamespace(run=_strata_en_version("0.2.24")))
    monkeypatch.setenv("HOME", str(tmp_path))
    lancement = tmp_path / ".config" / "strata" / "launch-presets" / "inkling-0224.json"
    lancement.parent.mkdir(parents=True)
    vivant = _reference_inkling() | {"api_key": "sk-essai", "last_used": "2026-12-03 08:00:00"}
    lancement.write_text(json.dumps(vivant), encoding="utf-8")
    assert VERIF.main(["inkling-0224"]) == 0
    lancement.write_text(json.dumps(vivant | {"kv": "fp16"}), encoding="utf-8")
    with pytest.raises(VERIF.StrataNonConforme, match="diffère de sa fiche : kv"):
        VERIF.verifier(preset="inkling-0224")
    lancement.write_text(json.dumps(vivant), encoding="utf-8")
    monkeypatch.setattr(VERIF, "subprocess", SimpleNamespace(run=_strata_en_version("0.2.24", "0.1.73")))
    with pytest.raises(VERIF.StrataNonConforme, match=r"moteur 0\.1\.73, la fiche dit 0\.1\.72"):
        VERIF.verifier(preset="inkling-0224")
    monkeypatch.setattr(VERIF, "subprocess", SimpleNamespace(run=_strata_en_version("0.2.25")))
    with pytest.raises(VERIF.StrataNonConforme, match=r"la fiche dit 0\.2\.24"):
        VERIF.verifier(preset="inkling-0224")


def test_flash_next_0224_garde_les_reglages_de_novembre_et_compte_son_preregle() -> None:
    texte = (PRESET_INKLING.parent / "strata_flash_next_0224.json").read_text(encoding="utf-8")
    assert re.search(r"/(?:home|Users)/", texte) is None and "key" not in texte.lower()
    reference = json.loads(texte)
    assert (reference["name"], reference["context"], reference["port"]) == ("flash-next-0224", 131072, 30001)
    assert (reference["kv"], reference["drafting"], reference["parallel"], reference["vision"]) == (
        "int8",
        "mtp",
        3,
        "off",
    )
    lue: dict[str, Any] = yaml.safe_load(
        (DOSSIER_CANDIDATS / "agent_seul_qwen_flash_next_strata_0224.yaml").read_text(encoding="utf-8")
    )
    assert "02_ease/src/ease/moteurs/strata_flash_next_0224.json" in lue["lancement"]["empreinte_de"]
    assert lue["machine"]["service_modele"].startswith("Strata 0.2.24 (moteur 0.1.72)")


def test_qwen4_0227_se_verifie_sur_son_preregle_et_son_moteur(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    texte = (PRESET_INKLING.parent / "strata_qwen4_35b_0227.json").read_text(encoding="utf-8")
    assert re.search(r"/(?:home|Users)/", texte) is None and "api_key" not in texte
    reference = json.loads(texte)
    assert (reference["context"], reference["port"], reference["kv"], reference["mtp"], reference["loop"]) == (
        131072,
        30004,
        "int8",
        "on",
        "off",
    )
    lue: dict[str, Any] = yaml.safe_load(
        (DOSSIER_CANDIDATS / "agent_seul_qwen4_35b_strata_0227.yaml").read_text(encoding="utf-8")
    )
    assert "02_ease/src/ease/moteurs/strata_qwen4_35b_0227.json" in lue["lancement"]["empreinte_de"]
    monkeypatch.setattr(VERIF, "subprocess", SimpleNamespace(run=_strata_en_version("0.2.27", "0.1.74")))
    monkeypatch.setenv("HOME", str(tmp_path))
    lancement = tmp_path / ".config" / "strata" / "launch-presets" / "qwen4-iq4xs.json"
    lancement.parent.mkdir(parents=True)
    # Le dossier personnel que la garde écrit « ~ » est celui du chargement du module.
    vivant = reference | {"model_path": VERIF.normaliser.__defaults__[0] + reference["model_path"][1:]}
    lancement.write_text(json.dumps(vivant), encoding="utf-8")
    VERIF.verifier(preset="qwen4-0227")
    lancement.write_text(json.dumps(vivant | {"loop": "on"}), encoding="utf-8")
    with pytest.raises(VERIF.StrataNonConforme, match="diffère de sa fiche : loop"):
        VERIF.verifier(preset="qwen4-0227")


def test_qwen4_avec_loop_ne_differe_que_par_la_boucle_le_mtp_et_le_port() -> None:
    dossier = PRESET_INKLING.parent
    sans, avec = (
        json.loads((dossier / f"strata_qwen4_35b_0227{suite}.json").read_text(encoding="utf-8"))
        for suite in ("", "_boucle")
    )
    ecarts = {c for c in sans.keys() | avec.keys() if sans.get(c) != avec.get(c)}
    assert ecarts - {"created", "last_used"} == {"name", "loop", "mtp", "port"}
    assert (avec["loop"], avec["mtp"], avec["port"]) == ("on", "off", 30005)
    assert VERIF.MOTEURS["qwen4-boucle-0227"]["moteur"] == VERIF.MOTEURS["qwen4-0227"]["moteur"]


def _strata_en_version(version: str, moteur: str = "0.1.72") -> Callable[..., subprocess.CompletedProcess[str]]:
    def faux(commande: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        sortie = f"strata {version}\n"
        if "engines" in commande:
            actif = [{"version": moteur, "active": True}]
            sortie = json.dumps(
                {"families": [{"family": f, "engines": actif} for f in ("qwen", "shape:inkling2", "shape:q4_lite")]}
            )
        return subprocess.CompletedProcess(commande, 0, stdout=sortie, stderr="")

    return faux


def test_flash_next_est_refuse_sous_strata_0_2_8(monkeypatch: pytest.MonkeyPatch) -> None:
    """Le refus de make strata depuis le passage de Strata en 0.2.8 est voulu (strata_flash_next.md)."""
    monkeypatch.setattr(VERIF, "subprocess", SimpleNamespace(run=_strata_en_version("0.2.8")))
    with pytest.raises(VERIF.StrataNonConforme, match=r"la fiche dit 0\.2\.4\.2"):
        VERIF.verifier(preset="flash-next")
    assert VERIF.main(["flash-next"]) == 6


def test_un_moteur_inconnu_est_refuse_avec_le_code_6(capsys: pytest.CaptureFixture[str]) -> None:
    assert VERIF.main(["strata-x"]) == 6
    assert "moteur inconnu strata-x" in capsys.readouterr().err
