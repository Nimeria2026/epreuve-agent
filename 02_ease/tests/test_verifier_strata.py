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


PRESET_DEEPSEEK = racine_depot() / "02_ease" / "src" / "ease" / "moteurs" / "strata_deepseek41.json"


def _reference_deepseek() -> dict[str, Any]:
    return json.loads(PRESET_DEEPSEEK.read_text(encoding="utf-8"))


def test_le_preregle_de_deepseek_n_a_ni_chemin_personnel_ni_cle() -> None:
    texte = PRESET_DEEPSEEK.read_text(encoding="utf-8")
    assert re.search(r"/(?:home|Users)/", texte) is None and "key" not in texte.lower()
    reference = _reference_deepseek()
    assert (reference["family"], reference["model"], reference["context"], reference["port"]) == (
        "deepseek41",
        "IST-DAS-2.25bpw",
        131072,
        30002,
    )
    assert VERIF.MOTEURS["deepseek41"]["version"] == "0.2.8"


def test_le_preregle_de_lancement_de_deepseek_se_compare_sans_sa_cle_ni_ses_dates() -> None:
    vivant = copy.deepcopy(_reference_deepseek())
    vivant["api_key"] = "sk-essai"
    vivant["last_used"] = "2026-11-02 08:00:00"
    assert VERIF.ecarts(_reference_deepseek(), vivant, MAISON, VERIF.CHAMPS_LANCEMENT) == []
    vivant["context"] = 65536
    vivant["port"] = 30001
    vivant["speed"] = "faster"
    assert VERIF.ecarts(_reference_deepseek(), vivant, MAISON, VERIF.CHAMPS_LANCEMENT) == ["context", "speed", "port"]


def test_le_preregle_de_deepseek_compte_dans_l_empreinte_de_sa_declaration() -> None:
    lue: dict[str, Any] = yaml.safe_load(
        (DOSSIER_CANDIDATS / "agent_seul_deepseek_flash_strata.yaml").read_text(encoding="utf-8")
    )
    assert "02_ease/src/ease/moteurs/strata_deepseek41.json" in lue["lancement"]["empreinte_de"]
    assert lue["configuration"]["modeles"][0]["parametres"] == {"reasoning_effort": "high"}


def _strata_en_version(version: str) -> Callable[..., subprocess.CompletedProcess[str]]:
    def faux(commande: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(commande, 0, stdout=f"strata {version}\n", stderr="")

    return faux


def test_flash_next_est_refuse_sous_strata_0_2_8_et_deepseek_passe(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Le refus de make strata depuis le passage de Strata en 0.2.8 est voulu (strata_flash_next.md) ;
    DeepSeek est conforme tant que son préréglage de lancement est celui de sa fiche."""
    monkeypatch.setattr(VERIF, "subprocess", SimpleNamespace(run=_strata_en_version("0.2.8")))
    with pytest.raises(VERIF.StrataNonConforme, match="la fiche dit 0.2.4.2"):
        VERIF.verifier(preset="flash-next")
    assert VERIF.main(["flash-next"]) == 6
    monkeypatch.setenv("HOME", str(tmp_path))
    lancement = tmp_path / ".config" / "strata" / "launch-presets" / "deepseek41.json"
    lancement.parent.mkdir(parents=True)
    lancement.write_text(json.dumps(_reference_deepseek()), encoding="utf-8")
    VERIF.verifier(preset="deepseek41")
    assert VERIF.main(["deepseek41"]) == 0
    vivant = _reference_deepseek()
    vivant["context"] = 65536
    lancement.write_text(json.dumps(vivant), encoding="utf-8")
    with pytest.raises(VERIF.StrataNonConforme, match="diffère de sa fiche : context"):
        VERIF.verifier(preset="deepseek41")


def test_un_moteur_inconnu_est_refuse_avec_le_code_6(capsys: pytest.CaptureFixture[str]) -> None:
    assert VERIF.main(["strata-x"]) == 6
    assert "moteur inconnu strata-x" in capsys.readouterr().err
