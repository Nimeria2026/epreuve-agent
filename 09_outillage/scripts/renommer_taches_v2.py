"""Renomme les tâches de la v2 d'une société selon le registre des codes (ADR 0019, point 4,
commits 4 à 6).

Le registre, 00_docs/protocole/codes_des_taches_v2.csv, donne à chaque tâche son identifiant
(colonne `identifiant`) et celui qu'elle porte encore (`ancien_identifiant`). Pour chaque jeu de la
v2 de la société, ce script :

- renomme le fichier de la tâche, son champ `identifiant`, son champ `complement` et le dossier de
  son complément, et met à jour dans son texte les chemins `complements/<ancien>/` ;
- pose en tête de la tâche une ligne qui dit l'ancien nom ; les autres commentaires, qui racontent
  la tâche sous le nom qu'elle portait, restent tels quels ;
- renomme ses clés dans temoins.yaml, gravite.yaml et classement.yaml du jeu ;
- reporte dans le gravite.yaml du jeu les contrôles graves qu'une ancienne tâche copiée lisait,
  par son identifiant, dans le gravite.yaml du socle de Calorelle : sous son nouveau nom, elle ne les y
  trouverait plus ;
- met l'identifiant à jour dans le README.md du complément. Rien d'autre n'y change : son
  empreinte (ease.pme.empreinte_complement) ne compte ni son nom ni son README.md.

Rien de la v1 n'est touché : le script n'écrit que dans les dossiers des jeux de la v2 de la
société. Il dit ce qu'il ferait et n'écrit qu'avec --ecrire, par `git mv` puis réécriture ; un
écart l'arrête avant toute écriture. Une fois passé, il ne trouve plus rien à renommer. Les
verdicts de `make tache` sont à refaire ensuite : le crochet avant commit les exige.

    uv run --all-packages python 09_outillage/scripts/renommer_taches_v2.py --societe calorelle [--ecrire]
"""

from __future__ import annotations

import argparse
import csv
import datetime
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from ease.gravite import lire_gravite
from ease.jeux_v2 import (
    FICHIER_CLASSEMENT,
    FICHIER_GRAVITE,
    FICHIER_TEMOINS,
    dossier_des_complements,
    fichiers_des_taches,
)
from ease.taches import JEUX_V2, dossier_du_jeu, taches_du_jeu
from integrer_tache import ajouter_graves

RACINE = Path(__file__).resolve().parents[2]
REGISTRE = RACINE / "00_docs" / "protocole" / "codes_des_taches_v2.csv"
PUBLIC = dossier_du_jeu("public")
SOCIETES = ("calorelle", "domivelle", "negovelle")
CLES = {FICHIER_TEMOINS: "", FICHIER_GRAVITE: "  ", FICHIER_CLASSEMENT: "  "}
"""Les fichiers communs d'un jeu et le retrait de leurs clés de tâche."""


@dataclass
class Renommage:
    """Une tâche à renommer dans son jeu, et ce qui la suit."""

    ancien: str
    nouveau: str
    complement: bool
    cles: list[str] = field(default_factory=lambda: [])
    graves: dict[str, str] = field(default_factory=lambda: {})
    """Ses contrôles graves lus jusqu'ici dans le gravite.yaml du socle de Calorelle, à reporter dans le jeu."""


def correspondance(societe: str) -> dict[str, str]:
    """Ancien identifiant → identifiant, pour les tâches de la société qui ne sont pas retirées."""
    with REGISTRE.open(encoding="utf-8", newline="") as fichier:
        lignes = [ligne for ligne in csv.DictReader(fichier) if ligne["societe"] == societe]
    return {ligne["ancien_identifiant"]: ligne["identifiant"] for ligne in lignes if not ligne["retiree_le"]}


def _cle(retrait: str, identifiant: str) -> re.Pattern[str]:
    return re.compile(rf"(?m)^{retrait}{re.escape(identifiant)}:")


def _champ(nom: str, valeur: str) -> re.Pattern[str]:
    return re.compile(rf"(?m)^{nom}: {re.escape(valeur)}[ \t]*$")


def a_renommer(jeu: str, noms: dict[str, str]) -> tuple[list[Renommage], list[str]]:
    """Les renommages d'un jeu et les écarts qui les empêchent ; aucun si le jeu est déjà renommé."""
    dossier = dossier_du_jeu(jeu)
    complements = dossier_des_complements(dossier)
    fichiers = fichiers_des_taches(dossier)
    if fichiers and all(f.stem in noms.values() for f in fichiers):
        return [], []
    communs = {nom: (dossier / nom).read_text(encoding="utf-8") for nom in CLES if (dossier / nom).is_file()}
    du_public = lire_gravite(PUBLIC).graves
    du_jeu = lire_gravite(PUBLIC, dossier).graves
    renommages: list[Renommage] = []
    ecarts: list[str] = []
    for fichier in fichiers:
        ancien = fichier.stem
        if ancien not in noms:
            ecarts.append(f"{jeu}, {ancien} : absent de la colonne ancien_identifiant du registre")
            continue
        nouveau = noms[ancien]
        texte = fichier.read_text(encoding="utf-8")
        if len(_champ("identifiant", ancien).findall(texte)) != 1:
            ecarts.append(f"{jeu}, {ancien} : la ligne « identifiant: {ancien} » ne se trouve pas une fois")
        complement = yaml.safe_load(texte).get("complement")
        if complement not in (None, ancien):
            ecarts.append(f"{jeu}, {ancien} : son complément porte un autre nom, {complement}")
        if complement and len(_champ("complement", ancien).findall(texte)) != 1:
            ecarts.append(f"{jeu}, {ancien} : la ligne « complement: {ancien} » ne se trouve pas une fois")
        if complement and not (complements / ancien).is_dir():
            ecarts.append(f"{jeu}, {ancien} : son complément n'est pas dans le jeu")
        if (dossier / f"{nouveau}.yaml").exists() or (complements / nouveau).exists():
            ecarts.append(f"{jeu}, {nouveau} : existe déjà")
        cles = [nom for nom, commun in communs.items() if _cle(CLES[nom], ancien).search(commun)]
        for nom in cles:
            if len(_cle(CLES[nom], ancien).findall(communs[nom])) != 1:
                ecarts.append(f"{jeu}, {ancien} : plusieurs clés dans {nom}")
        if FICHIER_TEMOINS not in cles:
            ecarts.append(f"{jeu}, {ancien} : pas de gestes dans {FICHIER_TEMOINS}")
        graves = du_public.get(ancien, {}) if du_jeu.get(ancien) == du_public.get(ancien) else {}
        renommages.append(Renommage(ancien, nouveau, bool(complement), cles, dict(graves)))
    return renommages, ecarts


