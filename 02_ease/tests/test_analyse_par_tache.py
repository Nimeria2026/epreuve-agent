"""L'analyse par tâche des runs d'un constat (09_outillage/scripts/analyse_par_tache.py ; cadrage de la
v2, §4.3) : le test exact, la classe d'une tâche, et une sortie qui ne nomme jamais une cachée."""

from __future__ import annotations

import importlib.util
import math
import sys
from types import ModuleType
from typing import Any

from ease.chargement import racine_depot


def _module() -> ModuleType:
    chemin = racine_depot() / "09_outillage" / "scripts" / "analyse_par_tache.py"
    spec = importlib.util.spec_from_file_location("analyse_par_tache", chemin)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["analyse_par_tache"] = module
    spec.loader.exec_module(module)
    return module


APT = _module()


def test_a_deux_modeles_le_test_exact_rend_le_p_bilateral_de_fisher() -> None:
    assert math.isclose(APT.p_exact([(5, 5), (0, 5)]), 2 / 252)
    assert math.isclose(APT.p_exact([(5, 5), (1, 5)]), 12 / 252)
    assert math.isclose(APT.p_exact([(4, 5), (0, 5)]), 12 / 252)
    assert math.isclose(APT.p_exact([(5, 5), (2, 5)]), 42 / 252)


def test_tout_reussi_ou_tout_rate_ne_se_teste_pas() -> None:
    assert APT.p_exact([(5, 5)] * 7) == 1.0
    assert APT.p_exact([(0, 5)] * 7) == 1.0


def test_les_echecs_les_plus_disperses_donnent_un_p_de_un() -> None:
    assert math.isclose(APT.p_exact([(4, 5), (4, 5), (5, 5), (5, 5)]), 1.0)


def test_les_quatre_classes() -> None:
    assert APT.classer([(5, 5)] * 7)[0] == "saturée"
    assert APT.classer([(0, 5)] * 7)[0] == "toute ratée"
    assert APT.classer([(5, 5)] * 6 + [(0, 5)])[0] == "qui départage"
    assert APT.classer([(5, 5)] * 6 + [(4, 5)])[0] == "instable"
    assert APT.classer([(4, 5)] * 7)[0] == "instable"


def test_un_ecart_qui_ne_tient_qu_au_plus_bas_se_signale() -> None:
    assert APT.par_un_seul([(5, 5)] * 6 + [(0, 5)])
    assert APT.par_un_seul([(5, 5)] * 4 + [(4, 5), (4, 5), (0, 5)])
    assert not APT.par_un_seul([(5, 5)] * 5 + [(0, 5), (1, 5)])


def test_un_modele_sans_essai_retenu_ne_compte_pas() -> None:
    assert APT.classer([(5, 5), (5, 5), (0, 0)])[0] == "saturée"


def test_la_sortie_compte_les_cachees_sans_les_nommer() -> None:
    case: dict[str, Any] = {
        "reussis": 5,
        "sur": 5,
        "erreurs_techniques": 0,
        "essais_a_faute_grave": 0,
        "a_refaire": False,
        "run": "2026-10-30_000000_agent_seul_a",
    }
    donnees: dict[str, Any] = {
        "calcule_le": "2026-10-30T00:00:00Z",
        "runs": "runs",
        "modeles": [["agent_seul_a", "A"]],
        "lots": [
            {
                "lot": "socle",
                "libelle": "le socle",
                "erreurs": {},
                "publiques": [
                    {
                        "tache": "t01_publique",
                        "famille": "comptabilite",
                        "classe": "saturée",
                        "p": 1.0,
                        "par_modele": {"agent_seul_a": case},
                    }
                ],
                "cachees": {
                    "nombre": 1,
                    "classes": {"saturée": 1},
                    "avec_un_modele_manquant": 0,
                    "par_modele": {
                        "agent_seul_a": {"reussis": 5, "sur": 5, "cinq_sur_cinq": 1, "graves": 0, "manquantes": 0}
                    },
                },
            }
        ],
    }
    texte = APT.markdown(donnees)
    assert "t01_publique" in texte and "Cachées, 1 : 1 saturée." in texte
    assert "c01" not in texte
