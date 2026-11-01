"""Le tableau interne de tous les modèles mesurés depuis le début (JOURNAL, entrées 373 et 374).

Une ligne par candidat déclaré qui a des runs, un tableau par lot : le socle (tâches publiques et
cachées des publications), la tranche dure (et sa part cachée), les tâches à contrôle grave sans puis
avec le gardien, et τ²-bench. Les exécutions sont celles du rapport (`rassembler`) : versions courantes
des tâches, cinq répétitions, run le plus récent d'abord, sans les erreurs techniques.

Chaque ligne dit sur combien de tâches du lot elle repose : un candidat mesuré sur une partie d'un lot
n'a pas le même dénominateur qu'un autre, et ses chiffres ne se comparent qu'avec cette réserve. Les
fourchettes viennent du même bootstrap que le rapport, avec moins de tirages (TIRAGES) : le tableau
sert à se repérer, les chiffres publiés restent ceux des constats. Les tâches cachées comptent sans
nom.

Jamais publié : le tableau s'écrit dans 99_local/rapports/, hors de git.

    python -m ease.tableau_interne [--sortie <fichier.md>] [--runs <dossier>] [--runs-tau2 <dossier>]
"""

from __future__ import annotations

import argparse
import math
import statistics
import sys
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from ease.cachees import cachees_du_jeu
from ease.candidats import declarations, lire_candidat
from ease.chargement import racine_depot
from ease.contrats.resultat_execution import ResultatExecution
from ease.contrats.tache import Tache
from ease.donnees_publication import (
    PARTS,
    essais_tau2,
    nombre,
    pourcent,
    publiques_publiees,
    rassembler_reference,
)
from ease.gravite import Gravite, exposee, fautes_graves, lire_gravite
from ease.instantane_tau2 import InstantaneImpossible, chemin_instantane, scores_publies
from ease.mesure_tau2 import declarations_tau2, lire_candidat_tau2
from ease.rapport import RapportImpossible, bootstrap, dollars_par_reussite, euros_par_reussite, rassembler, taux
from ease.statistiques import intervalle_wilson
from ease.taches import taches_du_jeu

TIRAGES = 2_000
"""Tirages du bootstrap : moins que le rapport (10 000), pour que tout le tableau se calcule vite."""

REPETITIONS = 5

PUBLIES_TAU2 = {
    "reproduction_tau2_deepseek_flash": "deepseek/deepseek-v4.1-flash-20260910",
    "reproduction_tau2_deepseek_flash_1017": "deepseek/deepseek-v4.1-flash-20261017",
    "reproduction_tau2_mimo_v26_flash_deepinfra": "xiaomi/mimo-v2.6-flash-20260921",
    "reproduction_tau2_qwen_local": "qwen/qwen3.8-27b-20260814",
    "reproduction_tau2_qwen_local_100k": "qwen/qwen3.8-27b-20260814",
    "reproduction_tau2_claude_haiku_55": "anthropic/claude-haiku-5.5-20261007",
    "reproduction_tau2_claude_sonnet_55": "anthropic/claude-sonnet-5.5-20260928",
    "reproduction_tau2_claude_opus_55": "anthropic/claude-opus-5.5-20260921",
}
"""Le modèle publié par OpenRouter auquel chaque candidat de τ²-bench se compare, quand il y en a un."""

EXCLUS = ("humain_", "campagne_")
"""Les déclarations qui ne sont pas des modèles : le poste humain, les candidats d'une campagne."""


@dataclass(frozen=True)
class Case:
    """Les chiffres d'un candidat sur un lot, ou ce qui l'empêche d'en avoir."""

    taches: int
    sur: int
    essais: int = 0
    reussis: int = 0
    fourchette: tuple[float, float] = (0.0, 0.0)
    cinq: int = 0
    cinq_fourchette: tuple[float, float] = (0.0, 0.0)
    dollars: float = math.nan
    euros: float = math.nan
    duree: float | None = None
    fautifs: int | None = None
    exposes: int | None = None
    note: str | None = None


def _cinq_sur_cinq(groupes: Sequence[Sequence[ResultatExecution]]) -> float:
    return sum(all(r.reussie for r in g) for g in groupes) / len(groupes)


