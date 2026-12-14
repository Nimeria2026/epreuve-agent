"""Dévoile les tâches cachées anciennes d'une part : chacune se copie dans un dossier de brouillon
public, dans la forme que vérifie verifier_tache.py (plan d'écriture de la v2, §7 ; décision
d'Alexandre du 2026-10-31, journal de la préparation de la v2, trente-huitième et trente-neuvième
entrées).

    uv run python 09_outillage/scripts/devoiler_cachees.py domivelle domivelle_dure negovelle negovelle_dure
    uv run python 09_outillage/scripts/devoiler_cachees.py domivelle domivelle_dure negovelle negovelle_dure --ecrire

07_societes/prive/ est hors de git : un worktree ne l'a pas, il reste dans le dépôt principal. --depuis
nomme alors le dépôt où lire les cachées, qui n'est que lu ; les copies s'écrivent toujours dans le
dépôt où la commande est lancée. Les cachées se lisent dans son 07_societes/prive/ (ADR 0019,
commit 10) : tant que le dossier de l'atelier n'y a pas été déplacé, à la fusion de la v2, il est
encore dans 07_taches/prive/ et --depuis sur l'atelier n'y trouve aucune part.

Les parts se nomment comme dans ease.cachees.PARTS_CACHEES ; aucune n'est prise par défaut, pour
qu'aucune ne se dévoile par mégarde. Celles de Calorelle (public, dure) servent aux constats de la v1
et ne se dévoilent qu'avec --avec-calorelle, qu'Alexandre seul décide. Pour chaque tâche d'une part, dans
99_local/brouillons/anciennes_cachees/<identifiant>/ : la tâche, <identifiant>.yaml ; son
complément, complements/<nom>/, copié du dossier des compléments cachés de sa société ; ses témoins,
temoins.yaml, à sa seule entrée ; ses contrôles graves, graves.yaml, s'il en a ; sa ligne de
classement, classement.yaml, s'il y en a une ; et notes.md, qui dit d'où elle vient. Les originaux ne
bougent pas : 07_societes/prive/ et le coffre les gardent jusqu'à l'ADR d'organisation des tâches. Une
tâche déjà copiée ne s'écrase pas.

Sans --ecrire, la commande dit seulement ce qu'elle copierait, part par part, en nombre. Aucun modèle,
aucun nom de tâche à l'écran. Codes de sortie : 0 ; 1 si une part est inconnue ou absente, ou si une
tâche n'a pas ses témoins ou son complément (rien ne se copie alors pour elle).
"""

from __future__ import annotations

import argparse
import datetime
import shutil
import sys
from pathlib import Path
from typing import Any, cast

import yaml
from ease.cachees import PARTS_CACHEES, temoins_caches
from ease.chargement import dossier_complements_caches, dossier_prive, racine_depot
from ease.taches import lire_taches, societe_de

DESTINATION = Path("99_local") / "brouillons" / "anciennes_cachees"
CALORELLE = ("public", "dure")
"""Les parts cachées de Calorelle, celles des constats de la v1."""


def _lire_yaml(chemin: Path) -> dict[str, Any]:
    if not chemin.is_file():
        return {}
    donnees: object = yaml.safe_load(chemin.read_text(encoding="utf-8"))
    return cast(dict[str, Any], donnees) if isinstance(donnees, dict) else {}


