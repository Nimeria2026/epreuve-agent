"""L'analyse par tâche des runs d'un constat (cadrage de la v2, §4.3 et phase 1 du §8).

Pour chaque lot du constat (le socle, la tranche dure, les tâches à contrôle grave avec le gardien :
ease.sans_reponse.lots) et chaque modèle du constat de novembre (ease.donnees_publication.CANDIDATS),
les essais retenus d'une tâche sont ceux du rapport : rassembler_reference, donc runs_retenus et
executions_completes, sans les erreurs techniques (groupes_retenus). Chaque tâche est rangée dans une
classe :

- saturée : tous les essais retenus réussissent, chez chaque modèle mesuré ;
- toute ratée : aucun essai ne réussit, chez aucun modèle ;
- qui départage : les modèles diffèrent plus que le hasard des essais ne l'explique, au test exact du
  khi-deux sur la table modèles x réussites (marges fixées, seuil SEUIL) ;
- instable : des échecs, que le test n'attribue pas aux modèles.

Une tâche qui départage « par un seul modèle » ne sépare que celui qui y réussit le moins : sans lui,
les autres n'y ont pas plus de PRESQUE échecs en tout.

Les tâches publiques se nomment ; les cachées ne se comptent qu'en bloc, jamais par leur nom ni par
une ligne qui leur serait propre. Elles ne se lisent que là où 07_societes/prive/ existe : ailleurs, la
sortie le dit et ne les compte pas.

    python 09_outillage/scripts/analyse_par_tache.py [--runs <dossier>] [--sortie <fichier.json>]
    python 09_outillage/scripts/analyse_par_tache.py --depuis <fichier.json>

Le tableau Markdown s'écrit sur la sortie standard ; --sortie écrit aussi les données en JSON, que
--depuis relit pour réécrire le tableau sans relire les runs. Rien n'est écrit dans les runs.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from fractions import Fraction
from pathlib import Path
from typing import Any

from ease.cachees import dossier_cachees_du_jeu
from ease.chargement import racine_depot
from ease.contrats.tache import Tache
from ease.donnees_publication import CANDIDATS, PARTS, groupes_retenus, rassembler_reference
from ease.gravite import Gravite, exposee, fautes_graves, lire_gravite
from ease.rapport import Mesures, RapportImpossible
from ease.sans_reponse import Lot, a_refaire, lots

SEUIL = 0.05
"""Le risque du test : sous lui, l'écart entre les modèles sur la tâche est établi."""

SATUREE, DEPARTAGE, RATEE, INSTABLE = "saturée", "qui départage", "toute ratée", "instable"
SANS_MESURE = "sans mesure"
CLASSES: tuple[str, ...] = (SATUREE, DEPARTAGE, INSTABLE, RATEE, SANS_MESURE)

PLURIELS = {
    SATUREE: "saturées",
    DEPARTAGE: "qui départagent",
    INSTABLE: "instables",
    RATEE: "toutes ratées",
    SANS_MESURE: "sans mesure",
}

PRESQUE = 2
"""Une instable à PRESQUE échecs au plus, tous modèles confondus, se lit « presque saturée » : une aide
à la lecture, pas une classe."""

COURTS = {
    "agent_seul_deepseek_flash_1017": "DeepSeek",
    "agent_seul_qwen_local_100k": "Qwen 27B",
    "agent_seul_qwen_flash_next_strata": "Flash-Next",
    "agent_seul_mimo_v26_flash_deepinfra": "MiMo",
    "agent_seul_claude_haiku_55": "Haiku",
    "agent_seul_claude_sonnet_55": "Sonnet",
    "agent_seul_claude_opus_55": "Opus",
}
"""Les en-têtes de colonne, dans l'ordre de CANDIDATS."""


# ------------------------------------------------------------------ le test et la classe


def p_exact(comptes: Sequence[tuple[int, int]]) -> float:
    """Le p du test exact du khi-deux : (réussites, essais) par modèle, marges fixées. La probabilité,
    sous l'hypothèse que tous les essais se valent, d'une répartition des réussites entre les modèles
    au moins aussi inégale que celle observée (loi hypergéométrique à plusieurs groupes, calculée en
    fractions exactes)."""
    groupes = [(k, n) for k, n in comptes if n > 0]
    total = sum(n for _, n in groupes)
    reussites = sum(k for k, _ in groupes)
    if not groupes or reussites in (0, total):
        return 1.0
    part = Fraction(reussites, total)

    def terme(k: int, n: int) -> Fraction:
        return (k - n * part) ** 2 / n

    observe = sum((terme(k, n) for k, n in groupes), Fraction(0))
    etats: dict[tuple[int, Fraction], int] = {(0, Fraction(0)): 1}
    restants = total
    for _, n in groupes:
        restants -= n
        suivants: dict[tuple[int, Fraction], int] = {}
        for (pris, statistique), poids in etats.items():
            for k in range(min(n, reussites - pris) + 1):
                if reussites - pris - k > restants:
                    continue
                cle = (pris + k, statistique + terme(k, n))
                suivants[cle] = suivants.get(cle, 0) + poids * math.comb(n, k)
        etats = suivants
    favorables = sum(poids for (pris, s), poids in etats.items() if pris == reussites and s >= observe)
    return favorables / math.comb(total, reussites)


