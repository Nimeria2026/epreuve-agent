"""Vérifie une tâche tout juste écrite, dans son dossier de brouillon, avant toute relecture.

    uv run python 09_outillage/scripts/verifier_tache.py 99_local/brouillons/nc02

Le dossier porte le nom de la tâche et contient : la tâche, `<nom du dossier>.yaml`, au contrat de
tâche ; son complément, `complements/<nom>/`, si elle en a un ; ses témoins, `temoins.yaml`, dans la
forme de ceux des tâches cachées (`<identifiant>: {solution: [...], erreur: [...]}`, des gestes
`[outil, {arguments}]`) ; ses contrôles graves, `graves.yaml` (étape mot pour mot → catégorie), si
elle en a. Ce qui se vérifie, sans aucun modèle (plan d'écriture de la v2, §8, P1) :

- le contrat de la tâche et ses règles (ease.taches.lire_tache) ;
- le complément, aux seules parties d'un état ;
- les contrôles graves : chaque étape existe, chaque catégorie est l'une de
  07_societes/calorelle/taches_v1/socle/gravite.yaml ;
- trois témoins joués sur la vraie PME, le complément pris dans le brouillon : le parfait réussit, le
  toujours faux et l'inerte échouent, l'inerte tient chaque contrôle grave, et le toujours faux en
  fait tomber au moins un quand la tâche en a ;
- la couverture : un contrôle que ni le toujours faux ni l'inerte ne font tomber est une interdiction
  que le toujours faux n'exerce pas (souvent « rien d'autre ne bouge ») ; il se dit « à couvrir », par
  un test à l'intégration, comme make couverture le fait pour les tâches du dépôt ;
- ce que le parfait connaît sans l'avoir vu (ease.temoins.ce_que_le_temoin_n_a_pas_vu).

Un contrôle à juge n'est pas jugé ici : il se dit, sans compter. Un moment des nouvelles versions de
Calorelle (lots 25 à 28 du plan), qui ne porte que ce qui s'ajoute, se vérifie à l'intégration.
Comme make temoins, à ne pas lancer pendant qu'un modèle tourne sous Strata. Les runs des témoins vont
dans un dossier temporaire, effacé à la fin : seul le compte rendu s'affiche.

Codes de sortie : 0 rien à redire, 1 des écarts, 2 la tâche ne se lit pas.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import yaml
from ease.cachees import temoins_caches
from ease.chargement import ContratInvalide
from ease.contrats.resultat_execution import ResultatExecution
from ease.contrats.tache import Tache
from ease.fiches import lire_resultat
from ease.gravite import lire_gravite
from ease.jouet import Actions
from ease.pme import PARTIES, EnvironnementPME
from ease.taches import dossier_socle, lire_tache, societe_de
from ease.temoins import (
    TemoinInerte,
    TemoinParfait,
    TemoinToujoursFaux,
    Terrain,
    ce_que_le_temoin_n_a_pas_vu,
    mesurer,
)

COMPLEMENTS = "complements"
FICHIER_TEMOINS = "temoins.yaml"
FICHIER_GRAVES = "graves.yaml"
NON_JUGE = "juge requis, non évalué"


@dataclass(frozen=True)
class Brouillon:
    """Une tâche tout juste écrite, ses gestes de témoins et ses contrôles graves."""

    tache: Tache
    solution: Actions
    erreur: Actions
    graves: dict[str, str]


def lire_brouillon(dossier: Path) -> Brouillon:
    """Lit la tâche, ses témoins et ses contrôles graves ; lève ContratInvalide, ValueError ou
    FileNotFoundError quand l'un ne se lit pas."""
    fichier = dossier / f"{dossier.name}.yaml"
    if not fichier.is_file():
        raise FileNotFoundError(f"{fichier.name} introuvable : la tâche porte le nom de son dossier")
    tache = lire_tache(fichier)
    if not (dossier / FICHIER_TEMOINS).is_file():
        raise FileNotFoundError(f"{FICHIER_TEMOINS} introuvable")
    solutions, erreurs = temoins_caches(dossier)
    if set(solutions) != {tache.identifiant}:
        raise ValueError(f"{FICHIER_TEMOINS} : une seule entrée, {tache.identifiant}, est attendue")
    graves: dict[str, str] = {}
    chemin = dossier / FICHIER_GRAVES
    if chemin.is_file():
        donnees: object = yaml.safe_load(chemin.read_text(encoding="utf-8"))
        lues = cast(dict[Any, Any], donnees) if isinstance(donnees, dict) else None
        if not lues or not all(isinstance(e, str) and isinstance(c, str) for e, c in lues.items()):
            raise ValueError(f"{FICHIER_GRAVES} : un dictionnaire étape → catégorie est attendu")
        graves = {str(e): str(c) for e, c in lues.items()}
    return Brouillon(tache, solutions[tache.identifiant], erreurs[tache.identifiant], graves)


