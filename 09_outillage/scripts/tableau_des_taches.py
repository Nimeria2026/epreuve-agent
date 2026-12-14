"""Écrit le tableau des tâches de la v2 : une ligne par code du registre, avec son usage, sa durée
estimée, sa version et son statut. Le statut vient de statuts_des_taches.csv ; tout code absent
est candidate. `--verifier` échoue si le fichier écrit diffère de la sortie."""

from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, cast

import yaml

RACINE = Path(__file__).resolve().parents[2]
PROTOCOLE = RACINE / "00_docs" / "protocole"
V2 = PROTOCOLE / "v2"
REGISTRE = PROTOCOLE / "codes_des_taches_v2.csv"
STATUTS = V2 / "statuts_des_taches.csv"
USAGES = V2 / "usages.md"
VALEUR = V2 / "valeur_des_taches.csv"
SORTIE = V2 / "tableau_des_taches.md"
STATUTS_CONNUS = ("candidate", "admise", "réserve", "écartée")
SOCIETES = ("calorelle", "domivelle", "negovelle")
CODE = re.compile(r"\b([a-z]{2}[0-9]{4})\b")


def lire_csv(chemin: Path) -> list[dict[str, str]]:
    with chemin.open(encoding="utf-8", newline="") as fichier:
        return list(csv.DictReader(fichier))


def usages_places() -> dict[str, list[str]]:
    """Code de tâche vers usages : la colonne « Candidates placées » de usages.md."""
    resultat: dict[str, list[str]] = {}
    for ligne in USAGES.read_text(encoding="utf-8").splitlines():
        cellules = [c.strip() for c in ligne.strip().strip("|").split("|")]
        if len(cellules) < 5 or not re.fullmatch(r"B[0-9]+", cellules[0]):
            continue
        partiel = cellules[3].startswith("en partie")
        for code in CODE.findall(cellules[3]):
            resultat.setdefault(code, []).append(cellules[0] + ("*" if partiel else ""))
    return resultat


def fiches_du_classement() -> dict[str, dict[str, Any]]:
    fiches: dict[str, dict[str, Any]] = {}
    for societe in SOCIETES:
        for rang in ("courtes", "longues"):
            chemin = RACINE / "07_societes" / societe / "taches_v2" / rang / "classement.yaml"
            if not chemin.exists():
                continue
            donnees = cast(dict[str, Any], yaml.safe_load(chemin.read_text(encoding="utf-8")) or {})
            taches = cast(dict[str, dict[str, Any]], donnees.get("taches") or {})
            for identifiant, fiche in taches.items():
                fiches[identifiant] = {**fiche, "rang": rang}
    return fiches


def valeurs() -> dict[str, str]:
    """Code vers « oui », « non » ou « ? » : le marquage de la règle 2, tâche par tâche."""
    lignes = lire_csv(VALEUR)
    codes = [r["code"] for r in lignes]
    registre = {r["code"] for r in lire_csv(REGISTRE) if not r["retiree_le"]}
    if len(codes) != len(set(codes)) or set(codes) - registre:
        raise SystemExit("valeur_des_taches.csv : code en double ou absent du registre")
    invalides = [r["code"] for r in lignes if r["haute_valeur"] not in ("oui", "non", "?")]
    if invalides:
        raise SystemExit(f"valeur_des_taches.csv : haute_valeur hors oui, non, ? : {', '.join(invalides)}")
    return {r["code"]: r["haute_valeur"] for r in lignes}


def construire() -> str:
    registre = [r for r in lire_csv(REGISTRE) if not r["retiree_le"]]
    codes = {r["code"] for r in registre}
    statuts = {r["code"]: r for r in lire_csv(STATUTS)}
    invalides = [c for c, r in statuts.items() if r["statut"] not in STATUTS_CONNUS]
    if invalides:
        raise SystemExit(f"statuts_des_taches.csv : statut inconnu : {', '.join(invalides)}")
    inconnus = sorted(set(statuts) - codes)
    if inconnus:
        raise SystemExit(f"codes de statuts absents du registre : {', '.join(inconnus)}")
    usages = usages_places()
    fiches = fiches_du_classement()
    valeur = valeurs()
    lignes = [
        "# Tableau des tâches de la v2",
        "",
        "Généré par `09_outillage/scripts/tableau_des_taches.py` ; ne s'édite pas à la main. Le statut vient de"
        " `statuts_des_taches.csv` (une tâche absente est candidate), les usages de `usages.md` (une étoile marque un"
        " placement partiel), la durée et la version du `classement.yaml` de son jeu.",
        "",
        "| Code | Société | Rang | Nom | Usages | Durée estimée (min) | Version | Haute valeur | Statut |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    compte: Counter[tuple[str, str]] = Counter()
    motifs: list[str] = []
    for r in registre:
        code, identifiant = r["code"], r["identifiant"]
        fiche = fiches.get(identifiant, {})
        estimee = cast(dict[str, Any], fiche.get("duree_estimee") or {})
        secondes = cast("float | None", estimee.get("secondes"))
        duree = f"{secondes / 60:.1f}".replace(".", ",") if secondes is not None else "?"
        version = cast(object, fiche.get("version_tache", "?"))
        statut = statuts.get(code, {}).get("statut", "candidate")
        nom = identifiant.removeprefix(code + "_")
        placees = ", ".join(usages.get(code, [])) or "?"
        rang = fiche.get("rang", "?")
        haute = valeur.get(code, "?")
        lignes.append(
            f"| {code} | {r['societe']} | {rang} | {nom} | {placees} | {duree} | {version} | {haute} | {statut} |"
        )
        compte[(r["societe"], statut)] += 1
        if code in statuts and statut != "admise":
            motifs.append(f"- {code} ({statut}) : {statuts[code]['motif']}")
    lignes += [
        "",
        f"{len(registre)} tâches.",
        "",
        "## Comptes",
        "",
        "| Statut | " + " | ".join(SOCIETES) + " | Total |",
        "|---|---|---|---|---|",
    ]
    for statut in sorted({s for _, s in compte}):
        par = [compte[(s, statut)] for s in SOCIETES]
        lignes.append(f"| {statut} | " + " | ".join(map(str, par)) + f" | {sum(par)} |")
    if motifs:
        lignes += ["", "## Motifs des réserves et des écartées", "", *motifs]
    return "\n".join(lignes) + "\n"


def main() -> int:
    parseur = argparse.ArgumentParser(description=__doc__)
    parseur.add_argument("--verifier", action="store_true")
    arguments = parseur.parse_args()
    texte = construire()
    if arguments.verifier:
        if not SORTIE.exists() or SORTIE.read_text(encoding="utf-8") != texte:
            print("tableau_des_taches.md n'est pas à jour : relancer le script", file=sys.stderr)
            return 1
        return 0
    SORTIE.write_text(texte, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
