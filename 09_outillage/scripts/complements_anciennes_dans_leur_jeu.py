"""Copie dans le complements/ de leur jeu les compléments des tâches de la v2 qui se lisent encore
dans le dossier de leur société (ADR 0019, point 4, commit 3).

Le terrain d'un jeu de la v2 cherche le complément d'une tâche dans le complements/ du jeu, puis,
faute de l'y trouver, dans 07_societes/<société>/complements/ (ease.pme.dossier_complement).
Tant qu'une tâche dépend de ce repli, renommer son complément dans le jeu la laisserait lire
l'ancien dossier de la société, ou plus rien. Ce script ôte cette dépendance : il copie le dossier
tel quel, sans toucher à celui de la société, que la v1 continue de lire.

Pour chaque jeu de la v2, il prend les tâches dont le complément n'est pas dans le complements/ du
jeu, relève son empreinte (ease.pme.empreinte_complement) et dit ce qu'il ferait. Il n'écrit
qu'avec --ecrire, puis relit l'empreinte de chaque complément copié : un écart rend 1. Un
complément déjà dans le jeu n'est jamais réécrit, même s'il diffère de celui de la société : le
jeu fait foi. Une fois passé, il ne trouve plus rien à copier.

    uv run --all-packages python 09_outillage/scripts/complements_anciennes_dans_leur_jeu.py [--ecrire]
"""

from __future__ import annotations

import argparse
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from ease.chargement import dossier_complements
from ease.jeux_v2 import dossier_des_complements
from ease.pme import empreinte_complement
from ease.taches import JEUX_V2, dossier_du_jeu, societe_de, taches_du_jeu


@dataclass(frozen=True)
class Copie:
    """Un complément à copier : la tâche qui le lit, sa source, sa destination, son empreinte."""

    tache: str
    nom: str
    societe: str
    source: Path
    destination: Path
    empreinte: str

    @property
    def fichiers(self) -> int:
        return sum(1 for chemin in self.source.rglob("*") if chemin.is_file())


def a_copier(jeu: str) -> tuple[list[Copie], int, list[str]]:
    """Les compléments du jeu à copier, le nombre de ceux qu'il porte déjà, et les écarts."""
    complements = dossier_des_complements(dossier_du_jeu(jeu))
    copies: dict[str, Copie] = {}
    deja: set[str] = set()
    ecarts: list[str] = []
    for tache in taches_du_jeu(jeu):
        nom = tache.complement
        if nom is None or nom in copies:
            continue
        if (complements / nom).is_dir():
            deja.add(nom)
            continue
        societe = societe_de(tache)
        source = dossier_complements(societe) / nom
        if not source.is_dir():
            ecarts.append(f"{jeu}, {tache.identifiant} : complément {nom} absent du jeu et de {source.parent}")
            continue
        copies[nom] = Copie(
            tache.identifiant, nom, societe, source, complements / nom, empreinte_complement(nom, societe, complements)
        )
    return list(copies.values()), len(deja), ecarts


def copier(copie: Copie) -> str | None:
    """Copie le dossier tel quel et rend l'écart d'empreinte, s'il y en a un."""
    shutil.copytree(copie.source, copie.destination)
    apres = empreinte_complement(copie.nom, copie.societe, copie.destination.parent)
    if apres != copie.empreinte:
        return f"{copie.nom} : empreinte {copie.empreinte} avant, {apres} après"
    return None


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    analyse.add_argument("--ecrire", action="store_true", help="copier les compléments ; sans elle, rien n'est écrit")
    options = analyse.parse_args(arguments)
    toutes: list[Copie] = []
    tous_les_ecarts: list[str] = []
    for jeu in JEUX_V2:
        copies, deja, ecarts = a_copier(jeu)
        toutes += copies
        tous_les_ecarts += ecarts
        print(f"{jeu} : {len(copies)} compléments à copier, {deja} déjà dans le jeu")
        for copie in copies:
            print(f"  {copie.tache} : {copie.nom}, {copie.fichiers} fichiers, empreinte {copie.empreinte}")
    print(f"En tout : {len(toutes)} compléments, {sum(copie.fichiers for copie in toutes)} fichiers.")
    if tous_les_ecarts:
        for ecart in tous_les_ecarts:
            print(f"écart : {ecart}", file=sys.stderr)
        print("Rien n'est écrit.", file=sys.stderr)
        return 1
    if not options.ecrire:
        print("Rien n'est écrit (--ecrire pour écrire).")
        return 0
    apres = [ecart for ecart in map(copier, toutes) if ecart is not None]
    for ecart in apres:
        print(f"écart : {ecart}", file=sys.stderr)
    return 1 if apres else 0


if __name__ == "__main__":
    sys.exit(main())
