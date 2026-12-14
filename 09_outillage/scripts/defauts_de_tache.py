"""Compte les tâches en défaut d'un pilote relu et les compare au seuil de D1 (`regles.md`, §5 et §6).

Entrée : le registre des verdicts d'une relecture, un CSV aux colonnes `tache`, `repetition`,
`relecteur_1`, `relecteur_2`, `verdict_final`, `decide_par`, `preuve`. Les verdicts sont l'un de
`defaut_de_tache`, `modele`, `juste`, `infrastructure`, `?`. Le verdict final est `defaut_de_tache`
quand les deux relecteurs le retiennent, `en_attente` quand un seul le retient, jusqu'à ce
qu'Alexandre le tranche (`decide_par` = `alexandre`) ; quand aucun ne le retient, il est le verdict
du premier relecteur. Une tâche est en défaut quand son verdict final est `defaut_de_tache`
sur au moins une exécution. D1 est tenu quand le nombre de tâches en défaut est strictement
inférieur à 10 % des tâches admises (`statuts_des_taches.csv`). Tant qu'un verdict final est
`en_attente` ou `?`, le compte est donné en fourchette et D1 reste indécis si le seuil tombe dans
la fourchette.

Lancement : `python3 09_outillage/scripts/defauts_de_tache.py <registre.csv> [--attendu 130]`.
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path

DEPOT = Path(__file__).resolve().parents[2]
STATUTS = DEPOT / "00_docs/protocole/v2/statuts_des_taches.csv"
VERDICTS = ("defaut_de_tache", "modele", "juste", "infrastructure", "?")
FINAUX = (*VERDICTS, "en_attente")
COLONNES = ("tache", "repetition", "relecteur_1", "relecteur_2", "verdict_final", "decide_par", "preuve")


def lire(chemin: Path) -> list[dict[str, str]]:
    with chemin.open(encoding="utf-8", newline="") as fichier:
        lecteur = csv.DictReader(fichier)
        if tuple(lecteur.fieldnames or ()) != COLONNES:
            sys.exit(f"colonnes attendues {COLONNES}, trouvées {lecteur.fieldnames}")
        return list(lecteur)


def verifier(lignes: list[dict[str, str]], admises: set[str]) -> list[str]:
    erreurs: list[str] = []
    vues: set[tuple[str, str]] = set()
    for ligne in lignes:
        cle = (ligne["tache"], ligne["repetition"])
        if cle in vues:
            erreurs.append(f"doublon {cle}")
        vues.add(cle)
        if ligne["tache"] not in admises:
            erreurs.append(f"{cle} : tâche non admise")
        for colonne in ("relecteur_1", "relecteur_2"):
            if ligne[colonne] not in VERDICTS:
                erreurs.append(f"{cle} : {colonne} = {ligne[colonne]!r}")
        if ligne["verdict_final"] not in FINAUX:
            erreurs.append(f"{cle} : verdict_final = {ligne['verdict_final']!r}")
        defauts = [ligne[c] == "defaut_de_tache" for c in ("relecteur_1", "relecteur_2")]
        if all(defauts):
            attendu = "defaut_de_tache"
        elif any(defauts):
            attendu = "en_attente"
        else:
            attendu = None  # aucun relecteur ne retient un défaut : le final n'est jamais un défaut
        if ligne["decide_par"] == "alexandre":
            continue
        if attendu is None:
            if ligne["verdict_final"] in ("defaut_de_tache", "en_attente"):
                erreurs.append(f"{cle} : défaut sans relecteur qui le retienne et sans décision d'Alexandre")
        elif ligne["verdict_final"] != attendu:
            erreurs.append(
                f"{cle} : verdict final {ligne['verdict_final']!r}, attendu {attendu!r} sans décision d'Alexandre"
            )
    return erreurs


def main() -> int:
    parseur = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parseur.add_argument("registre", type=Path)
    parseur.add_argument("--attendu", type=int, help="nombre d'échecs que le registre doit porter")
    args = parseur.parse_args()

    with STATUTS.open(encoding="utf-8", newline="") as fichier:
        admises = {r["code"] for r in csv.DictReader(fichier) if r["statut"] == "admise"}
    lignes = lire(args.registre)
    erreurs = verifier(lignes, admises)
    if args.attendu is not None and len(lignes) != args.attendu:
        erreurs.append(f"{len(lignes)} lignes, {args.attendu} attendues")
    if erreurs:
        print("\n".join(erreurs))
        return 2

    sures: dict[str, int] = defaultdict(int)
    possibles: dict[str, int] = defaultdict(int)
    for ligne in lignes:
        final = ligne["verdict_final"]
        if final == "defaut_de_tache":
            sures[ligne["tache"]] += 1
        elif final in ("en_attente", "?") and "defaut_de_tache" in (ligne["relecteur_1"], ligne["relecteur_2"]):
            possibles[ligne["tache"]] += 1
    seulement_possibles = sorted(set(possibles) - set(sures))
    n = len(admises)
    plafond = max(k for k in range(n + 1) if k * 10 < n)  # k / n < 10 %
    bas = len(sures)
    haut = bas + len(seulement_possibles)

    print(f"tâches admises : {n} ; seuil D1 : au plus {plafond} en défaut (moins de 10 %)")
    print(f"exécutions relues : {len(lignes)}")
    decomptes: defaultdict[str, int] = defaultdict(int)
    for ligne in lignes:
        decomptes[ligne["verdict_final"]] += 1
    print("verdicts finaux :", ", ".join(f"{k} {v}" for k, v in sorted(decomptes.items())))
    print(f"tâches en défaut (verdict final) : {bas} {sorted(sures)}")
    if seulement_possibles:
        print(f"tâches en défaut possibles (verdict en attente) : {len(seulement_possibles)} {seulement_possibles}")
    if haut <= plafond:
        conclusion = "D1 tenu"
    elif bas > plafond:
        conclusion = "D1 non tenu"
    else:
        conclusion = "D1 indécis : le seuil tombe dans la fourchette"
    print(f"fourchette : {bas} à {haut} ; {conclusion}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
