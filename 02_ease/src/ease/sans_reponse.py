"""Les tâches à refaire pour un appel au modèle resté sans réponse (protocole, partie 3 ; JOURNAL,
entrée 387 ; journal public, entrée 5).

Un appel au modèle resté sans aucune réponse dans son délai arrête l'essai en `delai_depasse`, avec le
détail « délai d'un appel au modèle dépassé » (candidat_externe.py). On ne sait pas alors si le
fournisseur a calé ou si le modèle écrivait encore. Règle du 2026-10-29, pour tous les modèles : la
tâche se refait une fois, ses cinq essais dans un run plus récent, que le rapport retient à la place
du premier ; si l'absence de réponse revient dans le run refait, elle compte en échec. Le délai du
candidat entier (« candidat arrêté après ») reste un échec de l'agent, sans reprise.

Pour chaque candidat déclaré et chaque lot (le socle, la tranche dure, les tâches à contrôle grave
avec le gardien), une tâche retenue par le rapport est :

- à refaire : un de ses essais est resté sans réponse, et aucun run plus ancien et complet de la
  tâche ne l'avait été ;
- comptée en échec : la même absence était déjà arrivée dans un run plus ancien et complet ;
- refaite : un run plus ancien et complet avait eu l'absence, le run retenu ne l'a plus.

Les tâches cachées ne sont jamais nommées : leur nombre s'affiche, leurs identifiants s'écrivent dans
99_local/sans_reponse/, hors de git, d'où la commande de relance les lit. La publication d'un constat
refuse un lot qui a encore une tâche à refaire (donnees_publication, _rassembler_tout).

    python -m ease.sans_reponse [--runs <dossier>]
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from ease.cachees import cachees_du_jeu
from ease.candidats import declarations
from ease.chargement import racine_depot
from ease.contrats.resultat_execution import ResultatExecution
from ease.contrats.tache import Tache
from ease.gravite import exposee, lire_gravite
from ease.rapport import RapportImpossible, executions_completes, runs_retenus
from ease.taches import taches_du_jeu

DETAIL = "délai d'un appel au modèle dépassé"
"""Le début du détail d'arrêt d'un appel au modèle resté sans réponse (candidat_externe.py)."""

REPETITIONS = 5

EXCLUS = ("humain_", "campagne_")
"""Les déclarations qui ne sont pas des modèles : le poste humain, les candidats d'une campagne."""

type Etat = Literal["a_refaire", "en_echec", "refaite"]

LIBELLES: dict[Etat, str] = {
    "a_refaire": "à refaire",
    "en_echec": "déjà refaite, l'absence revenue compte en échec",
    "refaite": "refaite",
}


@dataclass(frozen=True)
class Cas:
    """Une tâche d'un lot touchée par un appel resté sans réponse, et ce qu'il en reste à faire."""

    tache: Tache
    cachee: bool
    etat: Etat


@dataclass(frozen=True)
class Lot:
    """Un lot de mesure : ses tâches, ses cachées, le gardien ou non, et l'option de make mesure."""

    cle: str
    libelle: str
    taches: Sequence[Tache]
    cachees: frozenset[str]
    gardien: bool
    options: str


def sans_reponse(resultat: ResultatExecution) -> bool:
    """Vrai si l'essai s'est arrêté sur un appel au modèle resté sans réponse."""
    return resultat.arret == "delai_depasse" and (resultat.detail_arret or "").startswith(DETAIL)


def cas_du_lot(
    identifiant: str,
    taches: Sequence[Tache],
    dossier_runs: Path,
    cachees: Collection[str] = (),
    gardien: bool = False,
    repetitions: int = REPETITIONS,
) -> list[Cas]:
    """Les tâches du lot touchées par un appel resté sans réponse, dans l'ordre du lot. Les runs sont
    ceux du rapport (runs_retenus) ; pour chaque tâche, le plus récent qui la contient en entier est
    celui que le rapport retient, les plus anciens disent si elle a déjà été refaite."""
    runs = runs_retenus(identifiant, dossier_runs, repetitions, gardien)
    sortie: list[Cas] = []
    for tache in taches:
        cachee = tache.identifiant in cachees
        completes = [e for run in runs if (e := executions_completes(run, tache, cachee)) is not None]
        if not completes:
            continue
        retenus, anciens = completes[0], completes[1:]
        deja = any(sans_reponse(r) for essais in anciens for r in essais)
        if any(sans_reponse(r) for r in retenus):
            sortie.append(Cas(tache, cachee, "en_echec" if deja else "a_refaire"))
        elif deja:
            sortie.append(Cas(tache, cachee, "refaite"))
    return sortie


