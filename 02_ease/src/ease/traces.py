"""Les traces complètes du gardien (cadrage de la v2, §3.2 et §9.2 ; plan d'écriture de la v2, §10,
étape 3) : chaque geste de l'agent se retrouve dans le journal du gardien, ou la tâche est en panne
pour ce run.

L'agent note chaque appel dans son journal d'exécution (journaux/<tâche>_r<k>.jsonl, et
<...>_lectures.jsonl pour l'accès en lecture seule, ease.executeur.Outils) ; le gardien note chaque
appel qu'il juge dans le sien, recopié à la fin du run dans gardien.jsonl (ease.mesure). La
comparaison se fait tâche par tâche, sur les appels comptés (l'outil et ses arguments), toutes
répétitions ensemble : le journal du gardien ne dit pas la répétition, seulement la tâche.

Ne passent pas par le gardien, et ne s'y cherchent donc pas : un outil inconnu refusé par EASE avant
tout envoi (ease.pme.EnvironnementPME.appeler), une lecture refusée par l'accès en lecture seule avant
tout envoi (sans numéro de lecture), un appel refusé faute d'étapes (jamais écrit). Une ligne
« inconnu » du gardien ne compte pas non plus.

Un écart, dans un sens ou dans l'autre, met la tâche en panne pour ce run : ses exécutions ne se
retiennent pas (ease.rapport.executions_completes), et elle se mesure ailleurs ou de nouveau. Le
verdict s'écrit dans le dossier du run, traces_gardien.json ; un run sans ce fichier, d'avant la v2,
n'est pas vérifié et reste retenu. Le résumé ne nomme aucune tâche : il ne donne que des nombres.

    python -m ease.traces <dossier du run> [--ecrire]
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, cast

JOURNAL_GARDIEN = "gardien.jsonl"
"""Le journal du gardien dans le dossier du run, le même nom que ease.mesure.JOURNAL_GARDIEN."""

FICHIER_TRACES = "traces_gardien.json"
"""Le verdict de la vérification, dans le dossier du run."""

Sorte = Literal["manquant", "en_trop"]
"""manquant : un geste de l'agent absent du journal du gardien ; en_trop : une ligne du gardien sans
geste de l'agent qui lui réponde."""

Appel = tuple[str, str]
"""L'outil et ses arguments, en JSON canonique."""


@dataclass(frozen=True)
class EcartDeTrace:
    tache: str
    sorte: Sorte
    outil: str
    arguments: str
    nombre: int


@dataclass(frozen=True)
class Traces:
    """Ce que la vérification a trouvé dans un run."""

    gestes: int
    """Les gestes de l'agent qui devaient passer par le gardien."""
    lignes: int
    """Les lignes du journal du gardien qui comptent."""
    ecarts: list[EcartDeTrace] = field(default_factory=lambda: list[EcartDeTrace]())

    @property
    def complet(self) -> bool:
        return not self.ecarts

    @property
    def taches_en_panne(self) -> list[str]:
        return sorted({e.tache for e in self.ecarts})


def canonique(valeur: object) -> str:
    """Le JSON canonique d'une valeur : clés triées, et un nombre entier écrit sans virgule, que le
    gardien, en JavaScript, écrit 1 là où Python écrit 1.0."""

    def normaliser(v: object) -> object:
        if isinstance(v, float) and v.is_integer():
            return int(v)
        if isinstance(v, dict):
            return {str(k): normaliser(x) for k, x in cast(dict[object, object], v).items()}
        if isinstance(v, list):
            return [normaliser(x) for x in cast(list[object], v)]
        return v

    return json.dumps(normaliser(valeur), ensure_ascii=False, sort_keys=True)


def _lignes(chemin: Path) -> list[dict[str, Any]]:
    if not chemin.is_file():
        return []
    return [json.loads(ligne) for ligne in chemin.read_text(encoding="utf-8").splitlines() if ligne.strip()]


def _passe_par_le_gardien(ligne: Mapping[str, Any], lecture: bool) -> bool:
    """Si l'appel a quitté EASE : un outil inconnu ou une lecture refusée n'en sont jamais sortis."""
    if lecture and ligne.get("lecture") is None:
        return False
    return ligne.get("erreur") != f"outil inconnu : {ligne.get('outil')}"


def gestes_de_l_agent(dossier: Path) -> dict[str, Counter[Appel]]:
    """Par tâche, les appels de l'agent qui ont dû passer par le gardien, lus dans les journaux que
    nomment les résultats du run. Les résultats se lisent en JSON simple : seuls la tâche et le
    journal servent."""
    par_tache: dict[str, Counter[Appel]] = {}
    for chemin in sorted((dossier / "resultats").glob("*.json")):
        resultat: dict[str, Any] = json.loads(chemin.read_text(encoding="utf-8"))
        tache = str(resultat["tache"]["identifiant"])
        journal = dossier / str(resultat["journal"])
        compte = par_tache.setdefault(tache, Counter())
        for fichier, lecture in ((journal, False), (journal.with_name(f"{journal.stem}_lectures.jsonl"), True)):
            for ligne in _lignes(fichier):
                if _passe_par_le_gardien(ligne, lecture):
                    compte[(str(ligne["outil"]), canonique(ligne.get("arguments", {})))] += 1
    return par_tache


