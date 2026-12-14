"""Déplace les jeux de la v1 et les fichiers communs dans 07_societes/ (ADR 0019, point 4, commit 8).

Chaque dossier quitte 07_taches/public/ pour le dossier de sa société, ou pour commun/ :

- dure/v2/                 ->  calorelle/reserve_longues/
- dure/                    ->  calorelle/taches_v1/dure/
- documents/               ->  calorelle/taches_v1/documents/
- <société>/dure/v2/       ->  <société>/reserve_longues/        (Domivelle, Négovelle)
- <société>/dure/          ->  <société>/taches_v1/dure/
- <société>/               ->  <société>/taches_v1/socle/
- gabarit/                 ->  gabarit/taches/
- etalon/                  ->  commun/etalon/
- modele_tache.yaml, types_communs.yaml  ->  commun/
- t<numéro>_<nom>.yaml, gravite.yaml, classement.yaml, libelles.yaml  ->  calorelle/taches_v1/socle/

Les sous-dossiers partent avant leur parent : dure/v2 avant dure, dure avant le socle. Le socle de
Calorelle, qui est la racine de public/, part en dernier, fichier par fichier. Aucun contenu ne
change : les jeux gardent leurs noms, les tâches leurs codes et leur version.

Rien d'autre ne se déplace : ni les jeux de la v2, ni les états, ni le dossier privé, ni
07_taches/README.md. Le script ne lit pas ease : les chemins que rend ease.taches changent dans le
même commit, à la main. Il dit ce qu'il ferait et n'écrit qu'avec --ecrire, par `git mv` ; un écart
l'arrête avant toute écriture. Une fois passé, il ne trouve plus rien à déplacer.

    python3 09_outillage/scripts/deplacer_jeux_v1.py [--ecrire]
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
ANCIEN = Path("07_taches") / "public"
NOUVEAU = Path("07_societes")
SOCIETES = ("domivelle", "negovelle")
"""Les sociétés dont le socle est un sous-dossier de public/ ; celui de Calorelle en est la racine."""
DU_SOCLE = re.compile(r"t[0-9]+_.*\.yaml|gravite\.yaml|classement\.yaml|libelles\.yaml")
"""Les fichiers de la racine de public/ qui sont du socle de Calorelle."""
COMMUNS = ("modele_tache.yaml", "types_communs.yaml")


@dataclass(frozen=True)
class Deplacement:
    """Un dossier ou un fichier, d'où il part et où il arrive, en chemins relatifs à la racine du dépôt."""

    nom: str
    source: Path
    destination: Path
    fichier: bool = False
    """Vrai pour un fichier seul ; faux pour un dossier, qui part en entier."""


def deplacements() -> list[Deplacement]:
    """Les déplacements des dossiers et des fichiers communs, dans l'ordre où ils se font : un
    sous-dossier avant son parent. Le socle de Calorelle s'y ajoute à la fin (socle_calorelle)."""
    calorelle = NOUVEAU / "calorelle"
    liste = [
        Deplacement("dure_v2", ANCIEN / "dure" / "v2", calorelle / "reserve_longues"),
        Deplacement("dure", ANCIEN / "dure", calorelle / "taches_v1" / "dure"),
        Deplacement("documents", ANCIEN / "documents", calorelle / "taches_v1" / "documents"),
    ]
    for societe in SOCIETES:
        source, arrivee = ANCIEN / societe, NOUVEAU / societe
        liste += [
            Deplacement(f"{societe}_dure_v2", source / "dure" / "v2", arrivee / "reserve_longues"),
            Deplacement(f"{societe}_dure", source / "dure", arrivee / "taches_v1" / "dure"),
            Deplacement(societe, source, arrivee / "taches_v1" / "socle"),
        ]
    liste.append(Deplacement("gabarit", ANCIEN / "gabarit", NOUVEAU / "gabarit" / "taches"))
    liste.append(Deplacement("etalon", ANCIEN / "etalon", NOUVEAU / "commun" / "etalon"))
    liste += [Deplacement(nom, ANCIEN / nom, NOUVEAU / "commun" / nom, fichier=True) for nom in COMMUNS]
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


def socle_calorelle() -> list[Deplacement]:
    """Le socle de Calorelle : les fichiers suivis de la racine de public/ qui sont du socle, un par un."""
    arrivee = NOUVEAU / "calorelle" / "taches_v1" / "socle"
    noms = sorted(Path(c).name for c in suivis(ANCIEN) if Path(c).parent == ANCIEN and DU_SOCLE.fullmatch(Path(c).name))
    return [Deplacement(f"public/{nom}", ANCIEN / nom, arrivee / nom, fichier=True) for nom in noms]


