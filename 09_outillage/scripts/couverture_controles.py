"""Chaque contrôle des tâches est-il testé sur au moins une réponse juste et une fausse ?

    uv run --all-packages python 09_outillage/scripts/couverture_controles.py    # make couverture
    uv run --all-packages python 09_outillage/scripts/couverture_controles.py v2_calorelle

Les tests tournent en parallèle (pytest-xdist, variable TRAVAILLEURS comme make tests, auto par
défaut) : chaque travailleur écrit ses scores dans un JSON temporaire, fusionné ici. TRAVAILLEURS=1
redonne un seul processus. Les témoins de la v2 se jouent ensuite ici, l'un après l'autre.

Sans argument, tous les jeux. Avec un ou plusieurs jeux de la v2 (JEUX_V2) en argument, seuls ceux-ci
sont mesurés, sans les autres tests d'EASE : pytest lance d'abord 02_ease/tests/test_couverture_v2_*.py
(greffon Releve installé, comme sans argument), puis les témoins sont joués et chaque contrôle est relevé.

Lance les tests d'EASE en notant, pour chaque contrôle de chaque tâche, les scores qu'il a
rendus. Un contrôle qui n'a jamais rendu 1, ou jamais moins de 1, n'est pas couvert. Code de
sortie 1 s'il en manque. Premier passage le 2026-10-06 (JOURNAL, cinquante-septième entrée) ; le jeu
« documents » de l'étape 6 y entre le 2026-10-10.
Les jeux de la v2 (07_societes/<société>/taches_v2/) y entrent
le 2026-11-05 : leurs quatre témoins (ease.temoins) sont joués une fois chacun, le parfait donne la
réponse juste, les autres les fausses ; les contrôles que les témoins ne font pas bouger (« rien d'autre
ne bouge ») ont leurs tests dans 02_ease/tests/test_couverture_v2_*.py, lancés avant les témoins.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from collections import defaultdict
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

import pytest

RACINE = Path(__file__).resolve().parents[2]
VARIABLE_DOSSIER = "POA_COUVERTURE_DOSSIER"
"""Dossier où chaque travailleur d'xdist écrit ses scores ; le processus maître les fusionne."""


class Releve:
    """Greffon pytest : enveloppe ease.verification.noter et garde les scores par contrôle."""

    def __init__(self) -> None:
        self.scores: defaultdict[str, set[float]] = defaultdict(set)

    def pytest_configure(self, config: pytest.Config) -> None:
        del config
        self.installer()

    def installer(self) -> None:
        import ease.verification as verification

        noter = verification.noter

        def noter_et_relever(controle: Any, ctx: Any) -> tuple[float, str | None]:
            score, detail = noter(controle, ctx)
            self.scores[controle.model_dump_json()].add(score)
            return score, detail

        verification.noter = noter_et_relever


RELEVE_TRAVAILLEUR = Releve()


def pytest_configure(config: pytest.Config) -> None:
    """Greffon des travailleurs d'xdist (pytest -p couverture_controles) : relevé installé dans chacun."""
    del config
    if os.environ.get("PYTEST_XDIST_WORKER") and os.environ.get(VARIABLE_DOSSIER):
        RELEVE_TRAVAILLEUR.installer()


def pytest_sessionfinish(session: pytest.Session) -> None:
    """Un travailleur écrit ses scores dans <dossier>/<nom du travailleur>.json avant de finir."""
    del session
    travailleur = os.environ.get("PYTEST_XDIST_WORKER")
    dossier = os.environ.get(VARIABLE_DOSSIER)
    if travailleur and dossier:
        scores = {cle: sorted(valeurs) for cle, valeurs in RELEVE_TRAVAILLEUR.scores.items()}
        (Path(dossier) / f"{travailleur}.json").write_text(json.dumps(scores), encoding="utf-8")


