"""Vérifie que make qwen4 servira Qwen4-35B-A3B comme le dit sa fiche officielle
(02_ease/src/ease/moteurs/llamacpp_qwen4_35b.md) : le commit de llama.cpp et les fichiers du modèle,
comparés à 02_ease/src/ease/moteurs/llamacpp_qwen4_35b.json. Lancé par servir_qwen4.sh.

    python3 09_outillage/scripts/verifier_qwen4.py --modele <dossier> --serveur <llama-server> [--empreintes]

Les poids (30 Gio) se comparent par leur taille ; leur contenu ne se recalcule qu'avec --empreintes,
quelques minutes. Bibliothèque standard seule.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, cast

RACINE = Path(__file__).resolve().parents[2]
REFERENCE = RACINE / "02_ease" / "src" / "ease" / "moteurs" / "llamacpp_qwen4_35b.json"


def commit_du_serveur(serveur: Path) -> str | None:
    """Le commit que dit llama-server --version, abrégé."""
    sortie = subprocess.run([str(serveur), "--version"], capture_output=True, text=True, check=False)
    trouve = re.search(r"commit ([0-9a-f]{7,40})", sortie.stdout + sortie.stderr)
    return trouve.group(1) if trouve else None


def ecarts_moteur(attendu: str, annonce: str | None) -> list[str]:
    if annonce is not None and attendu.startswith(annonce):
        return []
    return [f"llama.cpp au commit {annonce or '?'} (fiche : {attendu[:7]})"]


def _sha256(chemin: Path) -> str:
    h = hashlib.sha256()
    with chemin.open("rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


def ecarts_modele(attendu: dict[str, Any], dossier: Path, empreintes: bool = False) -> list[str]:
    """Ce qui, dans le dossier du modèle, diffère de la fiche."""
    ecarts: list[str] = []
    for nom, fiche in cast(dict[str, dict[str, Any]], attendu["fichiers"]).items():
        chemin = dossier / nom
        if not chemin.is_file():
            ecarts.append(f"{nom} absent")
        elif chemin.stat().st_size != fiche["octets"]:
            ecarts.append(f"{nom} : {chemin.stat().st_size} octets, la fiche en dit {fiche['octets']}")
        elif empreintes and _sha256(chemin) != fiche["sha256"]:
            ecarts.append(f"{nom} : contenu modifié")
    return ecarts


def main(arguments: list[str] | None = None) -> int:
    lecteur = argparse.ArgumentParser(description="Qwen4-35B-A3B sous llama.cpp, comparé à sa fiche.")
    lecteur.add_argument("--modele", type=Path, required=True)
    lecteur.add_argument("--serveur", type=Path, required=True)
    lecteur.add_argument("--empreintes", action="store_true", help="recalcule aussi les poids")
    args = lecteur.parse_args(arguments)
    try:
        reference = cast(dict[str, Any], json.loads(REFERENCE.read_text(encoding="utf-8")))
        differents = ecarts_moteur(reference["moteur"]["commit"], commit_du_serveur(args.serveur))
        differents += ecarts_modele(reference["modele"], args.modele, args.empreintes)
    except (OSError, ValueError) as erreur:
        differents = [str(erreur)]
    if differents:
        fiche = "02_ease/src/ease/moteurs/llamacpp_qwen4_35b.md"
        print(f"REFUS : diffère de sa fiche : {' ; '.join(differents)}. Fiche : {fiche}.", file=sys.stderr)
        return 6
    poids = "poids recalculés" if args.empreintes else "poids comparés par leur taille"
    print(f"llama.cpp et Qwen4-35B-A3B : conformes à la fiche ({poids}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