def _sous(chemins: list[str], avant: list[Deplacement], d: Deplacement) -> list[str]:
    """Les chemins qui seront encore sous la source au moment du déplacement : ceux qu'un déplacement
    d'avant n'a pas déjà emportés."""
    partis = [a.source for a in avant if not a.fichier and d.source in a.source.parents]
    return [c for c in chemins if not any(p in Path(c).parents for p in partis)]


def a_deplacer(d: Deplacement, avant: list[Deplacement]) -> tuple[int, list[str]]:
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
    fichiers = _sous(suivis(d.source), avant, d)
    if not fichiers:
        ecarts.append(f"{d.nom} : aucun fichier suivi dans {d.source}")
    non_suivis = _sous(_git("ls-files", "--others", "-z", "--", str(d.source)), avant, d)
    if non_suivis:
        ecarts.append(f"{d.nom} : {len(non_suivis)} fichier(s) non suivi(s), qui resteraient ({non_suivis[0]})")
    modifies = _git("diff", "--name-only", "-z", "--", str(d.source))
    modifies += _git("diff", "--cached", "--name-only", "-z", "--", str(d.source))
    modifies = _sous(modifies, avant, d)
    if modifies:
        ecarts.append(f"{d.nom} : {len(modifies)} fichier(s) modifié(s) ou indexé(s) ({modifies[0]})")
    return len(fichiers), ecarts


def restes() -> list[str]:
    """Ce qui resterait dans public/ une fois tout déplacé : un fichier qu'aucun déplacement ne prend,
    ou un dossier vide, que git ne voit pas et qui empêcherait de retirer public/."""
    pris = [d.source for d in [*deplacements(), *socle_calorelle()]]
    ancien = RACINE / ANCIEN
    if not ancien.is_dir():
        return []
    presents = [*suivis(ANCIEN), *_git("ls-files", "--others", "-z", "--", str(ANCIEN))]
    vides = [str(d.relative_to(RACINE)) for d in ancien.rglob("*") if d.is_dir() and not any(d.iterdir())]
    return sorted(c for c in [*presents, *vides] if not any(p == Path(c) or p in Path(c).parents for p in pris))


def ecrire(prevus: list[tuple[Deplacement, int]]) -> None:
    """Déplace chacun par git mv, vérifie le compte de ses fichiers, puis retire l'ancien dossier vide."""
    for d, nombre in prevus:
        (RACINE / d.destination.parent).mkdir(parents=True, exist_ok=True)
        _git("mv", str(d.source), str(d.destination))
        arrives = len(suivis(d.destination))
        if arrives != nombre:
            raise ValueError(f"{d.nom} : {arrives} fichiers à l'arrivée au lieu de {nombre}")
        if not d.fichier:
            print(f"déplacé : {d.nom}, {nombre} fichiers")
    ancien = RACINE / ANCIEN
    if suivis(ANCIEN) or (ancien.is_dir() and any(ancien.iterdir())):
        raise ValueError(f"{ANCIEN} n'est pas vide après le déplacement")
    if ancien.is_dir():
        ancien.rmdir()


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    analyse.add_argument("--ecrire", action="store_true", help="déplacer ; sans elle, rien n'est écrit")
    options = analyse.parse_args(arguments)
    prevus: list[tuple[Deplacement, int]] = []
    tous_les_ecarts: list[str] = []
    dossiers = deplacements()
    for rang, d in enumerate(dossiers):
        nombre, ecarts = a_deplacer(d, dossiers[:rang])
        tous_les_ecarts += ecarts
        if nombre:
            prevus.append((d, nombre))
            print(f"{d.nom} : {nombre} fichier(s), {d.source}{'' if d.fichier else '/'} -> {d.destination}")
        elif not ecarts:
            print(f"{d.nom} : déjà dans {d.destination}")
    socle = socle_calorelle()
    du_socle = 0
    for d in socle:
        nombre, ecarts = a_deplacer(d, [])
        tous_les_ecarts += ecarts
        if nombre:
            prevus.append((d, nombre))
            du_socle += nombre
    arrivee = NOUVEAU / "calorelle" / "taches_v1" / "socle"
    if du_socle:
        print(f"public : {du_socle} fichier(s), un par un, {ANCIEN}/ -> {arrivee}/")
    elif (RACINE / arrivee).is_dir():
        print(f"public : déjà dans {arrivee}/")
    tous_les_ecarts += [f"{c} : aucun déplacement ne le prend, il resterait dans {ANCIEN}" for c in restes()]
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
    if du_socle:
        print(f"déplacé : public, {du_socle} fichiers")
    return 0


if __name__ == "__main__":
    sys.exit(main())
