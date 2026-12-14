"""Le poste de mesure, seul endroit d'où part un run (cadrage du dépôt public et de l'organisation,
section 10 ; JOURNAL, entrée 285) ; son emplacement et ses noms sont ceux de l'ADR 0020.

    <dépôt>/13_postes/1, /2, /3    trois postes, interchangeables : un modèle par API ou la carte

Un poste est un worktree de l'atelier figé sur un commit, posé par make poste-mesure POSTE=1, 2 ou 3
(09_outillage/scripts/poste_de_mesure.py, qui tient la même liste), dans 13_postes/ de l'atelier,
hors git (ADR 0020 ; avant lui, <dépôt>_postes/api et /local, à côté de l'atelier). Ses runs s'écrivent
dans le 99_local de l'atelier, par un lien. make mesure et make mesure-tau2 refusent un run lancé
d'ailleurs, l'atelier compris, d'un poste modifié, ou d'un commit qui n'est pas dans main.

Un run d'un jeu de la v2 (JEUX_EN_ESSAI) est un essai qui ne compte pas tant que le commit du poste ne
contient pas l'étiquette du protocole de la v2 (ETIQUETTE_V2), posée quand ce protocole est figé (R7) :
sa fiche le dit dans le nom de son jeu (MARQUE_ESSAI_V2), et ni un rapport, ni un classement, ni
make publier ne le prennent. Avant la fusion de la v2 dans main (décision d'Alexandre du 2026-12-02),
ces essais partaient d'un commit de la branche v2/preparation, hors de main, et portaient la marque
ANCIENNE_MARQUE_ESSAI_V2 ; cette dérogation est close, la v2 se prépare dans main.

L'image du banc (étape 8) tient lieu de poste : faite de l'archive d'un commit, sans dépôt git, elle
ne se modifie pas, et son commit est dans POA_COMMIT_IMAGE, comme pour executeur.version_code. Ses
runs ne sont jamais officiels ; ceux qu'on garde vont dans 99_local/importes/ (JOURNAL, entrée 304).
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from ease.taches import JEUX_V2

POSTES = ("1", "2", "3")
"""Les trois postes, sans rôle attaché : plusieurs runs tournent sur le même poste quand ils partagent
un commit (le verrou est par candidat) ; un autre poste sert quand deux runs ont besoin de deux commits.
Sur la carte, un run à la fois, quel que soit le poste."""


ETIQUETTE_V2 = "protocole-v2"
"""L'étiquette git du protocole de la v2 figé ; avant elle, tout run d'un jeu de la v2 est un essai."""

MARQUE_ESSAI_V2 = "essai_v2_"
"""Le préfixe du nom du jeu dans la fiche de run : « essai v2, ne compte pas ». Le contrat de la fiche
n'a pas de champ libre, et ce nom est un texte libre (minuscules, chiffres, _)."""

ANCIENNE_MARQUE_ESSAI_V2 = "essai_v2_hors_main_"
"""La marque des essais de la v2 faits avant la fusion, depuis la branche v2/preparation. Elle commence
par MARQUE_ESSAI_V2 : est_nom_d_essai_v2 reconnaît les deux."""


def nom_jeu_du_run(nom_du_jeu: str, version: str, essai_v2: bool) -> str:
    """Le nom du jeu écrit dans la fiche d'un run : <jeu>_<version>, précédé de la marque pour un essai v2."""
    return f"{MARQUE_ESSAI_V2 if essai_v2 else ''}{nom_du_jeu}_{version}"


def est_nom_d_essai_v2(nom_jeu: str) -> bool:
    """Vrai si le nom du jeu d'une fiche de run porte la marque d'un essai v2, d'avant ou d'après la
    fusion : ce run n'entre ni dans un rapport, ni dans une publication."""
    return nom_jeu.startswith(MARQUE_ESSAI_V2)


def _git(*arguments: str, dans: Path) -> subprocess.CompletedProcess[str]:
    environnement = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")} | {"GIT_OPTIONAL_LOCKS": "0"}
    return subprocess.run(["git", *arguments], cwd=dans, capture_output=True, text=True, env=environnement, check=False)


DOSSIER_POSTES = "13_postes"
"""Le dossier des postes dans l'atelier, hors git ; les outils de l'atelier ne le lisent pas (ADR 0020)."""


def postes_de(principal: Path) -> Path:
    """Le dossier des postes d'un atelier : 13_postes/, dedans, ignoré par git, la garde et ruff."""
    return principal / DOSSIER_POSTES


def _dans(commit: str, branche: str, dans: Path) -> bool:
    return _git("merge-base", "--is-ancestor", commit, branche, dans=dans).returncode == 0


def sans_marque_d_essai(nom_jeu: str) -> str:
    """Le nom du jeu d'une fiche sans sa marque d'essai, l'ancienne ou la nouvelle."""
    for marque in (ANCIENNE_MARQUE_ESSAI_V2, MARQUE_ESSAI_V2):
        if nom_jeu.startswith(marque):
            return nom_jeu.removeprefix(marque)
    return nom_jeu


JEUX_EN_ESSAI = (*JEUX_V2, "dure_v2")
"""Les jeux dont un run est un essai avant ETIQUETTE_V2 : ceux de la v2, et dure_v2, l'ancienne tranche
longue de la v2 rangée dans 07_societes/calorelle/reserve_longues/, ni mesurée ni publiée avant la v2."""


def est_essai_v2(racine: Path, jeu: str | None) -> bool:
    """Vrai pour un run d'un jeu de JEUX_EN_ESSAI tant que le commit de racine ne contient pas
    ETIQUETTE_V2 ; l'image du banc, sans dépôt git, n'a pas d'étiquette : ces runs y sont des essais."""
    if jeu not in JEUX_EN_ESSAI:
        return False
    if os.environ.get("POA_COMMIT_IMAGE") and not (racine / ".git").exists():
        return True
    return not _dans(ETIQUETTE_V2, "HEAD", racine)


def refus_hors_poste(racine: Path) -> str | None:
    """Pourquoi un run ne peut pas partir de racine, ou None s'il le peut."""
    if os.environ.get("POA_COMMIT_IMAGE") and not (racine / ".git").exists():
        return None
    commun = _git("rev-parse", "--path-format=absolute", "--git-common-dir", dans=racine)
    if commun.returncode != 0:
        return f"{racine} n'est pas dans un dépôt git"
    principal = Path(commun.stdout.strip()).parent.resolve()
    dossier = racine.resolve()
    if dossier.parent != postes_de(principal).resolve() or dossier.name not in POSTES:
        return (
            f"{dossier} n'est pas un poste de mesure ; un run part de {postes_de(principal)}/1, /2 ou /3, "
            "préparé par make poste-mesure POSTE=1, 2 ou 3"
        )
    if _git("status", "--porcelain", dans=dossier).stdout.strip():
        return f"le poste {dossier.name} a des modifications ; un poste ne se modifie pas"
    if not _dans("HEAD", "main", dossier):
        commit = _git("rev-parse", "--short", "HEAD", dans=dossier).stdout.strip()
        return f"le commit {commit} du poste {dossier.name} n'est pas dans main"
    return None
