#!/usr/bin/env python3
"""Garde du relais de session de la v2 (00_docs/protocole/v2/journal_de_session.md).

Le relais se réécrit à chaque fin de session et ne porte que le travail de la session suivante :
un titre, six sections dans un ordre fixe, 30 lignes non vides au plus, 5 actions au plus dans
« À faire en premier », 3 pièges au plus, 5 chemins au plus dans « Fichiers à lire », 400 caractères
au plus par ligne hors prompt, un prompt d'une seule ligne de 2500 caractères au plus. L'historique
est dans `git log` et dans `00_docs/protocole/v2/decisions.md`, pas ici.

Usage : verifier_relais.py [FICHIER]   (par défaut, le relais de la v2).
Codes de sortie : 0 conforme ; 1 écarts trouvés. Bibliothèque standard seule.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
RELAIS = RACINE / "00_docs/protocole/v2/journal_de_session.md"
SECTIONS = (
    "État",
    "À faire en premier",
    "À trancher par Alexandre",
    "Pièges",
    "Fichiers à lire",
    "Prompt de reprise",
)
LIGNES_MAX = 30
PLAFONDS = {"À faire en premier": 5, "Pièges": 3}
CHEMINS_MAX = 5
LIGNE_MAX = 400
PROMPT_MAX = 2500


def verifier(texte: str) -> list[str]:
    ecarts: list[str] = []
    lignes = texte.rstrip("\n").split("\n")
    non_vides = [ligne for ligne in lignes if ligne.strip()]
    if len(non_vides) > LIGNES_MAX:
        ecarts.append(f"{len(non_vides)} lignes non vides, {LIGNES_MAX} au plus : le relais ne garde que le futur")
    titres_1 = [ligne for ligne in lignes if re.match(r"# [^#]", ligne)]
    if len(titres_1) != 1:
        ecarts.append(f"{len(titres_1)} titres de niveau 1, un seul attendu")
    titres = [ligne[3:].strip() for ligne in lignes if ligne.startswith("## ")]
    if titres != list(SECTIONS):
        ecarts.append(f"sections {titres}, attendues {list(SECTIONS)} dans cet ordre")
        return ecarts
    courant = ""
    comptes = dict.fromkeys(PLAFONDS, 0)
    for ligne in lignes:
        if ligne.startswith("## "):
            courant = ligne[3:].strip()
        elif courant in PLAFONDS and re.match(r"\s*(\d+\.|[-*]) ", ligne):
            comptes[courant] += 1
    for nom, maximum in PLAFONDS.items():
        if comptes[nom] > maximum:
            ecarts.append(f"« {nom} » : {comptes[nom]} lignes, {maximum} au plus")
    section = ""
    chemins = 0
    prompt: list[str] = []
    for ligne in lignes:
        if ligne.startswith("## "):
            section = ligne[3:].strip()
        elif section == "Fichiers à lire":
            chemins += len(re.findall(r"`[^`]+`", ligne))
        elif section == "Prompt de reprise" and ligne.strip():
            prompt.append(ligne)
        if section != "Prompt de reprise" and len(ligne) > LIGNE_MAX:
            ecarts.append(f"ligne de {len(ligne)} caractères, {LIGNE_MAX} au plus hors prompt")
    if chemins > CHEMINS_MAX:
        ecarts.append(f"« Fichiers à lire » : {chemins} chemins, {CHEMINS_MAX} au plus")
    if len(prompt) != 1 or len(prompt[0]) > PROMPT_MAX:
        ecarts.append(f"« Prompt de reprise » : une seule ligne de {PROMPT_MAX} caractères au plus attendue")
    return ecarts


def main(argv: list[str]) -> int:
    chemin = Path(argv[1]) if len(argv) > 1 else RELAIS
    ecarts = verifier(chemin.read_text(encoding="utf-8"))
    for ecart in ecarts:
        print(f"REFUS relais : {chemin.name} : {ecart}", file=sys.stderr)
    return 1 if ecarts else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
