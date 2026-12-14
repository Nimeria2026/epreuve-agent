"""Les jeux de la v2 (ADR 0015, 00_docs/adr/2026-11-01_0015_organisation_des_taches_v2.md, points 1, 7 et 8) : des
tâches publiques rangées dans la forme des parts cachées (ease.cachees), un dossier par jeu :

    <jeu>/<identifiant>.yaml        les tâches, au contrat des tâches, chacune au nom de son fichier
    <jeu>/temoins.yaml              les gestes du parfait et du toujours faux, en YAML
    <jeu>/gravite.yaml              leurs contrôles graves, s'il y en a (ease.gravite)
    <jeu>/classement.yaml           leur classement (ease.classement)
    <jeu>/complements/<nom>/        leurs compléments d'état, des fichiers qu'aucun générateur ne
                                    réécrit

Les gestes restent tels que l'auteur les a écrits et que verifier_tache.py les a joués, sans
traduction en Python ; ceux d'une ancienne tâche copiée dans un jeu de la v2 y sont aussi, portés du
Python de la v1 par gestes_anciennes_en_yaml.py (ADR 0019, commit 2). Les jeux se déclarent
avec l'intégration, dans ease.taches (JEUX_V2) et ease.temoins (TERRAINS) : v2_calorelle, v2_calorelle_longues,
v2_domivelle, v2_domivelle_longues, v2_negovelle et v2_negovelle_longues le sont.
L'intégration d'un brouillon dans un jeu : 09_outillage/scripts/integrer_tache.py.
"""

from __future__ import annotations

import re
from pathlib import Path

from ease.cachees import temoins_caches
from ease.contrats.tache import Tache
from ease.jouet import Actions
from ease.taches import lire_tache

COMPLEMENTS = "complements"
FICHIER_TEMOINS = "temoins.yaml"
FICHIER_GRAVITE = "gravite.yaml"
FICHIER_CLASSEMENT = "classement.yaml"
IDENTIFIANT = re.compile(r"^[a-z]+[0-9]+_[a-z0-9_]+$")
"""Le nom d'une tâche d'un jeu de la v2 : son code (t64, dv38, ngh30) et un nom parlant (ADR 0015,
point 2)."""


def fichiers_des_taches(dossier: Path) -> list[Path]:
    """Les fichiers des tâches d'un jeu, dans l'ordre de leurs noms ; aucun sans dossier."""
    return sorted(p for p in dossier.glob("*.yaml") if IDENTIFIANT.match(p.stem)) if dossier.is_dir() else []


def taches_du_dossier(dossier: Path) -> list[Tache]:
    """Les tâches d'un jeu de la v2, dans l'ordre de leurs noms ; lève l'erreur de
    ease.taches.lire_tache pour une tâche qui ne se lit pas, ou qui ne porte pas le nom de son
    fichier."""
    return [lire_tache(chemin) for chemin in fichiers_des_taches(dossier)]


def temoins_du_dossier(dossier: Path) -> tuple[dict[str, Actions], dict[str, Actions]]:
    """(solutions, erreurs) des tâches du jeu, lues dans son temoins.yaml ; vides sans fichier."""
    return temoins_caches(dossier)


def dossier_des_complements(dossier: Path) -> Path:
    """Où le terrain du jeu cherche d'abord les compléments de ses tâches."""
    return dossier / COMPLEMENTS