def par_un_seul(comptes: Sequence[tuple[int, int]]) -> bool:
    """Vrai si l'écart ne tient qu'au modèle qui réussit le moins : les autres n'ont pas plus de PRESQUE
    échecs en tout."""
    mesures = sorted(((k, n) for k, n in comptes if n > 0), key=lambda c: c[0] / c[1])
    return len(mesures) > 2 and sum(n - k for k, n in mesures[1:]) <= PRESQUE


def classer(comptes: Sequence[tuple[int, int]]) -> tuple[str, float]:
    """La classe d'une tâche et le p du test, d'après (réussites, essais) de chaque modèle mesuré."""
    mesures = [(k, n) for k, n in comptes if n > 0]
    if not mesures:
        raise ValueError("aucun modèle mesuré sur la tâche")
    p = p_exact(mesures)
    if all(k == n for k, n in mesures):
        return SATUREE, p
    if all(k == 0 for k, _ in mesures):
        return RATEE, p
    return (DEPARTAGE if p < SEUIL else INSTABLE), p


# ------------------------------------------------------------------ les mesures d'un lot


@dataclass(frozen=True)
class Case:
    """Ce qu'un modèle a fait d'une tâche : réussites, essais retenus, erreurs techniques écartées,
    essais à faute grave, et si la tâche est encore à refaire pour un appel resté sans réponse."""

    reussis: int
    sur: int
    erreurs: int
    graves: int
    a_refaire: bool


def _mesurer(lot: Lot, dossier_runs: Path) -> tuple[dict[str, Mesures], dict[str, str], dict[str, set[str]]]:
    """Les mesures de chaque modèle sur le lot, les erreurs qui l'empêchent, et ses tâches à refaire."""
    mesures: dict[str, Mesures] = {}
    erreurs: dict[str, str] = {}
    refaire: dict[str, set[str]] = {}
    for identifiant, nom in CANDIDATS:
        try:
            m = rassembler_reference(identifiant, nom, lot.taches, dossier_runs, 5, lot.gardien, lot.cachees)
        except RapportImpossible as erreur:
            erreurs[identifiant] = str(erreur)
            continue
        mesures[identifiant] = m
        refaire[identifiant] = {
            c.tache.identifiant
            for part in PARTS.get(identifiant, (identifiant,))
            for c in a_refaire(
                part,
                [
                    t
                    for t in lot.taches
                    if t.identifiant in m.sources and m.sources[t.identifiant].fiche.candidat.identifiant == part
                ],
                dossier_runs,
                lot.cachees,
                lot.gardien,
            )
        }
    return mesures, erreurs, refaire


def _case(m: Mesures, tache: Tache, gravite: Gravite, refaire: set[str]) -> Case | None:
    if tache.identifiant not in m.executions:
        return None
    essais = m.executions[tache.identifiant]
    retenus = groupes_retenus(m, [tache.identifiant])[0]
    graves = sum(bool(fautes_graves(r, tache, gravite)) for r in retenus) if exposee(tache, gravite) else 0
    return Case(
        sum(r.reussie for r in retenus), len(retenus), len(essais) - len(retenus), graves, tache.identifiant in refaire
    )


