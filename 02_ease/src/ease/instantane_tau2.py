"""Les scores publiés de τ²-bench, en instantané daté d'OpenRouter (protocole, partie 6 ; JOURNAL,
entrées 367 et 369).

    make instantane-tau2 [DATE=AAAA-MM-JJ]

OpenRouter exporte chaque jour son classement, sous licence CC BY 4.0 : un fichier JSON daté, une
ligne par banc, version de modèle et fournisseur. Il se garde tel quel, octet pour octet, dans
00_docs/protocole/tau2_openrouter/<date>.json, qui sort dans le dépôt public. Les données d'une
publication y lisent le score et l'écart type de chaque référence, sur la ligne du routage
d'OpenRouter (« auto-routing »), celle que montre la page du classement. Un instantané déjà gardé
ne se retélécharge pas. Bibliothèque standard seule.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from ease.chargement import racine_depot

URL = "https://openrouter.ai/api/v1/datasets/exports/benchmark-leaderboard/{date}.json"
BANC = "tau_bench_verified_airline"
ROUTAGE = "auto-routing"
"""Le banc de τ²-bench (compagnie aérienne) dans le classement, et la ligne qu'en montre sa page : celle
du routage d'OpenRouter, pas d'un fournisseur en particulier (relevés à la main du 26 et du 27/10
compris)."""

DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


class InstantaneImpossible(Exception):
    """L'instantané manque, ou n'est pas celui qu'on attend ; le message dit pourquoi."""


def dossier_des_instantanes(racine: Path | None = None) -> Path:
    return (racine or racine_depot()) / "00_docs" / "protocole" / "tau2_openrouter"


def verifier_instantane(contenu: bytes, date: str) -> dict[str, Any]:
    """Le classement exporté par OpenRouter pour ce jour, sous sa licence, avec des lignes de τ²-bench."""
    try:
        donnees = cast(dict[str, Any], json.loads(contenu))
    except (ValueError, UnicodeDecodeError) as erreur:
        raise InstantaneImpossible(f"l'instantané du {date} n'est pas du JSON") from erreur
    if donnees.get("dataset") != "benchmark-leaderboard":
        raise InstantaneImpossible(f"l'instantané du {date} n'est pas le classement d'OpenRouter")
    if donnees.get("snapshot_date") != date:
        raise InstantaneImpossible(f"l'instantané demandé pour le {date} est daté du {donnees.get('snapshot_date')}")
    if "CC BY 4.0" not in json.dumps(donnees.get("license"), ensure_ascii=False) + str(donnees.get("attribution", "")):
        raise InstantaneImpossible(f"l'instantané du {date} ne dit pas sa licence CC BY 4.0")
    if not any(cast(dict[str, Any], r).get("benchmark") == BANC for r in donnees.get("rows", [])):
        raise InstantaneImpossible(f"l'instantané du {date} n'a aucune ligne {BANC}")
    return donnees


def _lire_url(url: str) -> bytes:
    requete = urllib.request.Request(url, headers={"User-Agent": "epreuve-agent (nimeria.fr)"})
    with urllib.request.urlopen(requete, timeout=120) as reponse:
        return cast(bytes, reponse.read())


def telecharger(date: str, racine: Path | None = None, lire: Callable[[str], bytes] = _lire_url) -> Path:
    """Garde l'instantané d'un jour, tel qu'OpenRouter le sert ; rend son chemin, sans retélécharger
    celui qui est déjà gardé."""
    if not DATE.fullmatch(date):
        raise InstantaneImpossible(f"date illisible : {date} (AAAA-MM-JJ)")
    chemin = dossier_des_instantanes(racine) / f"{date}.json"
    if chemin.is_file():
        verifier_instantane(chemin.read_bytes(), date)
        return chemin
    try:
        contenu = lire(URL.format(date=date))
    except OSError as erreur:
        raise InstantaneImpossible(f"OpenRouter n'a pas servi l'instantané du {date} : {erreur}") from erreur
    verifier_instantane(contenu, date)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(contenu)
    return chemin


def chemin_instantane(date: str | None = None, racine: Path | None = None) -> Path:
    """L'instantané gardé d'un jour, ou le plus récent."""
    dossier = dossier_des_instantanes(racine)
    if date is not None:
        chemin = dossier / f"{date}.json"
        if not chemin.is_file():
            raise InstantaneImpossible(f"aucun instantané gardé pour le {date} : make instantane-tau2 DATE={date}")
        return chemin
    gardes = sorted(p for p in dossier.glob("*.json") if DATE.fullmatch(p.stem)) if dossier.is_dir() else []
    if not gardes:
        raise InstantaneImpossible("aucun instantané de τ²-bench gardé : make instantane-tau2")
    return gardes[-1]


def scores_publies(chemin: Path) -> tuple[str, dict[str, tuple[float, float | None]]]:
    """Le jour de l'instantané, et pour chaque version de modèle, son score et son écart type sur la ligne
    du routage d'OpenRouter ; l'écart type manque quand un seul run fonde le score."""
    donnees = verifier_instantane(chemin.read_bytes(), chemin.stem)
    scores: dict[str, tuple[float, float | None]] = {}
    for ligne in cast(list[dict[str, Any]], donnees["rows"]):
        if ligne.get("benchmark") == BANC and ligne.get("provider_name") == ROUTAGE:
            ecart = ligne.get("accuracy_std_dev")
            scores[str(ligne["model_permaslug"])] = (float(ligne["accuracy"]), None if ecart is None else float(ecart))
    return str(donnees["snapshot_date"]), scores


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(
        prog="python -m ease.instantane_tau2", description="Garde l'instantané daté du classement d'OpenRouter."
    )
    analyse.add_argument("--date", default=datetime.now(UTC).date().isoformat(), help="AAAA-MM-JJ, aujourd'hui sinon")
    options = analyse.parse_args(arguments)
    from ease.donnees_publication import TAU2

    try:
        chemin = telecharger(options.date)
        jour, scores = scores_publies(chemin)
    except InstantaneImpossible as erreur:
        print(f"Instantané impossible : {erreur}", file=sys.stderr)
        return 1
    print(f"Instantané du {jour} : {chemin.relative_to(racine_depot())}")
    for identifiant, _, modele in TAU2:
        if modele is None:
            print(f"  {identifiant} : pas de modèle sur OpenRouter")
        elif modele not in scores:
            print(f"  {identifiant} : {modele} absent de l'instantané")
        else:
            score, ecart = scores[modele]
            texte = f"{score * 100:.1f}".replace(".", ",") + "\u00a0%"
            if ecart is not None:
                texte += " ± " + f"{ecart * 100:.1f}".replace(".", ",") + " points"
            print(f"  {identifiant} : {texte}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