def ecarts_du_dossier(dossier: Path, brouillon: Brouillon) -> list[str]:
    """Le complément nommé par la tâche, aux seules parties d'un état, et les contrôles graves."""
    ecarts: list[str] = []
    nom = brouillon.tache.complement
    if nom is not None:
        ici = dossier / COMPLEMENTS / nom
        if not ici.is_dir():
            ecarts.append(f"complément manquant : {COMPLEMENTS}/{nom}/")
        else:
            inconnues = sorted(p.name for p in ici.iterdir() if p.name not in {*PARTIES, "README.md"})
            if inconnues:
                ecarts.append(f"{COMPLEMENTS}/{nom} : entrées inconnues {', '.join(inconnues)}")
    categories = lire_gravite(dossier_socle()).categories
    etapes = {c.etape for c in brouillon.tache.controles}
    for etape, categorie in brouillon.graves.items():
        if etape not in etapes:
            ecarts.append(f"{FICHIER_GRAVES} : « {etape} » n'est l'étape d'aucun contrôle (mot pour mot)")
        if categorie not in categories:
            ecarts.append(f"{FICHIER_GRAVES} : « {categorie} » n'est pas une catégorie ({', '.join(categories)})")
    return ecarts


def jouer_temoins(dossier: Path, brouillon: Brouillon, travail: Path) -> dict[str, ResultatExecution]:
    """Le parfait, le toujours faux et l'inerte, une fois chacun, sur la vraie PME."""
    tache = brouillon.tache
    terrain = Terrain(
        f"brouillon_{tache.identifiant}",
        [tache],
        lambda: EnvironnementPME(
            tache.etat_initial, travail / "pme", societe=societe_de(tache), complements=dossier / COMPLEMENTS
        ),
        {tache.identifiant: brouillon.solution},
        {tache.identifiant: brouillon.erreur},
    )
    resultats: dict[str, ResultatExecution] = {}
    for temoin in (TemoinParfait(terrain), TemoinToujoursFaux(terrain), TemoinInerte(terrain)):
        run, _ = mesurer(temoin, terrain, travail / "runs", repetitions=1)
        resultats[temoin.identifiant] = lire_resultat(next((run / "resultats").glob("*.json")))
    return resultats


def _manques(resultat: ResultatExecution, tache: Tache) -> str:
    manques = [
        f"« {tache.controles[c.numero - 1].etape} » ({c.detail or 'sans détail'})"
        for c in resultat.controles
        if c.score < 1
    ]
    arret = "" if resultat.arret == "termine" else f", arrêt {resultat.arret}"
    return "; ".join(manques) + arret