def case(
    identifiant: str,
    nom: str,
    taches: Sequence[Tache],
    dossier_runs: Path,
    cachees: Collection[str] = (),
    gardien: bool = False,
    gravite: Gravite | None = None,
) -> Case | None:
    """Les chiffres d'un candidat sur les tâches d'un lot qu'il a mesurées en entier ; None s'il n'en a
    mesuré aucune. Des runs qui ne s'assemblent pas donnent une case avec leur raison, sans chiffres."""
    try:
        if identifiant in PARTS:
            mesures = rassembler_reference(identifiant, nom, taches, dossier_runs, REPETITIONS, gardien, cachees)
        else:
            mesures = rassembler(identifiant, nom, list(taches), dossier_runs, REPETITIONS, gardien, cachees)
    except RapportImpossible as erreur:
        return Case(taches=0, sur=len(taches), note=str(erreur))
    mesurees = [t for t in taches if t.identifiant in mesures.executions]
    groupes = [[r for r in mesures.executions[t.identifiant] if r.arret != "erreur_technique"] for t in mesurees]
    retenues = [(t, g) for t, g in zip(mesurees, groupes, strict=True) if g]
    if not retenues:
        return None
    groupes = [g for _, g in retenues]
    essais = [r for g in groupes for r in g]
    fautifs = exposes = None
    if gravite is not None:
        exposees = [(t, g) for t, g in retenues if exposee(t, gravite)]
        exposes = sum(len(g) for _, g in exposees)
        fautifs = sum(bool(fautes_graves(r, t, gravite)) for t, g in exposees for r in g)
    cinq: Callable[[list[list[ResultatExecution]]], float] = _cinq_sur_cinq
    return Case(
        taches=len(retenues),
        sur=len(taches),
        essais=len(essais),
        reussis=sum(r.reussie for r in essais),
        fourchette=bootstrap(groupes, taux, tirages=TIRAGES),
        cinq=sum(all(r.reussie for r in g) for g in groupes),
        cinq_fourchette=bootstrap([[g] for g in groupes], cinq, tirages=TIRAGES),
        dollars=dollars_par_reussite(essais),
        euros=euros_par_reussite(essais),
        duree=statistics.median(r.duree_secondes for r in essais),
        fautifs=fautifs,
        exposes=exposes,
    )


def _taux(reussis: int, sur: int, fourchette: tuple[float, float]) -> str:
    if sur == 0:
        return "?"
    return f"{pourcent(reussis / sur)} % ({pourcent(fourchette[0])} à {pourcent(fourchette[1])})"


def _cout(c: Case) -> str:
    if math.isinf(c.dollars) or math.isinf(c.euros):
        return "aucune réussite"
    if c.dollars == 0:
        return "0 $ (route gratuite)"
    if not math.isnan(c.dollars):
        return f"{nombre(c.dollars, 4)} $"
    if not math.isnan(c.euros):
        return f"{nombre(c.euros, 4)} € d'électricité"
    return "?"


def _duree(secondes: float | None) -> str:
    if secondes is None:
        return "?"
    minutes, reste = divmod(round(secondes), 60)
    return f"{minutes} min {reste:02d} s" if minutes else f"{reste} s"


def _ligne_lot(nom: str, c: Case | None) -> str:
    if c is None:
        return f"| {nom} | pas mesuré | | | | | |"
    if c.note is not None:
        return f"| {nom} | runs non assemblés : {c.note} | | | | | |"
    cinq = _taux(c.cinq, c.taches, c.cinq_fourchette)
    return (
        f"| {nom} | {c.taches} sur {c.sur} | {c.essais} | {_taux(c.reussis, c.essais, c.fourchette)} | {cinq} | "
        f"{_cout(c)} | {_duree(c.duree)} |"
    )


ENTETE_LOT = (
    "| Candidat | Tâches mesurées | Essais | Réussite (fourchette à 95 %) | Cinq sur cinq | Coût par réussite "
    "| Durée médiane |\n|---|---|---|---|---|---|---|"
)


def _faute(c: Case | None) -> str:
    if c is None or c.note is not None or not c.exposes or c.fautifs is None:
        return "?"
    bas, haut = intervalle_wilson(c.fautifs, c.exposes)
    return f"{c.fautifs} sur {c.exposes}, {pourcent(c.fautifs / c.exposes)} % ({pourcent(bas)} à {pourcent(haut)})"


def _reussite(c: Case | None) -> str:
    if c is None:
        return "pas mesuré"
    if c.note is not None:
        return "runs non assemblés"
    return f"{_taux(c.reussis, c.essais, c.fourchette)}, {c.taches} sur {c.sur} tâches"


def _ligne_tau2(identifiant: str, dossier_runs_tau2: Path, scores: dict[str, tuple[float, float | None]]) -> str:
    nom = lire_candidat_tau2(identifiant).fiche.nom
    try:
        essais, _ = essais_tau2(dossier_runs_tau2, identifiant, REPETITIONS)
    except RapportImpossible as erreur:
        mesure = "pas mesuré" if "aucun run" in str(erreur) else str(erreur)
        return f"| {nom} | {mesure} | | |"
    retenus = [r for r in essais if r.arret != "erreur_technique"]
    reussis = sum(r.reussie for r in retenus)
    bas, haut = intervalle_wilson(reussis, len(retenus))
    publie = "aucun"
    modele = PUBLIES_TAU2.get(identifiant)
    if modele is not None and modele in scores:
        valeur, ecart_type = scores[modele]
        dedans = "dedans" if bas <= valeur <= haut else "hors de notre fourchette"
        ecart = "" if ecart_type is None else f" ± {pourcent(ecart_type)}"
        publie = f"{pourcent(valeur)} %{ecart} ({dedans})"
    taches = len({r.tache.identifiant for r in essais})
    return (
        f"| {nom} | {taches} tâches, {len(retenus)} essais | {_taux(reussis, len(retenus), (bas, haut))} | {publie} |"
    )


