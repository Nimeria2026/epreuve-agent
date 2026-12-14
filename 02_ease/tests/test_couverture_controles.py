"""La couverture des contrôles (09_outillage/scripts/couverture_controles.py) refuse un jeu qu'elle ne
connaît pas."""

from __future__ import annotations

import importlib.util
import sys
from types import ModuleType

import pytest
from ease.chargement import racine_depot


def _module() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "couverture_controles", racine_depot() / "09_outillage" / "scripts" / "couverture_controles.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["couverture_controles"] = module
    spec.loader.exec_module(module)
    return module


def test_un_jeu_inconnu_est_refuse(capsys: pytest.CaptureFixture[str]) -> None:
    assert _module().main(["v2_inconnu"]) == 2
    assert "jeu inconnu : v2_inconnu" in capsys.readouterr().err
