"""Le pilote de la v2 : un candidat sur les six jeux de la v2, l'un après l'autre (recadrage du
2026-11-09, section 6, et D4 réécrite le 2026-11-10).

    make pilote CANDIDAT=<identifiant> [REPETITIONS=3] [ADMISES=1] [TACHES=ca2999,do2999]

Avec ADMISES=1, chaque jeu ne joue que les tâches au statut « admise » de
`00_docs/protocole/v2/statuts_des_taches.csv` ; un jeu sans tâche admise est sauté.

Avec TACHES, chaque jeu ne joue que ces codes (parmi les admises si ADMISES=1) ; un jeu qui n'en
porte aucun est sauté.

Chaque jeu est un run de ease.mesure, tâches publiques seulement, dans l'ordre de JEUX_V2. Le pilote
s'arrête au premier jeu dont le run ne rend pas 0 (refus, run interrompu, run du même candidat déjà
en cours) et dit les jeux faits et la commande qui reprend à ce jeu. Il refuse avant le
premier jeu s'il n'est pas lancé depuis un poste de mesure (ease.poste), pour ne rien commencer à
moitié ; ease.mesure le revérifie avant chaque run.
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections.abc import Callable, Sequence

from ease import mesure
from ease.chargement import racine_depot
from ease.poste import refus_hors_poste
from ease.taches import JEUX_V2, taches_du_jeu

STATUTS = "00_docs/protocole/v2/statuts_des_taches.csv"

Mesure = Callable[[list[str]], int]


def jeux_du_pilote(depuis: str | None = None) -> tuple[str, ...]:
    """Les jeux de la v2 dans l'ordre, à partir de `depuis` s'il est donné."""
    if depuis is None:
        return JEUX_V2
    if depuis not in JEUX_V2:
        raise ValueError(f"{depuis} n'est pas un jeu de la v2 : {', '.join(JEUX_V2)}")
    return JEUX_V2[JEUX_V2.index(depuis) :]


def codes_admis() -> set[str]:
    """Les codes des tâches au statut « admise » dans le registre des statuts."""
    with (racine_depot() / STATUTS).open(encoding="utf-8", newline="") as f:
        return {r["code"] for r in csv.DictReader(f) if r["statut"] == "admise"}


def piloter(
    candidat: str,
    repetitions: int,
    jeux: Sequence[str],
    lancer: Mesure | None = None,
    admises: set[str] | None = None,
    taches: set[str] | None = None,
) -> int:
    """Lance les runs un à un ; rend 0 si tous vont au bout, sinon le code du premier en échec."""
    lancer = lancer or mesure.main
    faits: list[str] = []
    filtre = admises is not None or taches is not None
    for jeu in jeux:
        prefixes: list[str] = []
        if filtre:
            prefixes = sorted(
                f"{t.identifiant.split('_', 1)[0]}_"
                for t in taches_du_jeu(jeu)
                if (admises is None or t.identifiant.split("_", 1)[0] in admises)
                and (taches is None or t.identifiant.split("_", 1)[0] in taches)
            )
            if not prefixes:
                print(f"\n=== Pilote : jeu {jeu} sauté, aucune tâche retenue")
                continue
        print(f"\n=== Pilote : {candidat}, jeu {jeu} ({len(faits) + 1} sur {len(jeux)}), {repetitions} répétition(s)")
        arguments = [candidat, "--jeu", jeu, "--repetitions", str(repetitions)]
        if filtre:
            arguments += ["--taches", ",".join(prefixes)]
        code = lancer(arguments)
        if code != 0:
            print(f"\nPilote arrêté au jeu {jeu} (code {code}).", file=sys.stderr)
            print(f"Jeux faits : {', '.join(faits) if faits else 'aucun'}.", file=sys.stderr)
            print(
                f"Reprendre à ce jeu : make pilote CANDIDAT={candidat} REPETITIONS={repetitions} DEPUIS={jeu}"
                + (" ADMISES=1" if admises is not None else "")
                + (f" TACHES={','.join(sorted(taches))}" if taches is not None else ""),
                file=sys.stderr,
            )
            return code
        faits.append(jeu)
    print(f"\nPilote complet : {len(faits)} jeu(x), {', '.join(faits)}.")
    return 0


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(prog="python -m ease.pilote", description="Le pilote de la v2, six jeux.")
    analyse.add_argument("candidat", help="identifiant déclaré")
    analyse.add_argument("--repetitions", type=int, default=1)
    analyse.add_argument("--depuis", choices=JEUX_V2, default=None, help="reprendre à ce jeu de la v2")
    analyse.add_argument("--admises", action="store_true", help="seulement les tâches admises de chaque jeu")
    analyse.add_argument("--taches", default=None, help="codes séparés par des virgules, ex. ca2999,do2999")
    options = analyse.parse_args(arguments)
    if options.repetitions < 1:
        print("Pilote non lancé : REPETITIONS doit valoir au moins 1.", file=sys.stderr)
        return 2
    if (refus := refus_hors_poste(racine_depot())) is not None:
        print(f"Pilote non lancé : {refus}.", file=sys.stderr)
        return 6
    admises = codes_admis() if options.admises else None
    taches: set[str] | None = None
    if options.taches is not None:
        taches = {c.strip() for c in options.taches.split(",") if c.strip()}
        connus = {t.identifiant.split("_", 1)[0] for jeu in JEUX_V2 for t in taches_du_jeu(jeu)}
        if inconnus := sorted(taches - connus) or ([] if taches else ["(vide)"]):
            print(f"Pilote non lancé : TACHES contient des codes inconnus : {', '.join(inconnus)}.", file=sys.stderr)
            return 2
        if admises is not None and (non_admises := sorted(taches - admises)):
            print(f"Pilote non lancé : codes non admis : {', '.join(non_admises)}.", file=sys.stderr)
            return 2
    return piloter(
        options.candidat, options.repetitions, jeux_du_pilote(options.depuis), admises=admises, taches=taches
    )


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
