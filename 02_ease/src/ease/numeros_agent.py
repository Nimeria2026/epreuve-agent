"""Les numéros que l'agent crée, cherchés là où une épreuve ne doit pas les nommer.

Règle 2 de la commande de l'exemple de M. Beno (§5) : les contrôles d'une séquence, le bilan et les
textes que posent les arrivées ne nomment jamais un numéro que l'agent a créé, puisqu'une autre
branche de l'épreuve lui en aurait donné un autre. Un numéro est l'identifiant d'un objet : un devis
(DV-2026-013), une intervention (INT-2026-0040), une commande ou une facture de Négovelle
(CO-2026-0412), un courriel envoyé par l'agent (m-env-001). Celui qui n'est ni dans l'état de départ
ni l'identifiant d'un objet qu'un complément de l'épreuve pose ne peut venir que de l'agent, ou d'une
faute de frappe : ici, il se signale. Plan d'écriture de la v2, §8, P2 : la relecture de l'exemple
de M. Beno avait laissé passer ce défaut.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import cast

from ease.chargement import lire_donnees
from ease.epreuves import FICHIER_EPREUVE, EpreuveChargee

NUMERO = re.compile(r"\b(?:[A-Z]{2,5}-\d{4}-\d{2,5}|m-env-\d+)\b")
"""Un numéro d'objet, dans les formes des trois sociétés et de la messagerie."""

TEXTES = frozenset({".json", ".yaml", ".yml", ".md", ".txt", ".csv"})
CHAMPS_D_OBJET = ("numero", "identifiant")


def _textes(dossier: Path) -> Iterator[tuple[Path, str]]:
    for chemin in sorted(dossier.rglob("*")):
        if chemin.is_file() and chemin.suffix in TEXTES:
            yield chemin, chemin.read_text(encoding="utf-8", errors="replace")


def _chaines(valeur: object) -> Iterator[str]:
    if isinstance(valeur, str):
        yield valeur
    elif isinstance(valeur, dict):
        for sous in cast(dict[object, object], valeur).values():
            yield from _chaines(sous)
    elif isinstance(valeur, list):
        for sous in cast(list[object], valeur):
            yield from _chaines(sous)


def numeros_de_l_etat(etat: Path) -> set[str]:
    """Tous les numéros qui paraissent dans l'état de départ d'une société, où qu'ils soient."""
    return {numero for _, texte in _textes(etat) for numero in NUMERO.findall(texte)}


def numeros_poses(complement: Path) -> set[str]:
    """Les objets qu'un complément pose : un fichier qui porte un numéro pour nom
    (`INT-2026-0900.json`), ou un fichier JSON dont le champ `numero` ou `identifiant` en est un.
    Un numéro seulement cité dans un texte n'en fait pas un objet posé."""
    poses: set[str] = set()
    for chemin in sorted(complement.rglob("*")):
        if not chemin.is_file():
            continue
        if NUMERO.fullmatch(chemin.stem):
            poses.add(chemin.stem)
        if chemin.suffix != ".json":
            continue
        try:
            donnees: object = json.loads(chemin.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        if isinstance(donnees, dict):
            objet = cast(dict[str, object], donnees)
            for champ in CHAMPS_D_OBJET:
                valeur = objet.get(champ)
                if isinstance(valeur, str) and NUMERO.fullmatch(valeur):
                    poses.add(valeur)
    return poses


def noms_des_complements(epreuve: EpreuveChargee) -> list[str]:
    """Le complément de la première séquence et ceux que posent les arrivées."""
    premier = epreuve.sequences[0].tache.complement
    poses = {c.poser for s in epreuve.sequences for c in s.cas if c.poser is not None}
    return sorted({*poses, *([premier] if premier else [])})


def ecarts_numeros(dossier: Path, epreuve: EpreuveChargee, etat: Path, complements: Path) -> list[str]:
    """Chaque numéro nommé par l'épreuve (son fichier, ses séquences, son bilan, ses compléments)
    qui n'est ni dans l'état de départ ni l'identifiant d'un objet qu'un de ses compléments pose."""
    noms = [nom for nom in noms_des_complements(epreuve) if (complements / nom).is_dir()]
    connus = numeros_de_l_etat(etat)
    for nom in noms:
        connus |= numeros_poses(complements / nom)
    taches = [s.tache.identifiant for s in epreuve.sequences] + ([epreuve.bilan.identifiant] if epreuve.bilan else [])
    lus: list[tuple[Path, str]] = []
    for chemin in [dossier / FICHIER_EPREUVE, *(dossier / f"{t}.yaml" for t in taches)]:
        lus += [(chemin, chaine) for chaine in _chaines(lire_donnees(chemin))]
    for nom in noms:
        lus += list(_textes(complements / nom))
    ecarts: list[str] = []
    for chemin, texte in lus:
        for numero in sorted(set(NUMERO.findall(texte)) - connus):
            ecart = (
                f"{chemin.relative_to(dossier).as_posix()} : nomme {numero}, ni dans l'état de départ ni posé "
                "par un complément ; un numéro que l'agent crée ne se nomme ni dans une séquence, ni au bilan, "
                "ni dans un texte du monde"
            )
            if ecart not in ecarts:
                ecarts.append(ecart)
    return ecarts
