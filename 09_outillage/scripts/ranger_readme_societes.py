"""Range les README des sociétés et des tâches dans 07_societes/ (ADR 0019, point 4, commit 11).

Les derniers fichiers suivis des anciens dossiers, et eux seuls :

- 05_pme/societes/<société>/README.md  ->  07_societes/<société>/README.md   (calorelle, domivelle,
                                                                             negovelle, gabarit)
- 07_taches/README.md                  ->  07_societes/README.md
- 05_pme/societes/README.md            ->  ajouté à la fin de 07_societes/README.md, sous
                                           « ## Les sociétés », puis retiré

Les cinq premiers par `git mv`, sans changer un contenu ; le dernier est fondu tel quel, la mise en
forme du texte fondu se faisant à la main dans le même commit. Les dossiers devenus vides sont
retirés. Le script ne touche ni 07_taches/prive/, hors git, ni aucun autre fichier. Il dit ce qu'il
ferait et n'écrit qu'avec --ecrire ; un écart l'arrête avant toute écriture, dont un fichier suivi
des anciens dossiers qu'il ne prend pas. Une fois passé, il ne trouve plus rien à ranger.

    python3 09_outillage/scripts/ranger_readme_societes.py [--ecrire]
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
ANCIENNES_SOCIETES = Path("05_pme") / "societes"
ANCIENNES_TACHES = Path("07_taches")
NOUVEAU = Path("07_societes")
SOCIETES = ("calorelle", "domivelle", "negovelle", "gabarit")
DEPLACEMENTS = (
    *((ANCIENNES_SOCIETES / s / "README.md", NOUVEAU / s / "README.md") for s in SOCIETES),
    (ANCIENNES_TACHES / "README.md", NOUVEAU / "README.md"),
)
"""Les README qui changent de place, d'où ils partent et où ils arrivent."""
FONDU = ANCIENNES_SOCIETES / "README.md"
"""Le README des sociétés, ajouté à la fin de celui des tâches."""
TITRE_FONDU = "## Les sociétés"


def _git(*arguments: str) -> list[str]:
    r = subprocess.run(
        ["git", *arguments],
        cwd=RACINE,
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"},
    )
    return [c for c in r.stdout.split("\0") if c]


def suivis(chemin: Path) -> list[str]:
    """Les fichiers suivis par git sous un chemin."""
    return _git("ls-files", "-z", "--", str(chemin))


def ecarts() -> list[str]:
    """Ce qui empêche le rangement : une source absente ou modifiée, une destination prise, un autre
    fichier suivi dans les anciens dossiers."""
    liste: list[str] = []
    pris = {source for source, _ in DEPLACEMENTS} | {FONDU}
    for source in sorted(pris):
        if not (RACINE / source).is_file() or not suivis(source):
            liste.append(f"{source} : absent ou non suivi")
        elif _git("diff", "--name-only", "-z", "--", str(source)) or _git(
            "diff", "--cached", "--name-only", "-z", "--", str(source)
        ):
            liste.append(f"{source} : modifié ou indexé")
    for _, destination in DEPLACEMENTS:
        if (RACINE / destination).exists():
            liste.append(f"{destination} : existe déjà")
    autres = sorted(c for c in [*suivis(ANCIENNES_SOCIETES), *suivis(ANCIENNES_TACHES)] if Path(c) not in pris)
    liste += [f"{c} : suivi dans un ancien dossier, aucun rangement ne le prend" for c in autres]
    return liste


def deja_fait() -> bool:
    """Vrai si plus rien n'est suivi dans les anciens dossiers et que les README sont arrivés."""
    return (
        not suivis(ANCIENNES_SOCIETES)
        and not suivis(ANCIENNES_TACHES)
        and all((RACINE / d).is_file() for _, d in DEPLACEMENTS)
    )


def retirer_vides(dossier: Path) -> None:
    """Retire un dossier et ses sous-dossiers s'ils sont vides ; laisse tout dossier qui garde un
    fichier, suivi ou non (07_taches/prive/ dans l'atelier)."""
    racine = RACINE / dossier
    if not racine.is_dir():
        return
    sous_dossiers = (p for p in racine.rglob("*") if p.is_dir() and "prive" not in p.relative_to(RACINE).parts)
    for d in sorted(sous_dossiers, key=lambda p: len(p.parts), reverse=True):
        if not any(d.iterdir()):
            d.rmdir()
    if not any(racine.iterdir()):
        racine.rmdir()
        print(f"retiré, vide : {dossier}/")


def ecrire() -> None:
    """Déplace les cinq README, fond le sixième, retire les dossiers vides."""
    for source, destination in DEPLACEMENTS:
        (RACINE / destination.parent).mkdir(parents=True, exist_ok=True)
        _git("mv", str(source), str(destination))
        print(f"déplacé : {source} -> {destination}")
    lignes = (RACINE / FONDU).read_text(encoding="utf-8").splitlines()
    corps = lignes[1:] if lignes and lignes[0].startswith("# ") else lignes
    cible = RACINE / NOUVEAU / "README.md"
    texte = cible.read_text(encoding="utf-8").rstrip("\n")
    cible.write_text(f"{texte}\n\n{TITRE_FONDU}\n" + "\n".join(corps).rstrip("\n") + "\n", encoding="utf-8")
    _git("rm", "-q", str(FONDU))
    _git("add", str(NOUVEAU / "README.md"))
    print(f"fondu : {FONDU} -> {NOUVEAU / 'README.md'}, sous « {TITRE_FONDU} »")
    retirer_vides(ANCIENNES_SOCIETES)
    retirer_vides(ANCIENNES_TACHES)
    if suivis(ANCIENNES_SOCIETES) or suivis(ANCIENNES_TACHES):
        raise ValueError("un fichier reste suivi dans un ancien dossier")


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    analyse.add_argument("--ecrire", action="store_true", help="ranger ; sans elle, rien n'est écrit")
    options = analyse.parse_args(arguments)
    if deja_fait():
        print("Rien à ranger : les anciens dossiers ne suivent plus aucun fichier.")
        return 0
    trouves = ecarts()
    for source, destination in DEPLACEMENTS:
        print(f"{source} -> {destination}")
    print(f"{FONDU} -> fin de {NOUVEAU / 'README.md'}, sous « {TITRE_FONDU} »")
    if trouves:
        for ecart in trouves:
            print(f"écart : {ecart}", file=sys.stderr)
        print("Rien n'est écrit.", file=sys.stderr)
        return 1
    if not options.ecrire:
        print("Rien n'est écrit (--ecrire pour écrire).")
        return 0
    ecrire()
    return 0


if __name__ == "__main__":
    sys.exit(main())
