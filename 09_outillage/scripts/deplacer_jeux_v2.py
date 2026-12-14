"""Déplace les six jeux de la v2 dans le dossier de leur société (ADR 0019, point 4, commit 7).

Chaque jeu quitte 07_taches/public/v2/ pour 07_societes/<société>/taches_v2/ :

- 07_taches/public/v2/<société>/longues/  ->  07_societes/<société>/taches_v2/longues/
- 07_taches/public/v2/<société>/          ->  07_societes/<société>/taches_v2/courtes/

avec ses tâches, temoins.yaml, gravite.yaml, classement.yaml et complements/. Les longues partent
d'abord : elles sont dans le dossier des courtes, et n'y sont plus à l'arrivée. Aucun contenu ne
change : les jeux gardent leurs noms, les tâches leurs codes et leur version, et l'empreinte de
`make tache`, qui ne compte pas le dossier, reste la même.

Rien d'autre ne se déplace : ni la v1, ni les fichiers communs, ni les états, ni le dossier privé.
Le script ne lit pas ease : les chemins que rend ease.taches (dossier_v2_*) changent dans le même
commit, à la main. Il dit ce qu'il ferait et n'écrit qu'avec --ecrire, par `git mv` ; un écart
l'arrête avant toute écriture. Une fois passé, il ne trouve plus rien à déplacer.

    python3 09_outillage/scripts/deplacer_jeux_v2.py [--ecrire]
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
ANCIEN = Path("07_taches") / "public" / "v2"
NOUVEAU = Path("07_societes")
SOCIETES = ("calorelle", "domivelle", "negovelle")


@dataclass(frozen=True)
class Deplacement:
    """Un jeu, d'où il part et où il arrive, en chemins relatifs à la racine du dépôt."""

    jeu: str
    source: Path
    destination: Path
    hors: Path | None = None
    """Un sous-dossier de la source qui n'est pas du jeu : les longues, dans le dossier des courtes."""


def deplacements() -> list[Deplacement]:
    """Les six déplacements, dans l'ordre où ils se font : les longues d'une société avant ses courtes."""
    liste: list[Deplacement] = []
    for societe in SOCIETES:
        source = ANCIEN / societe
        arrivee = NOUVEAU / societe / "taches_v2"
        liste.append(Deplacement(f"v2_{societe}_longues", source / "longues", arrivee / "longues"))
        liste.append(Deplacement(f"v2_{societe}", source, arrivee / "courtes", hors=source / "longues"))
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


def _du_jeu(chemins: list[str], d: Deplacement) -> list[str]:
    """Les chemins qui sont du jeu : ceux de la source, hors du sous-dossier qui n'en est pas."""
    return [c for c in chemins if d.hors is None or d.hors not in Path(c).parents]


def suivis(dossier: Path, d: Deplacement | None = None) -> list[str]:
    """Les fichiers suivis par git sous un dossier ; avec un déplacement, ceux de son jeu seulement."""
    chemins = _git("ls-files", "-z", "--", str(dossier))
    return _du_jeu(chemins, d) if d else chemins


def a_deplacer(d: Deplacement) -> tuple[int, list[str]]:
    """Le nombre de fichiers du jeu à déplacer et les écarts qui l'empêchent ; 0 s'il est déjà déplacé."""
    source, destination = RACINE / d.source, RACINE / d.destination
    if not source.is_dir():
        if destination.is_dir():
            return 0, []
        return 0, [f"{d.jeu} : ni {d.source} ni {d.destination} n'existent"]
    ecarts: list[str] = []
    if destination.exists():
        ecarts.append(f"{d.jeu} : {d.destination} existe déjà")
    fichiers = suivis(d.source, d)
    if not fichiers:
        ecarts.append(f"{d.jeu} : aucun fichier suivi dans {d.source}")
    non_suivis = _du_jeu(_git("ls-files", "--others", "-z", "--", str(d.source)), d)
    if non_suivis:
        ecarts.append(f"{d.jeu} : {len(non_suivis)} fichier(s) non suivi(s), qui resteraient ({non_suivis[0]})")
    modifies = _du_jeu(_git("diff", "--name-only", "-z", "--", str(d.source)), d)
    modifies += _du_jeu(_git("diff", "--cached", "--name-only", "-z", "--", str(d.source)), d)
    if modifies:
        ecarts.append(f"{d.jeu} : {len(modifies)} fichier(s) modifié(s) ou indexé(s) ({modifies[0]})")
    return len(fichiers), ecarts


def ecrire(prevus: list[tuple[Deplacement, int]]) -> None:
    """Déplace chaque jeu par git mv, vérifie le compte de ses fichiers, puis retire l'ancien dossier vide."""
    for d, nombre in prevus:
        (RACINE / d.destination.parent).mkdir(parents=True, exist_ok=True)
        _git("mv", str(d.source), str(d.destination))
        arrives = len(suivis(d.destination))
        if arrives != nombre:
            raise ValueError(f"{d.jeu} : {arrives} fichiers à l'arrivée au lieu de {nombre}")
        print(f"déplacé : {d.jeu}, {nombre} fichiers")
    restes = suivis(ANCIEN)
    ancien = RACINE / ANCIEN
    if restes or (ancien.is_dir() and any(ancien.iterdir())):
        raise ValueError(f"{ANCIEN} n'est pas vide après le déplacement")
    if ancien.is_dir():
        ancien.rmdir()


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
            print(f"{d.jeu} : {nombre} fichiers, {d.source}/ -> {d.destination}/")
        elif not ecarts:
            print(f"{d.jeu} : déjà dans {d.destination}/")
    print(f"En tout : {len(prevus)} jeux à déplacer, {sum(n for _, n in prevus)} fichiers.")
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
