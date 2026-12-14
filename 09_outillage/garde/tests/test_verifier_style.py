"""Tests de la garde du style. Lancer : make tests-garde"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

DOSSIER_GARDE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DOSSIER_GARDE))

import verifier_style as vs  # noqa: E402

N = " "


def _git(dossier: Path, *arguments: str) -> None:
    environnement = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    commande = ["git", "-c", "user.email=essai@exemple.fr", "-c", "user.name=Essai", *arguments]
    subprocess.run(commande, cwd=dossier, check=True, capture_output=True, env=environnement)


class TestLignes(unittest.TestCase):
    def test_chaque_regle(self) -> None:
        self.assertEqual(vs.ecarts_d_une_ligne("Le banc — vérifié"), ["tiret cadratin"])
        self.assertEqual(vs.ecarts_d_une_ligne("de 3 – 5"), ["tiret demi-cadratin"])
        self.assertEqual(vs.ecarts_d_une_ligne("C'est fait !"), ["point d'exclamation"])
        self.assertEqual(vs.ecarts_d_une_ligne("et ainsi de suite..."), ["points de suspension"])
        self.assertEqual(vs.ecarts_d_une_ligne("et ainsi de suite…"), ["points de suspension"])
        self.assertEqual(
            vs.ecarts_d_une_ligne("« mal »"), ["« sans espace insécable après", "» sans espace insécable avant"]
        )
        self.assertEqual(vs.ecarts_d_une_ligne(f"«{N}bien{N}»"), [])

    def test_une_citation_garde_les_mots_de_son_auteur(self) -> None:
        self.assertEqual(vs.ecarts_d_une_ligne(f"Alexandre : «{N}On y va !{N}»"), [])
        self.assertEqual(vs.ecarts_d_une_ligne(f"«{N}On y va{N}» ! dit-il"), ["point d'exclamation"])

    def test_le_code_les_commentaires_et_les_images_ne_comptent_pas(self) -> None:
        texte = "Avant.\n```\n#!/bin/sh\necho ...\n```\nUn `a != b` en ligne, <!-- note ! --> et ![une image](x.png).\n"
        self.assertEqual(vs.ecarts("note.md", texte), [])
        self.assertEqual(vs.ecarts("note.md", "Fin !\n"), ["note.md:1 : point d'exclamation (Fin !)"])
        yaml = "# un commentaire « libre »...\ntitre: 'Un titre !'\n"
        self.assertEqual(vs.ecarts("textes.yaml", yaml), ["textes.yaml:2 : point d'exclamation (titre: 'Un titre !')"])

    def test_le_perimetre(self) -> None:
        self.assertTrue(vs.dans_le_perimetre("JOURNAL.md"))
        self.assertTrue(vs.dans_le_perimetre("00_docs/sources/note.md"))
        self.assertTrue(vs.dans_le_perimetre("02_ease/src/ease/textes/constat.yaml"))
        self.assertFalse(vs.dans_le_perimetre("02_ease/src/ease/publier.py"))
        self.assertFalse(vs.dans_le_perimetre("07_societes/calorelle/taches_v1/socle/t01_essai.yaml"))
        self.assertFalse(
            vs.dans_le_perimetre("07_societes/calorelle/taches_v2/courtes/complements/ca2901_essai/README.md")
        )
        self.assertFalse(vs.dans_le_perimetre("05_pme/messagerie/notes.md"))

    def test_les_lignes_ajoutees_d_un_diff(self) -> None:
        diff = "@@ -3,0 +4,2 @@\n+a\n+b\n@@ -10 +12 @@\n-x\n+y\n@@ -20,2 +21,0 @@\n-z\n-w\n"
        self.assertEqual(vs.lignes_ajoutees(diff), {4, 5, 12})


class TestIndex(unittest.TestCase):
    def setUp(self) -> None:
        # Dans un crochet git (avant poussée), GIT_DIR vise le vrai dépôt : le dépôt temporaire du test s'isole.
        propre = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        patch = mock.patch.dict(os.environ, propre, clear=True)
        patch.start()
        self.addCleanup(patch.stop)

    def test_seules_comptent_les_lignes_ajoutees_des_textes(self) -> None:
        with tempfile.TemporaryDirectory() as temporaire:
            racine = Path(temporaire)
            _git(racine, "init", "-q", "-b", "main")
            (racine / "JOURNAL.md").write_text("Une ancienne entrée — tolérée.\n", encoding="utf-8")
            _git(racine, "add", "JOURNAL.md")
            _git(racine, "commit", "-q", "-m", "départ")
            (racine / "JOURNAL.md").write_text(
                "Une nouvelle entrée !\nUne ancienne entrée — tolérée.\n", encoding="utf-8"
            )
            (racine / "code.py").write_text("x = 1 if a != b else 2  # —\n", encoding="utf-8")
            (racine / "07_societes").mkdir()
            (racine / "07_societes" / "t01.md").write_text("Merci beaucoup !\n", encoding="utf-8")
            _git(racine, "add", "JOURNAL.md", "code.py", "07_societes/t01.md")
            self.assertEqual(vs.ecarts_indexes(racine), ["JOURNAL.md:1 : point d'exclamation (Une nouvelle entrée !)"])
            (racine / "JOURNAL.md").write_text(
                "Une nouvelle entrée.\nUne ancienne entrée — tolérée.\n", encoding="utf-8"
            )
            _git(racine, "add", "JOURNAL.md")
            self.assertEqual(vs.ecarts_indexes(racine), [])


if __name__ == "__main__":
    unittest.main()
