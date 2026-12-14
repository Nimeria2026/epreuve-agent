"""Déplace les états et les compléments des sociétés dans 07_societes/ (ADR 0019, point 4, commit 9).

Chaque dossier quitte 05_pme/societes/<société>/ pour le dossier de sa société :

- <société>/v<n>/          ->  <société>/etats/v<n>/      (Calorelle v1 à v4, Domivelle et Négovelle
                                                          v1 et v2, gabarit v1)
- <société>/complements/   ->  <société>/complements/
- gabarit/variables.yaml   ->  gabarit/variables.yaml

Les états gardent leurs noms de version, les compléments leurs noms. Aucun contenu ne change.

Rien d'autre ne se déplace : les cinq README (05_pme/societes/README.md et celui de chaque société)
restent en place jusqu'au commit 11, qui les range et fond le premier avec 07_taches/README.md. Le
script ne lit pas ease : les chemins que rend ease.chargement changent dans le même commit, à la
main. Il dit ce qu'il ferait et n'écrit qu'avec --ecrire, par `git mv` ; un écart l'arrête avant
toute écriture, dont un fichier de 05_pme/societes qu'aucun déplacement ne prend. Une fois passé, il
ne trouve plus rien à déplacer.

    python3 09_outillage/scripts/deplacer_etats.py [--ecrire]
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
ANCIEN = Path("05_pme") / "societes"
NOUVEAU = Path("07_societes")
ETATS = {
    "calorelle": ("v1", "v2", "v3", "v4"),
    "domivelle": ("v1", "v2"),
    "negovelle": ("v1", "v2"),
    "gabarit": ("v1",),
}
"""Les états de chaque société, par leur version."""
RESTENT = frozenset(
    {ANCIEN / "README.md", *(ANCIEN / societe / "README.md" for societe in ETATS)},
)
"""Les cinq README, qui restent dans 05_pme/societes jusqu'au commit 11."""


@dataclass(frozen=True)
class Deplacement:
    """Un dossier ou un fichier, d'où il part et où il arrive, en chemins relatifs à la racine du dépôt."""

    nom: str
    source: Path
    destination: Path
    fichier: bool = False
    """Vrai pour un fichier seul ; faux pour un dossier, qui part en entier."""


def deplacements() -> list[Deplacement]:
    """Les déplacements, société par société : ses états, ses compléments, et les variables du gabarit."""
    liste: list[Deplacement] = []
    for societe, versions in ETATS.items():
        source, arrivee = ANCIEN / societe, NOUVEAU / societe
        liste += [Deplacement(f"{societe}_{v}", source / v, arrivee / "etats" / v) for v in versions]
        liste.append(Deplacement(f"{societe}_complements", source / "complements", arrivee / "complements"))
    liste.append(
        Deplacement(
            "gabarit_variables",
            ANCIEN / "gabarit" / "variables.yaml",
            NOUVEAU / "gabarit" / "variables.yaml",
            fichier=True,
        )
    )
    return liste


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


def a_deplacer(d: Deplacement) -> tuple[int, list[str]]:
    """Le nombre de fichiers à déplacer et les écarts qui l'empêchent ; 0 si c'est déjà fait."""
    source, destination = RACINE / d.source, RACINE / d.destination
    if not source.exists():
        if destination.exists():
            return 0, []
        return 0, [f"{d.nom} : ni {d.source} ni {d.destination} n'existent"]
    ecarts: list[str] = []
    if source.is_file() != d.fichier:
        ecarts.append(f"{d.nom} : {d.source} n'est pas {'un fichier' if d.fichier else 'un dossier'}")
    if destination.exists():
        ecarts.append(f"{d.nom} : {d.destination} existe déjà")
    fichiers = suivis(d.source)
    if not fichiers:
        ecarts.append(f"{d.nom} : aucun fichier suivi dans {d.source}")
    non_suivis = _git("ls-files", "--others", "-z", "--", str(d.source))
    if non_suivis:
        ecarts.append(f"{d.nom} : {len(non_suivis)} fichier(s) non suivi(s), qui resteraient ({non_suivis[0]})")
    modifies = _git("diff", "--name-only", "-z", "--", str(d.source))
    modifies += _git("diff", "--cached", "--name-only", "-z", "--", str(d.source))
    if modifies:
        ecarts.append(f"{d.nom} : {len(modifies)} fichier(s) modifié(s) ou indexé(s) ({modifies[0]})")
    return len(fichiers), ecarts


def restes() -> list[str]:
    """Ce qui resterait dans 05_pme/societes une fois tout déplacé, hors des cinq README : un fichier
    qu'aucun déplacement ne prend, ou un dossier vide, que git ne voit pas."""
    pris = [d.source for d in deplacements()]
    ancien = RACINE / ANCIEN
    if not ancien.is_dir():
        return []
    presents = [*suivis(ANCIEN), *_git("ls-files", "--others", "-z", "--", str(ANCIEN))]
    vides = [str(d.relative_to(RACINE)) for d in ancien.rglob("*") if d.is_dir() and not any(d.iterdir())]
    return sorted(
        c
        for c in [*presents, *vides]
        if Path(c) not in RESTENT and not any(p == Path(c) or p in Path(c).parents for p in pris)
    )


def ecrire(prevus: list[tuple[Deplacement, int]]) -> None:
    """Déplace chacun par git mv, vérifie le compte de ses fichiers, puis vérifie qu'il ne reste que
    les cinq README."""
    for d, nombre in prevus:
        (RACINE / d.destination.parent).mkdir(parents=True, exist_ok=True)
        _git("mv", str(d.source), str(d.destination))
        arrives = len(suivis(d.destination))
        if arrives != nombre:
            raise ValueError(f"{d.nom} : {arrives} fichiers à l'arrivée au lieu de {nombre}")
        print(f"déplacé : {d.nom}, {nombre} fichier(s)")
    reste = {Path(c) for c in suivis(ANCIEN)}
    if reste != set(RESTENT):
        raise ValueError(f"{ANCIEN} garde {len(reste)} fichier(s) au lieu des {len(RESTENT)} README")


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    analyse.add_argument("--ecrire", action="store_true", help="déplacer ; sans elle, rien n'est écrit")
    options = analyse.parse_args(arguments)
    prevus: list[tuple[Deplacement, int]] = []
    tous_les_ecarts: list[str] = []
    for d in deplacements():
        nombre, ecarts = a_deplacer(d)
        tous_les_ecarts += ecarts
        if nombre:
            prevus.append((d, nombre))
            print(f"{d.nom} : {nombre} fichier(s), {d.source}{'' if d.fichier else '/'} -> {d.destination}")
        elif not ecarts:
            print(f"{d.nom} : déjà dans {d.destination}")
    tous_les_ecarts += [f"{c} : aucun déplacement ne le prend, il resterait dans {ANCIEN}" for c in restes()]
    suivis_restants = {Path(c) for c in suivis(ANCIEN)}
    absents = sorted(RESTENT - suivis_restants)
    tous_les_ecarts += [f"{r} : ce README devrait rester, il n'est pas suivi" for r in absents]
    print(f"En tout : {len(prevus)} déplacements, {sum(n for _, n in prevus)} fichiers.")
    if tous_les_ecarts:
        for ecart in tous_les_ecarts:
            print(f"écart : {ecart}", file=sys.stderr)
        print("Rien n'est écrit.", file=sys.stderr)
        return 1
    if not options.ecrire:
        print("Rien n'est écrit (--ecrire pour écrire).")
        return 0
    ecrire(prevus)
    return 0


if __name__ == "__main__":
    sys.exit(main())