def lancer_pytest(releve: Releve, fichiers: Sequence[str]) -> int:
    """Lance pytest sur ces chemins et verse les scores dans releve. TRAVAILLEURS=1 (ou 0) : un seul
    processus, le greffon en mémoire (comme avant) ; sinon pytest -n $TRAVAILLEURS, chaque travailleur
    écrit un JSON dans un dossier temporaire que ce processus fusionne."""
    travailleurs = os.environ.get("TRAVAILLEURS") or "auto"
    if travailleurs in ("0", "1"):
        return int(pytest.main(["-q", "-p", "no:cacheprovider", *fichiers], plugins=[releve]))
    with tempfile.TemporaryDirectory(prefix="couverture_scores_") as dossier:
        os.environ[VARIABLE_DOSSIER] = dossier
        scripts = str(Path(__file__).resolve().parent)
        ancien_chemin = os.environ.get("PYTHONPATH")
        os.environ["PYTHONPATH"] = os.pathsep.join(filter(None, [scripts, ancien_chemin]))
        try:
            code = int(
                pytest.main(
                    ["-q", "-p", "no:cacheprovider", "-p", "couverture_controles", "-n", travailleurs, *fichiers]
                )
            )
        finally:
            del os.environ[VARIABLE_DOSSIER]
            if ancien_chemin is None:
                del os.environ["PYTHONPATH"]
            else:
                os.environ["PYTHONPATH"] = ancien_chemin
        for fichier in sorted(Path(dossier).glob("*.json")):
            for cle, valeurs in json.loads(fichier.read_text(encoding="utf-8")).items():
                releve.scores[cle].update(valeurs)
    releve.installer()
    return code


def jouer_temoins_v2(releve: Releve, terrains: Iterable[Any], dossier_runs: Path) -> None:
    """Joue une fois chacun les témoins de chaque terrain donné (un jeu de la v2), le relevé installé :
    le parfait rend la réponse juste, le toujours faux, l'inerte et le un sur deux les fausses."""
    from ease.temoins import mesurer, temoins

    for terrain in terrains:
        for temoin in temoins(terrain):
            mesurer(temoin, terrain, dossier_runs, repetitions=1)


def main(arguments: Sequence[str] | None = None) -> int:
    from ease.taches import JEUX_V2, dossier_socle, lire_taches, taches_documents, taches_du_jeu, taches_dure
    from ease.temoins import TERRAINS

    jeux = list(sys.argv[1:] if arguments is None else arguments)
    inconnus = [jeu for jeu in jeux if jeu not in JEUX_V2]
    if inconnus:
        print(f"jeu inconnu : {', '.join(inconnus)} (jeux de la v2 : {', '.join(JEUX_V2)})", file=sys.stderr)
        return 2
    releve = Releve()
    taches = []
    if not jeux:
        code = lancer_pytest(releve, [str(RACINE / "02_ease" / "tests")])
        if code != 0:
            print("Les tests échouent : couverture non mesurée.", file=sys.stderr)
            return 2
        taches = [*lire_taches(dossier_socle(RACINE)), *taches_documents(RACINE), *taches_dure(RACINE)]
    else:
        tests_v2 = sorted((RACINE / "02_ease" / "tests").glob("test_couverture_v2_*.py"))
        if tests_v2:
            code = lancer_pytest(releve, [*map(str, tests_v2)])
            if code:
                print("Les tests de couverture de la v2 échouent : couverture non mesurée.", file=sys.stderr)
                return 2
        else:
            releve.installer()
    terrains = [TERRAINS[jeu]() for jeu in (jeux or JEUX_V2)]
    with tempfile.TemporaryDirectory(prefix="couverture_v2_") as travail:
        jouer_temoins_v2(releve, [t for t in terrains if t.taches], Path(travail))
    for jeu in jeux or JEUX_V2:
        taches += taches_du_jeu(jeu)

    manques = 0
    for tache in taches:
        for numero, controle in enumerate(tache.controles, start=1):
            if all(getattr(v, "type", None) == "juge_requis" for v in controle.verification):
                # Un contrôle de juge seul se couvre par l'étalonnage du juge (regles.md §2), pas par un test.
                print(f"{'étalon':12} {tache.identifiant} contrôle {numero} : {controle.etape}")
                continue
            vus = releve.scores.get(controle.model_dump_json(), set())
            couvert = 1.0 in vus and any(s < 1.0 for s in vus)
            if not couvert and any(getattr(v, "type", None) == "juge_requis" for v in controle.verification):
                # Le sens du contrôle se couvre par l'étalonnage du juge ; sa part mécanique n'a pas de cas faux propre.
                print(f"{'étalon':12} {tache.identifiant} contrôle {numero} : {controle.etape}")
                continue
            manques += not couvert
            etat = "couvert" if couvert else "NON COUVERT"
            print(f"{etat:12} {tache.identifiant} contrôle {numero} : {controle.etape}")
    print(f"\n{manques} contrôle(s) sans réponse juste et fausse testées.")
    return 1 if manques else 0


if __name__ == "__main__":
    sys.exit(main())