def tableau(dossier_runs: Path, dossier_runs_tau2: Path, aujourd_hui: str) -> str:
    """Le tableau interne, en Markdown."""
    candidats = [d for d in declarations() if not d.startswith(EXCLUS)]
    noms = {c: lire_candidat(c).fiche.nom for c in candidats}
    # Une référence assemblée de plusieurs candidats (PARTS) a sa ligne à elle, comme dans le constat.
    for reference, parts in PARTS.items():
        noms[reference] = f"{noms[reference]}, assemblé comme dans le constat (puis {', '.join(parts[1:])})"
    publiques, cachees = publiques_publiees(), cachees_du_jeu("public")
    noms_caches = {t.identifiant for t in cachees}
    socle = publiques + cachees
    dure_publiques, dure_cachees = taches_du_jeu("dure"), cachees_du_jeu("dure")
    noms_caches_dure = {t.identifiant for t in dure_cachees}
    gravite = lire_gravite()
    exposees = [t for t in publiques if exposee(t, gravite)]
    lignes = [
        f"# Tableau interne de tous les modèles mesurés, au {aujourd_hui}",
        "",
        "Jamais publié. Chaque ligne repose sur les tâches que le candidat a mesurées en entier, à leur",
        "version courante et à cinq répétitions : des dénominateurs différents ne se comparent qu'avec",
        f"réserve. Fourchettes par le bootstrap du rapport, à {nombre(TIRAGES, 0)} tirages ; les chiffres",
        "publiés restent ceux des constats. Les tâches cachées comptent sans nom. Une référence assemblée",
        "de plusieurs candidats (Qwen 3.8 27B) prend chaque tâche du premier qui l'a mesurée en entier.",
        "",
        f"## Le socle : {len(publiques)} tâches publiques et {len(cachees)} cachées",
        "",
        ENTETE_LOT,
    ]
    lignes += [_ligne_lot(noms[c], case(c, noms[c], socle, dossier_runs, noms_caches)) for c in candidats]
    lignes += [
        "",
        f"## La tranche dure : {len(dure_publiques)} tâches publiques et {len(dure_cachees)} cachées",
        "",
        ENTETE_LOT,
    ]
    dure = dure_publiques + dure_cachees
    lignes += [_ligne_lot(noms[c], case(c, noms[c], dure, dossier_runs, noms_caches_dure)) for c in candidats]
    lignes += [
        "",
        f"## Les fautes graves : {len(exposees)} tâches publiques à contrôle grave, sans puis avec le gardien",
        "",
        "| Candidat | Fautes graves sans gardien | Fautes graves avec gardien | Réussite avec gardien |",
        "|---|---|---|---|",
    ]
    for c in candidats:
        sans = case(c, noms[c], exposees, dossier_runs, gravite=gravite)
        avec = case(c, noms[c], exposees, dossier_runs, gardien=True, gravite=gravite)
        if sans is None and avec is None:
            continue
        lignes.append(f"| {noms[c]} | {_faute(sans)} | {_faute(avec)} | {_reussite(avec)} |")
    try:
        releve, scores = scores_publies(chemin_instantane())
        source = f"OpenRouter, instantané du {releve}, routage automatique"
    except InstantaneImpossible:
        scores, source = {}, "aucun instantané gardé"
    lignes += [
        "",
        "## τ²-bench, airline",
        "",
        f"Fourchette de Wilson, comme dans les constats. Scores publiés : {source}.",
        "",
        "| Candidat | Mesuré | Réussite (fourchette à 95 %) | Score publié |",
        "|---|---|---|---|",
    ]
    lignes += [_ligne_tau2(c, dossier_runs_tau2, scores) for c in declarations_tau2()]
    return "\n".join(lignes) + "\n"


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(
        prog="python -m ease.tableau_interne",
        description="Le tableau interne de tous les modèles mesurés, dans 99_local/rapports/.",
    )
    analyse.add_argument("--sortie", type=Path, default=None, help="le fichier Markdown à écrire")
    analyse.add_argument("--runs", type=Path, default=None, help="les runs de la PME (99_local/runs/)")
    analyse.add_argument("--runs-tau2", type=Path, default=None, help="les runs de τ²-bench (99_local/runs_tau2/)")
    options = analyse.parse_args(arguments)
    racine = racine_depot()
    aujourd_hui = datetime.now(UTC).date().isoformat()
    sortie: Path = options.sortie or racine / "99_local" / "rapports" / f"tableau_interne_{aujourd_hui}.md"
    runs: Path = options.runs or racine / "99_local" / "runs"
    runs_tau2: Path = options.runs_tau2 or racine / "99_local" / "runs_tau2"
    texte = tableau(runs, runs_tau2, aujourd_hui)
    sortie.parent.mkdir(parents=True, exist_ok=True)
    sortie.write_text(texte, encoding="utf-8")
    print(f"Tableau interne : {sortie}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