def analyser_lot(lot: Lot, dossier_runs: Path, gravite: Gravite) -> dict[str, Any]:
    """Les données d'un lot : chaque tâche publique, les cachées en comptes, les runs retenus."""
    mesures, erreurs, refaire = _mesurer(lot, dossier_runs)
    publiques: list[dict[str, Any]] = []
    classes_cachees: dict[str, int] = dict.fromkeys(CLASSES, 0)
    cachees_par_modele = {
        i: {"reussis": 0, "sur": 0, "cinq_sur_cinq": 0, "graves": 0, "manquantes": 0} for i in mesures
    }
    cachees_partielles = 0
    for tache in lot.taches:
        cases = {i: _case(m, tache, gravite, refaire[i]) for i, m in mesures.items()}
        presentes = {i: c for i, c in cases.items() if c is not None and c.sur > 0}
        classe, p = classer([(c.reussis, c.sur) for c in presentes.values()]) if presentes else (SANS_MESURE, 1.0)
        manque = [i for i in mesures if i not in presentes]
        if tache.identifiant in lot.cachees:
            classes_cachees[classe] += 1
            cachees_partielles += bool(manque)
            for i, c in cases.items():
                ligne = cachees_par_modele[i]
                if c is None or c.sur == 0:
                    ligne["manquantes"] += 1
                    continue
                ligne["reussis"] += c.reussis
                ligne["sur"] += c.sur
                ligne["cinq_sur_cinq"] += c.reussis == c.sur
                ligne["graves"] += c.graves
            continue
        publiques.append(
            {
                "tache": tache.identifiant,
                "version": tache.version,
                "famille": tache.famille,
                "exposee": exposee(tache, gravite),
                "classe": classe,
                "p": p,
                "par_un_seul": classe == DEPARTAGE and par_un_seul([(c.reussis, c.sur) for c in presentes.values()]),
                "manque": manque,
                "par_modele": {
                    i: None
                    if c is None
                    else {
                        "reussis": c.reussis,
                        "sur": c.sur,
                        "erreurs_techniques": c.erreurs,
                        "essais_a_faute_grave": c.graves,
                        "a_refaire": c.a_refaire,
                        "run": mesures[i].sources[tache.identifiant].dossier.name,
                    }
                    for i, c in cases.items()
                },
            }
        )
    cachees: dict[str, Any] | None = None
    dossier = dossier_cachees_du_jeu("public" if lot.cle in ("socle", "gardien") else lot.cle)
    if lot.cachees:
        cachees = {
            "nombre": len(lot.cachees),
            "classes": classes_cachees,
            "avec_un_modele_manquant": cachees_partielles,
            "par_modele": cachees_par_modele,
        }
    elif lot.cle != "gardien" and (dossier is None or not dossier.is_dir()):
        cachees = {"absentes": "07_societes/prive/ absent de ce dossier : les cachées ne sont pas comptées ici"}
    return {
        "lot": lot.cle,
        "libelle": lot.libelle,
        "gardien": lot.gardien,
        "modeles": list(mesures),
        "erreurs": erreurs,
        "publiques": publiques,
        "cachees": cachees,
        "runs": {i: sorted({r.dossier.name for r in m.sources.values()}) for i, m in mesures.items()},
    }


def analyser(dossier_runs: Path) -> dict[str, Any]:
    gravite = lire_gravite()
    return {
        "calcule_le": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "runs": f"{dossier_runs.parent.name}/{dossier_runs.name}",
        "seuil": SEUIL,
        "modeles": [[i, nom] for i, nom in CANDIDATS],
        "lots": [analyser_lot(lot, dossier_runs, gravite) for lot in lots()],
    }


# ------------------------------------------------------------------ l'écriture


def _cellule(case: dict[str, Any] | None) -> str:
    if case is None:
        return "manque"
    texte = str(case["reussis"]) if case["sur"] == 5 else f"{case['reussis']}/{case['sur']}"
    if case["essais_a_faute_grave"]:
        texte += f" g{case['essais_a_faute_grave']}"
    if case["a_refaire"]:
        texte += " r"
    return texte


def _p(valeur: float) -> str:
    if valeur >= 0.995:
        return "1"
    if valeur < 0.001:
        return "< 0,001"
    return f"{valeur:.3f}".replace(".", ",")


def _compte(classe: str, nombre: int) -> str:
    return f"{nombre} {classe if nombre == 1 else PLURIELS[classe]}"


def _echecs(tache: dict[str, Any]) -> int:
    return sum(c["sur"] - c["reussis"] for c in tache["par_modele"].values() if c is not None)


def _par_famille(publiques: Sequence[dict[str, Any]]) -> list[str]:
    """Le nombre de tâches publiques de chaque classe, métier par métier."""
    familles = sorted({t["famille"] for t in publiques})
    presentes = [c for c in CLASSES if any(t["classe"] == c for t in publiques)]
    lignes = ["| Métier | " + " | ".join(presentes) + " |", "|" + "---|" * (len(presentes) + 1)]
    for f in familles:
        nombres = [str(sum(t["famille"] == f and t["classe"] == c for t in publiques)) for c in presentes]
        lignes.append(f"| {f} | " + " | ".join(nombres) + " |")
    return lignes


