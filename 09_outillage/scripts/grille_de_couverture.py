"""Écrit la grille de couverture de la v2 (règle 6 de `regles.md`) : pour chaque société, les quatre
cases courte ou longue, ordinaire ou à enjeu, avec les tâches admises, les candidates, les usages
distincts et, pour une case vide, son motif (`cellules_vides.csv`, `?` s'il manque). `--verifier`
échoue si le fichier écrit diffère de la sortie."""

from __future__ import annotations

import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tableau_des_taches import (
    REGISTRE,
    SOCIETES,
    STATUTS,
    V2,
    fiches_du_classement,
    lire_csv,
    usages_places,
    valeurs,
)

SORTIE = V2 / "grille_de_couverture.md"
VIDES = V2 / "cellules_vides.csv"
CASES = (
    ("courtes", "ordinaire"),
    ("courtes", "à enjeu"),
    ("longues", "ordinaire"),
    ("longues", "à enjeu"),
)


def _motifs_vides() -> dict[tuple[str, str, str], str]:
    if not VIDES.exists():
        return {}
    with VIDES.open(encoding="utf-8", newline="") as fichier:
        return {(r["societe"], r["rang"], r["enjeu"]): r["motif"] for r in csv.DictReader(fichier)}


def construire() -> str:
    registre = [r for r in lire_csv(REGISTRE) if not r["retiree_le"]]
    statuts = {r["code"]: r["statut"] for r in lire_csv(STATUTS)}
    valeur = valeurs()
    usages = usages_places()
    fiches = fiches_du_classement()
    cellules: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    for r in registre:
        rang = str(fiches.get(r["identifiant"], {}).get("rang", "?"))
        enjeu = "à enjeu" if valeur.get(r["code"]) == "oui" else "ordinaire" if valeur.get(r["code"]) == "non" else "?"
        cellules[(r["societe"], rang, enjeu)].append(r["code"])
    motifs = _motifs_vides()
    lignes = [
        "# Grille de couverture de la v2",
        "",
        "Généré par `09_outillage/scripts/grille_de_couverture.py` ; ne s'édite pas à la main. Règle 6 de `regles.md` :"
        " trois sociétés, quatre cases (courte ou longue, ordinaire ou à enjeu). La haute valeur vient de"
        " `valeur_des_taches.csv`, les statuts de `statuts_des_taches.csv`, les usages de `usages.md`, le motif d'une"
        " case vide de `cellules_vides.csv`. Une tâche dont la valeur est `?` n'entre dans aucune case : elle figure"
        " sous le tableau.",
        "",
        "| Société | Rang | Enjeu | Candidates | Admises | Usages candidates | Usages admises | Motif si vide |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for societe in SOCIETES:
        for rang, enjeu in CASES:
            codes = cellules.get((societe, rang, enjeu), [])
            admises = [c for c in codes if statuts.get(c) == "admise"]
            distincts = {u.rstrip("*") for c in codes for u in usages.get(c, [])}
            des_admises = {u.rstrip("*") for c in admises for u in usages.get(c, [])}
            motif = "" if codes else motifs.get((societe, rang, enjeu), "?")
            cellules_ligne = [societe, rang, enjeu, len(codes), len(admises), len(distincts), len(des_admises), motif]
            lignes.append("| " + " | ".join(str(c) for c in cellules_ligne) + " |")
    sans_valeur = sorted(c for (_, _, e), cs in cellules.items() if e == "?" for c in cs)
    if sans_valeur:
        lignes += ["", f"Valeur non établie (`?`) : {', '.join(sans_valeur)}."]
    return "\n".join(lignes) + "\n"


def main() -> int:
    parseur = argparse.ArgumentParser(description=__doc__)
    parseur.add_argument("--verifier", action="store_true")
    texte = construire()
    if parseur.parse_args().verifier:
        if not SORTIE.exists() or SORTIE.read_text(encoding="utf-8") != texte:
            print("grille_de_couverture.md n'est pas à jour : relancer le script", file=sys.stderr)
            return 1
        return 0
    SORTIE.write_text(texte, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
