#!/usr/bin/env python3
"""Garde du style des textes de l'atelier (ATELIER.md, « Méthode et style d'Alexandre » ; PLAN, la v2,
« L'atelier et ses outils » ; JOURNAL, entrée 370).

Refuse, dans les textes que le commit touche : le tiret cadratin et le demi-cadratin, le point
d'exclamation, les points de suspension, et les guillemets « » sans espace insécable. Jusqu'au
2026-10-29, seule la séance de Claude les vérifiait, avec un outil hors du dépôt.

Les textes : les fichiers Markdown, hors de la PME fictive et de ses sociétés (05_pme/, 07_societes/), dont
les courriels imitent de vraies personnes, et les textes publiés d'EASE (02_ease/src/ease/textes/).
Ne compte pas : le code (blocs délimités, `code` en ligne), les commentaires HTML et ceux d'un YAML,
les images Markdown (« ![ »), et ce qui est cité entre « », qui garde les mots de son auteur.

Modes :
  --indexe       les lignes ajoutées des fichiers ajoutés ou modifiés dans l'index git (crochet
                 pre-commit) ;
  FICHIER [...]  ces fichiers en entier.

Codes de sortie : 0 conforme ; 1 écarts trouvés. Bibliothèque standard seule.
"""

from __future__ import annotations

import re
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path, PurePosixPath

RACINE = Path(__file__).resolve().parents[2]
HORS = ("05_pme/", "07_societes/", "99_local/")
TEXTES_EASE = "02_ease/src/ease/textes/"
INSECABLES = "  "

REGLES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile("—"), "tiret cadratin"),
    (re.compile("–"), "tiret demi-cadratin"),
    (re.compile(r"!"), "point d'exclamation"),
    (re.compile(r"…|\.\.\."), "points de suspension"),
)
GUILLEMETS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(f"«(?![{INSECABLES}])"), "« sans espace insécable après"),
    (re.compile(f"(?<![{INSECABLES}])»"), "» sans espace insécable avant"),
)
FENCE = re.compile(r"^\s*(```|~~~)")
CODE_EN_LIGNE = re.compile(r"`[^`]*`")
COMMENTAIRE = re.compile(r"<!--.*?-->")
IMAGE = re.compile(r"!\[")
CITATION = re.compile(r"«[^«»]*»")


def dans_le_perimetre(chemin: str) -> bool:
    """Les textes dont le style se vérifie."""
    if chemin.startswith(HORS):
        return False
    if chemin.startswith(TEXTES_EASE):
        return chemin.endswith((".yaml", ".yml"))
    return chemin.endswith(".md")


def lignes_de_prose(texte: str, markdown: bool) -> dict[int, str]:
    """Chaque ligne, numérotée depuis 1, sans ce qui ne compte pas ; les lignes de code, et les
    commentaires d'un YAML, en sont absentes."""
    prose: dict[int, str] = {}
    dans_le_code = False
    for numero, ligne in enumerate(texte.splitlines(), start=1):
        if not markdown and ligne.lstrip().startswith("#"):
            continue
        if markdown and FENCE.match(ligne):
            dans_le_code = not dans_le_code
            continue
        if dans_le_code:
            continue
        prose[numero] = IMAGE.sub("[", COMMENTAIRE.sub("", CODE_EN_LIGNE.sub("``", ligne)))
    return prose


def ecarts_d_une_ligne(ligne: str) -> list[str]:
    trouves = [nom for motif, nom in GUILLEMETS if motif.search(ligne)]
    hors_citations = CITATION.sub("«»", ligne)
    trouves += [nom for motif, nom in REGLES if motif.search(hors_citations)]
    return trouves


def ecarts(chemin: str, texte: str, lignes: Iterable[int] | None = None) -> list[str]:
    """Les écarts d'un texte, sur les lignes données ou sur toutes."""
    prose = lignes_de_prose(texte, chemin.endswith(".md"))
    numeros = sorted(prose) if lignes is None else sorted(n for n in set(lignes) if n in prose)
    trouves: list[str] = []
    for numero in numeros:
        for nom in ecarts_d_une_ligne(prose[numero]):
            extrait = prose[numero].strip()
            suite = "" if len(extrait) <= 70 else " [suite]"
            trouves.append(f"{chemin}:{numero} : {nom} ({extrait[:70]}{suite})")
    return trouves


def _git(racine: Path, *arguments: str) -> str:
    resultat = subprocess.run(["git", *arguments], cwd=racine, capture_output=True, text=True, check=False)
    if resultat.returncode != 0:
        raise RuntimeError(f"git {' '.join(arguments)} : {resultat.stderr.strip()}")
    return resultat.stdout


def lignes_ajoutees(diff: str) -> set[int]:
    """Les numéros, dans la version de l'index, des lignes qu'un diff sans contexte ajoute."""
    ajoutees: set[int] = set()
    for debut, nombre in re.findall(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", diff, re.MULTILINE):
        n = 1 if nombre == "" else int(nombre)
        ajoutees.update(range(int(debut), int(debut) + n))
    return ajoutees


def ecarts_indexes(racine: Path = RACINE) -> list[str]:
    """Les écarts dans les lignes ajoutées des textes de l'index."""
    chemins = [c for c in _git(racine, "diff", "--cached", "--name-only", "--diff-filter=AM", "-z").split("\0") if c]
    trouves: list[str] = []
    for chemin in chemins:
        if not dans_le_perimetre(PurePosixPath(chemin).as_posix()):
            continue
        texte = _git(racine, "show", f":{chemin}")
        ajoutees = lignes_ajoutees(_git(racine, "diff", "--cached", "-U0", "--", chemin))
        trouves += ecarts(chemin, texte, ajoutees)
    return trouves


def main(arguments: list[str] | None = None) -> int:
    args = sys.argv[1:] if arguments is None else arguments
    if args == ["--indexe"]:
        trouves = ecarts_indexes()
    elif args and not any(a.startswith("-") for a in args):
        trouves = [e for a in args for e in ecarts(Path(a).as_posix(), Path(a).read_text(encoding="utf-8"))]
    else:
        print("usage : verifier_style.py --indexe | FICHIER [...]", file=sys.stderr)
        return 2
    if not trouves:
        return 0
    print(f"Style : {len(trouves)} écart(s) (ATELIER.md, « Méthode et style d'Alexandre ») :")
    for ecart in trouves:
        print(f"  - {ecart}")
    print(
        "Réécrire la phrase ; une citation garde ses mots entre « ». "
        "Contournement délibéré : git commit --no-verify, noté au JOURNAL."
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