def _git_mv(source: Path, destination: Path) -> None:
    subprocess.run(
        ["git", "mv", str(source.relative_to(RACINE)), str(destination.relative_to(RACINE))],
        cwd=RACINE,
        check=True,
        env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"},
    )


def _un(motif: re.Pattern[str], remplacement: str, texte: str, ou: str) -> str:
    texte, nombre = motif.subn(remplacement, texte)
    if nombre != 1:
        raise ValueError(f"{ou} : {nombre} remplacements au lieu d'un")
    return texte


def ecrire(jeu: str, renommages: list[Renommage], jour: str) -> None:
    """Applique les renommages d'un jeu : les fichiers par git mv, puis leurs contenus."""
    dossier = dossier_du_jeu(jeu)
    complements = dossier_des_complements(dossier)
    for r in renommages:
        fichier = dossier / f"{r.nouveau}.yaml"
        _git_mv(dossier / f"{r.ancien}.yaml", fichier)
        texte = fichier.read_text(encoding="utf-8")
        texte = _un(_champ("identifiant", r.ancien), f"identifiant: {r.nouveau}", texte, r.ancien)
        if r.complement:
            texte = _un(_champ("complement", r.ancien), f"complement: {r.nouveau}", texte, r.ancien)
            texte = texte.replace(f"complements/{r.ancien}/", f"complements/{r.nouveau}/")
            _git_mv(complements / r.ancien, complements / r.nouveau)
            lisezmoi = complements / r.nouveau / "README.md"
            if lisezmoi.is_file():
                avant = lisezmoi.read_text(encoding="utf-8")
                lisezmoi.write_text(re.sub(rf"\b{re.escape(r.ancien)}\b", r.nouveau, avant), encoding="utf-8")
        origine = f"# Renommée le {jour} par renommer_taches_v2.py (ADR 0019) : anciennement {r.ancien}.\n"
        fichier.write_text(origine + texte, encoding="utf-8")
    for nom, retrait in CLES.items():
        chemin = dossier / nom
        if not chemin.is_file():
            continue
        texte = chemin.read_text(encoding="utf-8")
        for r in renommages:
            if nom in r.cles:
                texte = _un(_cle(retrait, r.ancien), f"{retrait}{r.nouveau}:", texte, f"{nom}, {r.ancien}")
        chemin.write_text(texte, encoding="utf-8")
    for r in renommages:
        ajouter_graves(dossier / FICHIER_GRAVITE, r.nouveau, r.graves)
    attendus = sorted(r.nouveau for r in renommages)
    if sorted(t.identifiant for t in taches_du_jeu(jeu)) != attendus:
        raise ValueError(f"{jeu} : les tâches relues ne sont pas celles du registre")


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    analyse.add_argument("--societe", required=True, choices=SOCIETES)
    analyse.add_argument("--ecrire", action="store_true", help="renommer ; sans elle, rien n'est écrit")
    options = analyse.parse_args(arguments)
    noms = correspondance(options.societe)
    par_jeu: dict[str, list[Renommage]] = {}
    tous_les_ecarts: list[str] = []
    for jeu in (j for j in JEUX_V2 if j.startswith(f"v2_{options.societe}")):
        renommages, ecarts = a_renommer(jeu, noms)
        par_jeu[jeu] = renommages
        tous_les_ecarts += ecarts
        print(f"{jeu} : {len(renommages)} tâches à renommer")
        for r in renommages:
            suite = [f"clés dans {', '.join(r.cles)}"]
            suite += ["son complément"] if r.complement else []
            suite += [f"{len(r.graves)} contrôle(s) grave(s) reporté(s) du fichier de la v1"] if r.graves else []
            print(f"  {r.ancien} -> {r.nouveau} : {' ; '.join(suite)}")
    nombre = sum(len(renommages) for renommages in par_jeu.values())
    print(
        f"En tout : {nombre} tâches, {sum(r.complement for rs in par_jeu.values() for r in rs)} compléments, "
        f"{sum(bool(r.graves) for rs in par_jeu.values() for r in rs)} tâches aux contrôles graves reportés."
    )
    if tous_les_ecarts:
        for ecart in tous_les_ecarts:
            print(f"écart : {ecart}", file=sys.stderr)
        print("Rien n'est écrit.", file=sys.stderr)
        return 1
    if not options.ecrire:
        print("Rien n'est écrit (--ecrire pour écrire).")
        return 0
    jour = datetime.date.today().isoformat()
    for jeu, renommages in par_jeu.items():
        if renommages:
            ecrire(jeu, renommages, jour)
            print(f"renommé : {jeu}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
