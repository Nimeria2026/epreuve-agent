"""Le commit du dépôt public et ses étiquettes, prêts à pousser (chantier B du cadrage du 2026-10-28,
alléger les garde-fous, B2 ; JOURNAL, entrée 369).

    make preparer-public DATE=AAAA-MM-JJ

Après make sortie et le commit de ses publications. Exporte le commit de l'atelier (exporter_public.py,
ses refus compris) dans 99_local/export/epreuve-agent_<DATE>/, en fait le commit qui suit celui du dépôt
public (les fichiers qui n'y sont plus en sortent, rien n'est réécrit dans l'histoire), et y pose
l'étiquette publication-<DATE>, et celle du protocole si le dépôt public ne l'a pas encore. Ne pousse
rien : la commande de poussée s'affiche, Alexandre la tape après avoir relu l'export. Bibliothèque
standard seule.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from exporter_public import ExportImpossible, exporter

RACINE = Path(__file__).resolve().parents[2]
DEPOT_PUBLIC = "git@github.com:Nimeria2026/epreuve-agent.git"
SUJETS = ("constat", "premier_post")


class PreparationImpossible(Exception):
    """Le commit du dépôt public ne se prépare pas ; le message dit pourquoi."""


def _git(dossier: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    environnement = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")} | {"GIT_OPTIONAL_LOCKS": "0"}
    return subprocess.run(
        ["git", *arguments], cwd=dossier, capture_output=True, text=True, env=environnement, check=False
    )


def _ou_refuser(resultat: subprocess.CompletedProcess[str], quoi: str) -> str:
    if resultat.returncode != 0:
        raise PreparationImpossible(f"{quoi} : {resultat.stderr.strip() or resultat.stdout.strip()}")
    return resultat.stdout.strip()


def preparer(
    date: str,
    racine: Path = RACINE,
    sortie: Path | None = None,
    distant: str = DEPOT_PUBLIC,
    exporter_commit: Callable[[Path, Path], object] = lambda racine, sortie: exporter(racine, sortie, "HEAD"),
) -> dict[str, object]:
    """Exporte HEAD et prépare le commit public ; rend le dossier, les étiquettes posées et le bilan."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        raise PreparationImpossible(f"date illisible : {date} (AAAA-MM-JJ)")
    if _ou_refuser(_git(racine, "status", "--porcelain"), "git status"):
        raise PreparationImpossible("l'atelier a des modifications non commitées : commiter la sortie d'abord")
    for sujet in SUJETS:
        manifeste = f"08_publications/{date}_{sujet}/manifeste.json"
        if not _git(racine, "ls-tree", "--name-only", "HEAD", "--", manifeste).stdout.strip():
            raise PreparationImpossible(f"{manifeste} n'est pas dans le commit : make sortie, puis le commit")
    etiquette = _ou_refuser(
        _git(racine, "describe", "--tags", "--abbrev=0", "--match", "protocole-*", "HEAD"), "étiquette du protocole"
    )
    court = _ou_refuser(_git(racine, "rev-parse", "--short", "HEAD"), "git rev-parse")
    sortie = sortie or racine / "99_local" / "export" / f"epreuve-agent_{date}"
    if sortie.exists():
        raise PreparationImpossible(f"{sortie} existe déjà ; le mettre de côté avant de recommencer")
    try:
        exporter_commit(racine, sortie)
    except ExportImpossible as erreur:
        raise PreparationImpossible(f"export refusé : {erreur}") from erreur
    _ou_refuser(_git(sortie, "init", "-q", "-b", "main"), "git init")
    _ou_refuser(_git(sortie, "remote", "add", "origin", distant), "git remote")
    _ou_refuser(_git(sortie, "fetch", "-q", "--tags", "origin", "main"), f"git fetch {distant}")
    _ou_refuser(_git(sortie, "reset", "-q", "--soft", "origin/main"), "git reset")
    _ou_refuser(_git(sortie, "add", "-A"), "git add")
    if not _git(sortie, "diff", "--cached", "--quiet").returncode:
        raise PreparationImpossible("l'export est identique au dépôt public : rien à publier")
    message = f"Export de l'atelier, commit {court}, {etiquette.replace('-', ' ')} : publications du {date}"
    _ou_refuser(_git(sortie, "commit", "-q", "-m", message), "git commit")
    existantes = set(_ou_refuser(_git(sortie, "tag", "--list"), "git tag").split())
    publication = f"publication-{date}"
    if publication in existantes:
        raise PreparationImpossible(f"le dépôt public a déjà l'étiquette {publication}")
    posees = [publication] + ([etiquette] if etiquette not in existantes else [])
    for nom in posees:
        _ou_refuser(_git(sortie, "tag", nom), f"git tag {nom}")
    bilan = _ou_refuser(_git(sortie, "diff", "--shortstat", "origin/main", "HEAD"), "git diff")
    return {"sortie": sortie, "message": message, "etiquettes": posees, "bilan": bilan}


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(
        prog="preparer_public.py", description="Le commit du dépôt public, prêt à pousser."
    )
    analyse.add_argument("--date", required=True, help="AAAA-MM-JJ, le jour de la sortie")
    options = analyse.parse_args(arguments)
    try:
        r = preparer(options.date)
    except PreparationImpossible as erreur:
        print(f"Préparation refusée : {erreur}", file=sys.stderr)
        return 1
    sortie = r["sortie"]
    etiquettes = " ".join(str(e) for e in r["etiquettes"])  # type: ignore[union-attr]
    print(f"Prêt à pousser : {sortie}")
    print(f"  {r['message']}")
    print(f"  {r['bilan']} ; étiquettes : {etiquettes}")
    print("À relire avant la poussée : README.md, JOURNAL.md et 08_publications/ de l'export. Puis :")
    print(f"  cd {sortie} && git push origin main {etiquettes}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