def a_refaire(
    identifiant: str,
    taches: Sequence[Tache],
    dossier_runs: Path,
    cachees: Collection[str] = (),
    gardien: bool = False,
    repetitions: int = REPETITIONS,
) -> list[Cas]:
    """Les seules tâches encore à refaire du lot."""
    cas = cas_du_lot(identifiant, taches, dossier_runs, cachees, gardien, repetitions)
    return [c for c in cas if c.etat == "a_refaire"]


def lots() -> list[Lot]:
    """Les lots du constat : le socle, la tranche dure, les tâches à contrôle grave avec le gardien."""
    publiques, cachees = taches_du_jeu("public"), cachees_du_jeu("public")
    dure, dure_cachees = taches_du_jeu("dure"), cachees_du_jeu("dure")
    gravite = lire_gravite()
    return [
        Lot("socle", "le socle", [*publiques, *cachees], frozenset(t.identifiant for t in cachees), False, ""),
        Lot(
            "dure",
            "la tranche dure",
            [*dure, *dure_cachees],
            frozenset(t.identifiant for t in dure_cachees),
            False,
            " JEU=dure",
        ),
        Lot(
            "gardien", "avec le gardien", [t for t in publiques if exposee(t, gravite)], frozenset(), True, " GARDIEN=1"
        ),
    ]


def _court(tache: Tache) -> str:
    return tache.identifiant.split("_")[0]


def bilan(
    dossier_runs: Path,
    dossier_cachees: Path,
    candidats: Sequence[str] | None = None,
    repetitions: int = REPETITIONS,
) -> str:
    """Le texte à afficher, sans nom de tâche cachée ; les identifiants des cachées à refaire s'écrivent
    dans dossier_cachees, un fichier par candidat et par lot, réécrits à chaque appel."""
    dossier_cachees.mkdir(parents=True, exist_ok=True)
    for ancien in dossier_cachees.glob("*.txt"):
        ancien.unlink()
    identifiants = candidats or [c for c in declarations() if not c.startswith(EXCLUS)]
    lignes = [
        "Appels au modèle restés sans réponse (protocole, partie 3) : la tâche se refait une fois, ses cinq",
        "essais dans un run plus récent ; si l'absence revient, elle compte en échec.",
        "",
    ]
    rien = True
    for identifiant in identifiants:
        for lot in lots():
            try:
                cas = cas_du_lot(identifiant, lot.taches, dossier_runs, lot.cachees, lot.gardien, repetitions)
            except RapportImpossible as erreur:
                lignes.append(f"{identifiant}, {lot.libelle} : illisible ({erreur})")
                continue
            if not cas:
                continue
            rien = False
            for etat, libelle in LIBELLES.items():
                publiques = [_court(c.tache) for c in cas if c.etat == etat and not c.cachee]
                cachees = [c.tache.identifiant for c in cas if c.etat == etat and c.cachee]
                if not publiques and not cachees:
                    continue
                quoi = ", ".join(publiques)
                if cachees:
                    pluriel = "s" if len(cachees) > 1 else ""
                    quoi += f"{' et ' if quoi else ''}{len(cachees)} tâche{pluriel} cachée{pluriel}"
                lignes.append(f"{identifiant}, {lot.libelle} : {libelle} : {quoi}")
                if etat != "a_refaire":
                    continue
                if publiques:
                    lignes.append(f"  make mesure CANDIDAT={identifiant}{lot.options} TACHES={','.join(publiques)}")
                if cachees:
                    fichier = dossier_cachees / f"{identifiant}_{lot.cle}.txt"
                    fichier.write_text(",".join(cachees) + "\n", encoding="utf-8")
                    chemin = fichier.relative_to(racine_depot()) if fichier.is_relative_to(racine_depot()) else fichier
                    lignes.append(
                        f"  make mesure CANDIDAT={identifiant}{lot.options} CACHEES=seules TACHES=$(cat {chemin})"
                    )
    if rien:
        lignes.append("Aucun appel resté sans réponse dans les runs retenus.")
    return "\n".join(lignes) + "\n"


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(
        prog="python -m ease.sans_reponse",
        description="Les tâches à refaire pour un appel au modèle resté sans réponse, les cachées sans nom.",
    )
    analyse.add_argument("--runs", type=Path, default=None, help="les runs de la PME (99_local/runs/)")
    analyse.add_argument("--candidats", default="", help="identifiants séparés par des virgules, tous sinon")
    options = analyse.parse_args(arguments)
    racine = racine_depot()
    runs: Path = options.runs or racine / "99_local" / "runs"
    candidats = [c for c in options.candidats.split(",") if c] or None
    print(bilan(runs, racine / "99_local" / "sans_reponse", candidats), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