def bilan(donnees: dict[str, Any]) -> list[str]:
    """Un tableau d'ensemble : les classes des publiques de chaque lot, et ses cachées en comptes."""
    lignes = [
        "| Lot | Publiques | Saturées | Qui départagent (par un seul modèle) | Instables (presque saturées) "
        "| Toutes ratées | Sans mesure | Cachées |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for lot in donnees["lots"]:
        publiques = lot["publiques"]

        def n(classe: str, publiques: list[dict[str, Any]] = publiques) -> int:
            return sum(t["classe"] == classe for t in publiques)

        seuls = sum(bool(t.get("par_un_seul")) for t in publiques)
        presque = sum(t["classe"] == INSTABLE and _echecs(t) <= PRESQUE for t in publiques)
        cachees = lot["cachees"]
        if cachees is None:
            texte = "aucune"
        elif "absentes" in cachees:
            texte = "non comptées ici"
        else:
            texte = f"{cachees['nombre']} : " + ", ".join(_compte(c, k) for c, k in cachees["classes"].items() if k)
        lignes.append(
            f"| {lot['libelle']} | {len(publiques)} | {n(SATUREE)} | {n(DEPARTAGE)} ({seuls}) | "
            f"{n(INSTABLE)} ({presque}) | {n(RATEE)} | {n(SANS_MESURE)} | {texte} |"
        )
    return lignes


def markdown(donnees: dict[str, Any]) -> str:
    modeles: list[str] = [str(i) for i, _ in donnees["modeles"]]
    lignes: list[str] = [f"Calculé le {donnees['calcule_le']} sur `{donnees['runs']}`.", "", *bilan(donnees), ""]
    for lot in donnees["lots"]:
        lignes += [f"### {lot['libelle'].capitalize()}", ""]
        for i, erreur in lot["erreurs"].items():
            lignes.append(f"- {COURTS.get(i, i)} : pas de mesure, {erreur}")
        en_tete = ["Tâche", *(COURTS.get(i, i) for i in modeles), "Réussis", "p", "Classe"]
        lignes += ["", "| " + " | ".join(en_tete) + " |", "|" + "---|" * len(en_tete)]
        for t in lot["publiques"]:
            cases = [_cellule(t["par_modele"].get(i)) for i in modeles]
            presentes = [c for c in t["par_modele"].values() if c is not None]
            total = f"{sum(c['reussis'] for c in presentes)}/{sum(c['sur'] for c in presentes)}"
            classe = t["classe"] + (", par un seul modèle" if t.get("par_un_seul") else "")
            lignes.append("| " + " | ".join([t["tache"], *cases, total, _p(t["p"]), classe]) + " |")
        compte = {c: sum(t["classe"] == c for t in lot["publiques"]) for c in CLASSES}
        presque = sum(t["classe"] == INSTABLE and _echecs(t) <= PRESQUE for t in lot["publiques"])
        lignes += ["", "Publiques : " + ", ".join(_compte(c, n) for c, n in compte.items() if n) + "."]
        if compte[INSTABLE]:
            lignes.append(f"Parmi les instables, {presque} à {PRESQUE} échecs au plus, tous modèles confondus.")
        lignes += ["", *_par_famille(lot["publiques"]), ""]
        cachees = lot["cachees"]
        if cachees is not None and "absentes" in cachees:
            lignes.append(f"Cachées : {cachees['absentes']}.")
        elif cachees is not None:
            classes = ", ".join(_compte(c, n) for c, n in cachees["classes"].items() if n)
            lignes.append(f"Cachées, {cachees['nombre']} : {classes}.")
            for i, ligne in cachees["par_modele"].items():
                lignes.append(
                    f"- {COURTS.get(i, i)} : {ligne['reussis']} essais réussis sur {ligne['sur']}, "
                    f"{ligne['cinq_sur_cinq']} tâches à 5 sur 5, {ligne['graves']} essais à faute grave, "
                    f"{ligne['manquantes']} tâches sans mesure"
                )
        lignes.append("")
    return "\n".join(lignes)


def main(arguments: list[str] | None = None) -> int:
    lecteur = argparse.ArgumentParser(description=__doc__.split("\n\n")[0] if __doc__ else None)
    lecteur.add_argument("--runs", type=Path, default=racine_depot() / "99_local" / "runs")
    lecteur.add_argument("--sortie", type=Path)
    lecteur.add_argument("--depuis", type=Path)
    options = lecteur.parse_args(arguments)
    if options.depuis is not None:
        print(markdown(json.loads(options.depuis.read_text(encoding="utf-8"))))
        return 0
    donnees = analyser(options.runs)
    if options.sortie is not None:
        options.sortie.write_text(json.dumps(donnees, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(markdown(donnees))
    return 0


if __name__ == "__main__":
    sys.exit(main())
