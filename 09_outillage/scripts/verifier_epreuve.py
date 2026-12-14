"""Vérifie une épreuve tout juste écrite, dans son dossier de brouillon, avant toute relecture.

    uv run python 09_outillage/scripts/verifier_epreuve.py 99_local/brouillons/epreuves/beno_chaudiere
    uv run python 09_outillage/scripts/verifier_epreuve.py 99_local/brouillons/epreuves/beno_chaudiere --temoins

Sans option : le contrat et les règles du moteur (ease.epreuves.lire_epreuve), les parcours des
témoins (temoins.yaml, ease.temoins_epreuves), la présence de chaque complément que l'épreuve
nomme, dans complements/ du brouillon, et aucun numéro créé par l'agent nommé dans l'épreuve
(ease.numeros_agent). Avec --temoins : les cinq témoins joués sur la vraie PME,
les compléments pris dans le brouillon, sans le copier ailleurs ; chacun doit faire ce que dit son
parcours, et ensemble ils doivent prendre chaque cas d'arrivée. Aucun modèle n'est appelé ; comme
make temoins, à ne pas lancer pendant qu'un modèle tourne sous Strata. Les runs des témoins vont
dans un dossier temporaire, effacé à la fin : seul le compte rendu s'affiche.

Codes de sortie : 0 rien à redire, 1 des écarts, 2 l'épreuve ne se lit pas.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from ease.chargement import ContratInvalide
from ease.epreuves import EpreuveChargee, lire_epreuve
from ease.numeros_agent import ecarts_numeros, noms_des_complements
from ease.pme import PARTIES, EnvironnementPME, dossier_version
from ease.temoins_epreuves import TerrainEpreuves, lire_temoins_epreuve, passer_temoins_epreuves

COMPLEMENTS = "complements"


def _groupes(epreuve: EpreuveChargee) -> str:
    groupes = sum(len(s.groupes) for s in epreuve.sequences if s.cas)
    sequences = sum(1 for s in epreuve.sequences if s.cas)
    return "" if groupes <= sequences else f" en {groupes} groupes"


def ecarts_complements(dossier: Path, epreuve: EpreuveChargee) -> list[str]:
    """Chaque complément nommé a son dossier dans complements/, aux seules parties d'un état."""
    ecarts: list[str] = []
    for nom in noms_des_complements(epreuve):
        ici = dossier / COMPLEMENTS / nom
        if not ici.is_dir():
            ecarts.append(f"complément manquant : {COMPLEMENTS}/{nom}/")
            continue
        inconnues = sorted(p.name for p in ici.iterdir() if p.name not in {*PARTIES, "README.md"})
        if inconnues:
            ecarts.append(f"{COMPLEMENTS}/{nom} : entrées inconnues {', '.join(inconnues)}")
    return ecarts


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    analyse.add_argument("dossier", type=Path, help="le dossier de l'épreuve, epreuve.yaml compris")
    analyse.add_argument("--temoins", action="store_true", help="joue aussi les témoins sur la vraie PME")
    analyse.add_argument("--repetitions", type=int, default=2, help="essais par témoin, nombre pair (2)")
    options = analyse.parse_args(arguments)
    dossier: Path = options.dossier.resolve()
    try:
        epreuve = lire_epreuve(dossier)
        gestes = lire_temoins_epreuve(dossier, epreuve)
    except (ContratInvalide, ValueError, FileNotFoundError) as erreur:
        print(f"L'épreuve ne se lit pas :\n{erreur}", file=sys.stderr)
        return 2
    ecarts = ecarts_complements(dossier, epreuve)
    etat = dossier_version(epreuve.etat_initial, epreuve.societe)
    ecarts += ecarts_numeros(dossier, epreuve, etat, dossier / COMPLEMENTS)
    print(
        f"{epreuve.identifiant} : {len(epreuve.sequences)} séquences, "
        f"{sum(len(s.cas) for s in epreuve.sequences)} cas d'arrivée"
        f"{_groupes(epreuve)}, "
        f"{len(gestes.rattrapages)} rattrapage(s), plafond {epreuve.plafond_dollars:.2f} $".replace(".", ",")
    )
    if options.temoins and not ecarts:
        with tempfile.TemporaryDirectory(prefix="verifier_epreuve_") as temporaire:
            racine = Path(temporaire)
            terrain = TerrainEpreuves(
                f"brouillon_{epreuve.identifiant}",
                [epreuve],
                lambda: EnvironnementPME(
                    epreuve.etat_initial, racine / "pme", societe=epreuve.societe, complements=dossier / COMPLEMENTS
                ),
                {epreuve.identifiant: gestes},
            )
            passages, non_couverts = passer_temoins_epreuves(terrain, racine / "runs", options.repetitions)
        for passage in passages:
            print(f"  {passage.temoin.identifiant} : {passage.taux * 100:.0f} % des essais réussis")
            ecarts += list(passage.ecarts)
        ecarts += non_couverts
    for ecart in ecarts:
        print(f"  écart : {ecart}")
    print("Rien à redire." if not ecarts else f"{len(ecarts)} écart(s).")
    return 1 if ecarts else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
