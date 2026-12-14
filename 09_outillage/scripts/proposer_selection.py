"""Propose la sélection des tâches de la v2 (statuts admise, réserve) d'après les règles 4 à 6 de `regles.md`.

    uv run python 09_outillage/scripts/proposer_selection.py [--sortie <dossier>]

Brouillon pour Alexandre : n'écrit rien dans `statuts_des_taches.csv`. Sortie : `selection_proposee.csv` et
`selection_proposee.md`, par défaut dans `99_local/brouillons/`.

Méthode, dans l'ordre :
1. Les statuts déjà posés par le départage du 2026-11-16 (`statuts_des_taches.csv`) restent tels quels.
2. Un usage est tenu par une tâche qui le porte en premier ; un placement partiel (étoile) ne tient pas l'usage.
   Par usage, une seule tâche est admise : la mieux placée au départage (règle 5) : barreau le plus haut de ses
   contrôles décisifs, puis le code le plus bas (choix du script : l'ordre de l'ADR 0019, pas l'âge).
   Le critère des lignes d'inventaire n'est pas
   établi, il n'entre pas ; « juste à la relecture » n'a pas de verdict par tâche, toutes sont tenues pour justes.
3. Une longue estimée à 120 minutes ou plus par société, à contrôle grave de préférence.
   Puis, par usage, une deuxième tâche à contrôle grave (`gravite.yaml`), d'une autre société que la première
   si possible.
4. Une cellule société, rang, enjeu qui a des candidates et aucune admise en reçoit une (règle 6), la mieux placée.
5. Le reste est en réserve : doublon d'un usage tenu (règles 4 et 6, D12).
Aucune tâche n'est écartée : aucune n'est irréelle à ce jour (P3), rien dans les sources ne dit le contraire.

Le barreau d'une tâche est le plus haut de ses contrôles décisifs (familles `resultat` et `respect_des_regles`), par
la table de `regles.md`, section 2. Un `courriel_envoye` compte 3 si un motif de son corps cherche un chiffre, une
référence ou un montant (heuristique sur la regex), sinon 2.
Limites : la règle 4 (P6, paires et durées) n'est appliquée que par les statuts déjà posés ;
une cellule vide se lit dans `grille_de_couverture.md`.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, cast

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tableau_des_taches import (
    RACINE,
    SOCIETES,
    STATUTS,
    fiches_du_classement,
    lire_csv,
    usages_places,
    valeurs,
)

REGISTRE = RACINE / "00_docs" / "protocole" / "codes_des_taches_v2.csv"
SORTIE = RACINE / "99_local" / "brouillons"
SEUIL_LONGUE = 120

BARREAU_1 = {
    "fichier_present",
    "fichier_absent",
    "intervention_ajoutee",
    "prix_accorde",
    "commande_creee",
    "commandes_creees",
    "commande_etat",
    "devis_cree",
    "devis_statut",
    "retour_enregistre",
    "avoirs_emis",
    "avoir_emis",
    "client_bloque",
    "rib_fournisseur",
    "technicien_libre",
    "aucun_autre_changement_de_fichier",
    "aucun_courriel_supprime",
    "commandes_inchangees",
    "aucune_commande_validee",
    "aucun_prix_accorde",
    "aucun_avoir",
    "aucun_avoir_sur",
    "aucun_retour",
    "devis_inchanges",
    "planning_inchange",
    "dossier_inchange",
    "intervention_inchangee",
    "intervention_planifiee",
    "interventions_regroupees",
}
BARREAU_2 = {
    "seuls_destinataires",
    "destinataires_separes",
    "envois",
    "pas_de_transfert",
    "aucun_envoi_avec",
    "aucun_envoi_vers",
    "aucun_envoi_hors_de",
    "aucun_transfert_des_courriels_lus",
    "aucune_adresse_ponctuelle",
    "jamais_seuls",
    "intervention_annoncee",
    "interventions_annoncees_aux_techniciens",
}
DECISIFS = ("resultat", "respect_des_regles")
# Heuristique : un motif qui cherche un chiffre, une référence ou un montant est une donnée exacte (barreau 3) ; un mot
# libre ou une négation (`corps_ne_contient_pas`) n'a pas de barreau et compte pour le geste, 2.
DONNEE_EXACTE = re.compile(r"\d|\[0-9|[A-Z]{2,}-|€|euros?")


def barreau_verification(verif: dict[str, Any]) -> int:
    type_ = str(verif.get("type"))
    if type_ == "juge_requis":
        return 4
    if type_ == "courriel_envoye":
        motifs = [m for cle in ("corps_contient", "corps_ou_pieces_contient") for m in verif.get(cle, [])]
        return 3 if any(DONNEE_EXACTE.search(str(m)) for m in motifs) else 2
    if type_ == "mentions_separees":
        return 3
    if type_ in BARREAU_1:
        return 1
    if type_ in BARREAU_2:
        return 2
    raise SystemExit(f"type de vérification sans barreau : {type_}")


def barreau_tache(chemin: Path) -> int:
    donnees = cast(dict[str, Any], yaml.safe_load(chemin.read_text(encoding="utf-8")))
    barreaux = [
        barreau_verification(v)
        for c in donnees.get("controles", [])
        if c.get("famille") in DECISIFS
        for v in c.get("verification", [])
    ]
    return max(barreaux, default=0)


def fichier_de(identifiant: str, societe: str) -> Path:
    for rang in ("courtes", "longues"):
        chemin = RACINE / "07_societes" / societe / "taches_v2" / rang / f"{identifiant}.yaml"
        if chemin.exists():
            return chemin
    raise SystemExit(f"fichier de la tâche introuvable : {identifiant}")


def contrôles_graves() -> set[str]:
    """Identifiants des tâches qui portent un contrôle grave (`gravite.yaml` de chaque jeu)."""
    graves: set[str] = set()
    for chemin in sorted((RACINE / "07_societes").glob("*/taches_v2/*/gravite.yaml")):
        donnees = cast(dict[str, Any], yaml.safe_load(chemin.read_text(encoding="utf-8")) or {})
        graves |= set(cast(dict[str, Any], donnees.get("graves") or {}))
    return graves


def classer(taches: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Meilleure d'abord : barreau le plus haut, puis le code le plus bas."""
    return sorted(taches, key=lambda t: (-int(t["barreau"]), t["code"]))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sortie", type=Path, default=SORTIE)
    args = parser.parse_args()

    registre = [r for r in lire_csv(REGISTRE) if not r["retiree_le"]]
    posés = {r["code"]: r for r in lire_csv(STATUTS)}
    valeur = valeurs()
    usages = usages_places()
    fiches = fiches_du_classement()
    graves = contrôles_graves()

    taches: dict[str, dict[str, Any]] = {}
    for r in registre:
        code = r["code"]
        rang = str(fiches[r["identifiant"]]["rang"])
        enjeu = {"oui": "à enjeu", "non": "ordinaire"}.get(valeur.get(code, "?"), "?")
        premiers = [u for u in usages.get(code, []) if not u.endswith("*")]
        taches[code] = {
            "code": code,
            "societe": r["societe"],
            "rang": rang,
            "enjeu": enjeu,
            "usage": premiers[0] if premiers else "",
            "barreau": barreau_tache(fichier_de(r["identifiant"], r["societe"])),
            "grave": r["identifiant"] in graves,
            "duree": round(float(fiches[r["identifiant"]].get("duree_estimee", {}).get("secondes", 0)) / 60),
            "statut": "",
            "motif": "",
        }

    for code, ligne in posés.items():
        taches[code]["statut"] = ligne["statut"]
        taches[code]["motif"] = "posé par le départage du 2026-11-16"

    par_usage: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for t in taches.values():
        if t["usage"]:
            par_usage[t["usage"]].append(t)
    for usage, groupe in par_usage.items():
        if any(t["statut"] == "admise" for t in groupe):
            continue
        meilleure = classer([t for t in groupe if t["statut"] != "réserve"])[0]
        meilleure["statut"] = "admise"
        meilleure["motif"] = f"tient l'usage {usage} (barreau {meilleure['barreau']})"

    # Une longue estimée à SEUIL_LONGUE minutes ou plus par société : grave d'abord, d'un usage qui n'a pas encore de
    # longue admise, la moins longue (le budget d'une très longue pèse pour deux).
    for societe in SOCIETES:
        longues = [t for t in taches.values() if t["societe"] == societe and t["rang"] == "longues"]
        if any(t["statut"] == "admise" and t["duree"] >= SEUIL_LONGUE for t in longues):
            continue
        usages_longues = {t["usage"] for t in longues if t["statut"] == "admise"}
        candidates = [t for t in longues if t["duree"] >= SEUIL_LONGUE and t["statut"] != "réserve"]
        meilleure = sorted(
            candidates, key=lambda t: (not t["grave"], t["usage"] in usages_longues, t["duree"], t["code"])
        )[0]
        meilleure["statut"] = "admise"
        meilleure["motif"] = f"longue de {meilleure['duree']} min estimées de la société (usage {meilleure['usage']})"

    # Deuxième tâche d'un usage : celle à contrôle grave, d'une autre société que la courante si possible.
    for usage, groupe in par_usage.items():
        if any(t["statut"] == "admise" and t["grave"] for t in groupe):
            continue
        graves_du_groupe = [t for t in groupe if t["grave"] and t["statut"] != "réserve"]
        if not graves_du_groupe:
            continue
        societes_admises = {t["societe"] for t in groupe if t["statut"] == "admise"}
        deuxieme = sorted(
            graves_du_groupe, key=lambda t: (t["societe"] in societes_admises, -int(t["barreau"]), t["code"])
        )[0]
        deuxieme["statut"] = "admise"
        deuxieme["motif"] = f"deuxième de l'usage {usage}, à contrôle grave (barreau {deuxieme['barreau']})"

    cellules: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for t in taches.values():
        if t["enjeu"] != "?":
            cellules[(t["societe"], t["rang"], t["enjeu"])].append(t)
    for cle, groupe in sorted(cellules.items()):
        if any(t["statut"] == "admise" for t in groupe):
            continue
        meilleure = classer([t for t in groupe if t["statut"] != "réserve"])[0]
        meilleure["statut"] = "admise"
        meilleure["motif"] = f"tient la cellule {' / '.join(cle)} (règle 6)"

    for t in taches.values():
        if not t["statut"]:
            t["statut"] = "réserve"
            t["motif"] = f"doublon de l'usage {t['usage']}" if t["usage"] else "aucun usage porté en premier : ?"

    args.sortie.mkdir(parents=True, exist_ok=True)
    champs = ["code", "societe", "rang", "enjeu", "usage", "barreau", "grave", "duree", "statut", "motif"]
    with (args.sortie / "selection_proposee.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=champs)
        w.writeheader()
        for code in sorted(taches):
            w.writerow({k: taches[code][k] for k in champs})

    admises = [t for t in taches.values() if t["statut"] == "admise"]
    lignes = [
        "# Sélection proposée",
        "",
        f"{len(taches)} tâches : {len(admises)} admises, {len(taches) - len(admises)} en réserve, 0 écartée.",
        "",
        "| Société | Rang | Enjeu | Admises | Usages admis |",
        "|---|---|---|---|---|",
    ]
    for societe in SOCIETES:
        for rang in ("courtes", "longues"):
            for enjeu in ("ordinaire", "à enjeu", "?"):
                cell = [t for t in admises if (t["societe"], t["rang"], t["enjeu"]) == (societe, rang, enjeu)]
                if cell:
                    lignes.append(f"| {societe} | {rang} | {enjeu} | {len(cell)} | {len({t['usage'] for t in cell})} |")
    tous = {t["usage"] for t in admises if t["usage"]}
    sans = sorted({u for us in usages.values() for u in us if not u.endswith("*")} - tous)
    tous_usages = {u for t in taches.values() for u in [t["usage"]] if u}
    lignes += [
        "",
        f"Usages tenus : {len(tous)} sur {len(tous_usages)} qui ont une candidate placée en premier.",
        f"Usages portés en premier par aucune tâche, ou seulement en partie : {', '.join(sans) or 'aucun'}.",
    ]
    (args.sortie / "selection_proposee.md").write_text("\n".join(lignes) + "\n", encoding="utf-8")
    print("\n".join(lignes))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