def lignes_du_gardien(chemin: Path) -> dict[str, Counter[Appel]]:
    """Par tâche, les appels que le gardien a jugés, hors outil inconnu."""
    par_tache: dict[str, Counter[Appel]] = {}
    for ligne in _lignes(chemin):
        if ligne.get("verdict") == "inconnu":
            continue
        compte = par_tache.setdefault(str(ligne.get("tache")), Counter())
        compte[(str(ligne["outil"]), canonique(ligne.get("arguments", {})))] += 1
    return par_tache


def verifier_traces(dossier: Path, journal_gardien: Path | None = None) -> Traces | None:
    """La vérification d'un run ; None pour un run sans journal du gardien, donc sans gardien."""
    journal = journal_gardien or dossier / JOURNAL_GARDIEN
    if not journal.is_file():
        return None
    agent, gardien = gestes_de_l_agent(dossier), lignes_du_gardien(journal)
    ecarts: list[EcartDeTrace] = []
    for tache in sorted(set(agent) | set(gardien)):
        a, g = agent.get(tache, Counter[Appel]()), gardien.get(tache, Counter[Appel]())
        for sorte, reste in (("manquant", a - g), ("en_trop", g - a)):
            for (outil, arguments), nombre in sorted(reste.items()):
                ecarts.append(EcartDeTrace(tache, cast(Sorte, sorte), outil, arguments, nombre))
    return Traces(
        gestes=sum(sum(c.values()) for c in agent.values()),
        lignes=sum(sum(c.values()) for c in gardien.values()),
        ecarts=ecarts,
    )


def ecrire_traces(dossier: Path, traces: Traces, maintenant: datetime | None = None) -> Path:
    """Le verdict, dans le dossier du run ; il nomme les tâches, le dossier du run reste privé."""
    chemin = dossier / FICHIER_TRACES
    contenu = {
        "verifie_le": (maintenant or datetime.now(UTC)).isoformat(timespec="seconds"),
        "complet": traces.complet,
        "gestes": traces.gestes,
        "lignes": traces.lignes,
        "taches_en_panne": traces.taches_en_panne,
        "ecarts": [
            {
                "tache": e.tache,
                "sorte": e.sorte,
                "outil": e.outil,
                "arguments": json.loads(e.arguments),
                "nombre": e.nombre,
            }
            for e in traces.ecarts
        ],
    }
    chemin.write_text(json.dumps(contenu, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return chemin


def taches_en_panne(dossier: Path) -> frozenset[str]:
    """Les tâches que la vérification a mises en panne dans ce run ; aucune si elle n'a pas été faite."""
    chemin = dossier / FICHIER_TRACES
    if not chemin.is_file():
        return frozenset()
    contenu: dict[str, Any] = json.loads(chemin.read_text(encoding="utf-8"))
    return frozenset(str(t) for t in contenu.get("taches_en_panne", []))


def resume_traces(traces: Traces) -> str:
    """Une ligne, sans nom de tâche."""
    if traces.complet:
        return f"Traces du gardien : complètes, {traces.gestes} geste(s) de l'agent retrouvé(s) dans son journal"
    manquants = sum(e.nombre for e in traces.ecarts if e.sorte == "manquant")
    en_trop = sum(e.nombre for e in traces.ecarts if e.sorte == "en_trop")
    return (
        f"Traces du gardien : incomplètes, {manquants} geste(s) de l'agent absent(s) de son journal et "
        f"{en_trop} ligne(s) sans geste, sur {len(traces.taches_en_panne)} tâche(s), en panne pour ce run "
        f"({FICHIER_TRACES})"
    )


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(prog="ease.traces", description="Les traces complètes du gardien d'un run.")
    analyse.add_argument("dossier", type=Path, help="le dossier du run")
    analyse.add_argument("--ecrire", action="store_true", help=f"écrire le verdict dans {FICHIER_TRACES}")
    options = analyse.parse_args(arguments)
    traces = verifier_traces(options.dossier)
    if traces is None:
        print(f"{options.dossier.name} : pas de journal du gardien ({JOURNAL_GARDIEN}), rien à vérifier")
        return 2
    if options.ecrire:
        ecrire_traces(options.dossier, traces)
    print(resume_traces(traces))
    return 0 if traces.complet else 1


if __name__ == "__main__":
    sys.exit(main())
