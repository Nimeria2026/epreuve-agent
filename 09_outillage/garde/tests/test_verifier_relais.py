"""Tests de la garde du relais de session. Lancer : make tests-garde"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

DOSSIER_GARDE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DOSSIER_GARDE))

import verifier_relais as vr  # noqa: E402

BON = "\n".join(
    [
        "# Relais",
        "## État",
        "R6 ouverte.",
        "## À faire en premier",
        "1. Une.",
        "2. Deux.",
        "## À trancher par Alexandre",
        "- Une question.",
        "## Pièges",
        "- Un piège.",
        "## Fichiers à lire",
        "- a.md",
        "## Prompt de reprise",
        "Tu reprends.",
    ]
)


class TestRelais(unittest.TestCase):
    def test_un_relais_conforme_passe(self) -> None:
        self.assertEqual(vr.verifier(BON), [])

    def test_une_section_manquante_est_refusee(self) -> None:
        self.assertTrue(vr.verifier(BON.replace("## Pièges\n- Un piège.\n", "")))

    def test_un_ordre_change_est_refuse(self) -> None:
        mauvais = BON.replace("## Pièges", "## Tmp")
        mauvais = mauvais.replace("## Fichiers à lire", "## Pièges")
        mauvais = mauvais.replace("## Tmp", "## Fichiers à lire")
        self.assertTrue(vr.verifier(mauvais))

    def test_plus_de_trente_lignes_non_vides_est_refuse(self) -> None:
        self.assertTrue(vr.verifier(BON + "\n" + "\n".join(["x"] * 20)))

    def test_trop_d_actions_est_refuse(self) -> None:
        actions = "\n".join(f"{i}. Action." for i in range(1, 7))
        self.assertTrue(vr.verifier(BON.replace("1. Une.\n2. Deux.", actions)))

    def test_la_borne_de_trente_lignes_non_vides(self) -> None:
        base = len([ligne for ligne in BON.split("\n") if ligne.strip()])
        sur_la_borne = BON.replace("Tu reprends.", "Tu reprends.\n" + "\n".join(["x"] * (30 - base)))
        self.assertEqual(len([ligne for ligne in sur_la_borne.split("\n") if ligne.strip()]), 30)
        self.assertFalse([e for e in vr.verifier(sur_la_borne) if "non vides" in e])
        self.assertTrue([e for e in vr.verifier(sur_la_borne + "\ny") if "non vides" in e])

    def test_trop_de_pieges_est_refuse(self) -> None:
        pieges = "\n".join(f"- Piège {i}." for i in range(4))
        self.assertTrue(vr.verifier(BON.replace("- Un piège.", pieges)))

    def test_trop_de_chemins_est_refuse(self) -> None:
        chemins = ", ".join(f"`f{i}.md`" for i in range(6))
        self.assertTrue(vr.verifier(BON.replace("- a.md", f"- {chemins}")))

    def test_un_prompt_sur_plusieurs_lignes_est_refuse(self) -> None:
        self.assertTrue(vr.verifier(BON + "\nSuite."))

    def test_deux_titres_de_niveau_1_sont_refuses(self) -> None:
        self.assertTrue(vr.verifier("# Autre\n" + BON))

    def test_une_section_en_double_est_refusee(self) -> None:
        self.assertTrue(vr.verifier(BON + "\n## Pièges\n- Encore."))

    def test_main_rend_1_sur_un_fichier_refuse_et_0_sur_un_conforme(self) -> None:
        with tempfile.TemporaryDirectory() as dossier:
            bon = Path(dossier) / "bon.md"
            mauvais = Path(dossier) / "mauvais.md"
            bon.write_text(BON, encoding="utf-8")
            mauvais.write_text("# Vide\n", encoding="utf-8")
            self.assertEqual(vr.main(["x", str(bon)]), 0)
            self.assertEqual(vr.main(["x", str(mauvais)]), 1)

    def test_le_relais_du_depot_est_conforme(self) -> None:
        self.assertEqual(vr.verifier(vr.RELAIS.read_text(encoding="utf-8")), [])


if __name__ == "__main__":
    unittest.main()