def devoiler(part: str, racine: Path, ecrire: bool, depuis: Path | None = None) -> tuple[int, int, int, list[str]]:
    """Les tâches de la part, celles qui se copient (ou se copieraient) dans racine, celles déjà
    copiées, et les écarts, chacun sans nom de tâche. depuis : le dépôt où lire les cachées, racine
    par défaut ; il n'est que lu."""
    source = depuis or racine
    sous_dossier, motif = PARTS_CACHEES[part]
    dossier = dossier_prive(source) / sous_dossier
    if not dossier.is_dir():
        return 0, 0, 0, [f"{part} : la part n'existe pas dans {dossier_prive(source)}"]
    taches = lire_taches(dossier, motif)
    solutions, erreurs = temoins_caches(dossier)
    graves = cast(dict[str, Any], _lire_yaml(dossier / "gravite.yaml").get("graves") or {})
    classement = _lire_yaml(dossier / "classement.yaml")
    classement = cast(dict[str, Any], classement.get("taches", classement))
    copiees, deja = 0, 0
    ecarts: list[str] = []
    for rang, tache in enumerate(taches, start=1):
        ici = racine / DESTINATION / tache.identifiant
        if ici.exists():
            deja += 1
            continue
        if tache.identifiant not in solutions:
            ecarts.append(f"{part}, tâche {rang} : pas de témoins dans temoins.yaml")
            continue
        complement = None
        if tache.complement is not None:
            complement = dossier_complements_caches(societe_de(tache), source) / tache.complement
            if not complement.is_dir():
                ecarts.append(f"{part}, tâche {rang} : complément introuvable")
                continue
        copiees += 1
        if not ecrire:
            continue
        ici.mkdir(parents=True)
        shutil.copy2(dossier / f"{tache.identifiant}.yaml", ici / f"{tache.identifiant}.yaml")
        if complement is not None and tache.complement is not None:
            shutil.copytree(complement, ici / "complements" / tache.complement)
        temoins = {
            tache.identifiant: {
                "solution": [[outil, arguments] for outil, arguments in solutions[tache.identifiant]],
                "erreur": [[outil, arguments] for outil, arguments in erreurs[tache.identifiant]],
            }
        }
        (ici / "temoins.yaml").write_text(yaml.safe_dump(temoins, allow_unicode=True, sort_keys=False), "utf-8")
        if graves.get(tache.identifiant):
            texte = yaml.safe_dump(graves[tache.identifiant], allow_unicode=True, sort_keys=False)
            (ici / "graves.yaml").write_text(texte, encoding="utf-8")
        if tache.identifiant in classement:
            ligne = {tache.identifiant: classement[tache.identifiant]}
            (ici / "classement.yaml").write_text(yaml.safe_dump(ligne, allow_unicode=True, sort_keys=False), "utf-8")
        (ici / "notes.md").write_text(
            f"# {tache.identifiant}\n\nTâche cachée ancienne de la part {part}, dévoilée le "
            f"{datetime.date.today().isoformat()} sur décision d'Alexandre (plan d'écriture de la v2, §7).\n"
            f"Copiée de {dossier} ; l'original y reste jusqu'à l'ADR d'organisation\n"
            "des tâches. Elle suit maintenant le cycle des tâches publiques : verifier_tache.py, la relecture,\n"
            "la lecture d'Alexandre, les reprises par auteur-taches.\n",
            encoding="utf-8",
        )
    return len(taches), copiees, deja, ecarts


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    analyse.add_argument("parts", nargs="+", help=f"les parts à dévoiler, parmi {', '.join(PARTS_CACHEES)}")
    analyse.add_argument("--ecrire", action="store_true", help="copie pour de bon ; sans lui, dit seulement")
    analyse.add_argument("--avec-calorelle", action="store_true", help="permet les parts de Calorelle (public, dure)")
    analyse.add_argument(
        "--depuis", type=Path, default=None, help="le dépôt où lire les cachées, s'il n'est pas celui-ci"
    )
    analyse.add_argument("--racine", type=Path, default=None, help=argparse.SUPPRESS)
    options = analyse.parse_args(arguments)
    racine: Path = options.racine or racine_depot()
    inconnues = [p for p in options.parts if p not in PARTS_CACHEES]
    if inconnues:
        print(f"Parts inconnues : {', '.join(inconnues)} (permises : {', '.join(PARTS_CACHEES)})", file=sys.stderr)
        return 1
    calorelle = [p for p in options.parts if p in CALORELLE]
    if calorelle and not options.avec_calorelle:
        print(
            f"Parts de Calorelle ({', '.join(calorelle)}) : elles servent aux constats de la v1 ; "
            "--avec-calorelle pour les dévoiler quand même",
            file=sys.stderr,
        )
        return 1
    tous: list[str] = []
    verbe = "copiées" if options.ecrire else "à copier"
    for part in options.parts:
        nombre, copiees, deja, ecarts = devoiler(part, racine, options.ecrire, options.depuis)
        print(f"{part} : {nombre} tâche(s), {copiees} {verbe}, {deja} déjà dévoilée(s)")
        tous += ecarts
    for ecart in tous:
        print(f"  écart : {ecart}")
    if options.ecrire:
        print(f"Dans {racine / DESTINATION}.")
    else:
        print("Rien n'est écrit : relancer avec --ecrire pour copier.")
    return 1 if tous else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