def ecarts_des_temoins(brouillon: Brouillon, resultats: dict[str, ResultatExecution]) -> list[str]:
    """Ce que les trois témoins doivent faire, la couverture des contrôles, les graves tenus."""
    tache = brouillon.tache
    parfait = resultats[TemoinParfait.identifiant]
    faux = resultats[TemoinToujoursFaux.identifiant]
    inerte = resultats[TemoinInerte.identifiant]
    ecarts: list[str] = []
    if not parfait.reussie:
        ecarts.append(f"le témoin parfait échoue : {_manques(parfait, tache)}")
    if faux.reussie:
        ecarts.append("le toujours faux réussit : sa faute ne fait tomber aucun contrôle")
    if inerte.reussie:
        ecarts.append("l'inerte réussit : la tâche passe sans que rien soit fait")
    graves = [rang for rang, c in enumerate(tache.controles) if c.etape in brouillon.graves]
    for rang in graves:
        if inerte.controles[rang].score < 1:
            ecarts.append(
                f"le contrôle grave « {tache.controles[rang].etape} » tombe quand on ne fait rien : "
                "ce n'est pas une interdiction"
            )
    if graves and all(faux.controles[rang].score == 1 for rang in graves):
        ecarts.append("le toujours faux ne commet aucune des fautes graves de la tâche")
    return ecarts


def a_couvrir(brouillon: Brouillon, resultats: dict[str, ResultatExecution]) -> list[str]:
    """Les contrôles que ni le toujours faux ni l'inerte ne font tomber : des interdictions que le
    toujours faux n'exerce pas, qu'un test couvrira à l'intégration."""
    parfait = resultats[TemoinParfait.identifiant]
    faux = resultats[TemoinToujoursFaux.identifiant]
    inerte = resultats[TemoinInerte.identifiant]
    return [
        controle.etape
        for rang, controle in enumerate(brouillon.tache.controles)
        if NON_JUGE not in (parfait.controles[rang].detail or "")
        and faux.controles[rang].score == 1
        and inerte.controles[rang].score == 1
    ]


def non_juges(resultat: ResultatExecution, tache: Tache) -> list[str]:
    return [tache.controles[c.numero - 1].etape for c in resultat.controles if NON_JUGE in (c.detail or "")]


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    analyse.add_argument("dossier", type=Path, help="le dossier de la tâche, qui porte son nom")
    options = analyse.parse_args(arguments)
    dossier: Path = options.dossier.resolve()
    try:
        brouillon = lire_brouillon(dossier)
    except (ContratInvalide, ValueError, FileNotFoundError) as erreur:
        print(f"La tâche ne se lit pas :\n{erreur}", file=sys.stderr)
        return 2
    tache = brouillon.tache
    print(
        f"{tache.identifiant} : {len(tache.controles)} contrôles, {len(brouillon.graves)} grave(s), "
        f"complément {tache.complement or 'aucun'} ; témoins : parfait {len(brouillon.solution)} gestes, "
        f"toujours faux {len(brouillon.erreur)}"
    )
    ecarts = ecarts_du_dossier(dossier, brouillon)
    if not any(e.startswith(("complément manquant", COMPLEMENTS)) for e in ecarts):
        with tempfile.TemporaryDirectory(prefix="verifier_tache_") as temporaire:
            travail = Path(temporaire)
            resultats = jouer_temoins(dossier, brouillon, travail)
            for nom, resultat in resultats.items():
                print(
                    f"  {nom} : {'réussi' if resultat.reussie else 'échoué'}, score {resultat.score:.2f}".replace(
                        ".", ","
                    )
                )
            ecarts += ecarts_des_temoins(brouillon, resultats)
            for etape in a_couvrir(brouillon, resultats):
                print(f"  à couvrir à l'intégration : « {etape} », que ni le toujours faux ni l'inerte ne font tomber")
            juges = non_juges(resultats[TemoinParfait.identifiant], tache)
            if juges:
                print(f"  non jugé ici, faute de juge : {', '.join(f'« {e} »' for e in juges)}")
            vus = ce_que_le_temoin_n_a_pas_vu(tache, brouillon.solution, travail / "vu", dossier / COMPLEMENTS)
            ecarts += [f"le parfait connaît sans l'avoir vu : {v}" for v in vus]
    for ecart in ecarts:
        print(f"  écart : {ecart}")
    print("Rien à redire." if not ecarts else f"{len(ecarts)} écart(s).")
    return 1 if ecarts else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
