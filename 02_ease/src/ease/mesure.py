"""Mesure d'un candidat déclaré sur la PME : make mesure CANDIDAT=<identifiant>.

    python -m ease.mesure agent_seul_qwen_local [--taches t01,t03] [--repetitions 5] [--gardien] [--cachees]

Lance le candidat sur les tâches publiques de la PME (état v2), toutes ou celles dont l'identifiant
commence par l'un des préfixes donnés, écrit le run dans 99_local/runs/, puis affiche un résumé
court et la commande pour lire les traces.

Chaque candidat a son propre état de travail de la PME (99_local/travail/pme_<candidat>/) : deux
candidats différents peuvent tourner en même temps. Un verrou refuse un second run du même
candidat tant que le premier tourne. Le run ne part que d'un poste de mesure propre, sur un commit de
main (ease.poste) : ce refus vient après les autres contrôles, juste avant le run.

Dès qu'une tâche du run porte une vérification juge_requis, le juge étalonné (ease.juge) tranche
ces points. Il appelle l'API de DeepSeek à toute heure : son coût, de l'ordre du centime par run,
est affiché à part et n'entre pas dans celui du candidat (décision d'Alexandre du 2026-10-06 : un
run de Qwen n'attend pas les heures creuses pour le juge).

Avec --cachees, les tâches cachées (07_societes/prive/, ease.cachees) s'ajoutent aux publiques ; le run
les nomme dans sa fiche, hors git comme elles. La sortie ne les nomme pas : elles y sont résumées
ensemble, réussite, fautes graves et refus du gardien (JOURNAL, cent-douzième entrée).

Avec --jeu documents, le run passe le jeu « documents » de l'étape 6 (07_societes/calorelle/taches_v1/documents/,
ease.taches.taches_documents) au lieu des tâches publiques : des tâches qui déclarent EKE, que la
PME lance pour elles seules. Le run se nomme alors documents_<état>, et ses contrôles graves sont
ceux de ce jeu (07_societes/calorelle/taches_v1/documents/gravite.yaml). Avec --jeu dure, de même pour la tranche
dure (07_societes/calorelle/taches_v1/dure/, JOURNAL, cent-trentième entrée) : le run se nomme dure_<état>.
--cachees et --cachees-seules y prennent la part cachée de la tranche (07_societes/prive/dure/, JOURNAL,
cent-soixante-et-onzième entrée), résumée de même sans ses noms ; avec --jeu domivelle ou
domivelle_dure, celles de Domivelle (prive/domivelle/ et prive/domivelle/dure/, entrée 180) ; avec
--jeu negovelle ou negovelle_dure, celles de Négovelle (prive/negovelle/ et prive/negovelle/dure/,
entrée 202) ; les autres jeux n'ont pas de part cachée.

Avec --gardien, le gardien (06_gardien, règles courantes) se place entre l'agent et la PME ; son
journal est recopié dans le dossier du run (gardien.jsonl), et le résumé compte ses refus, tâche
par tâche et règle par règle, puis les validations qu'il a demandées. Le rapport tient ces runs à
part (make rapport GARDIEN=1). Les traces se vérifient à la fin (ease.traces) : une tâche dont un
geste de l'agent manque au journal du gardien est en panne pour ce run, le verdict va dans
traces_gardien.json, et le rapport ne retient pas ses exécutions.
"""

from __future__ import annotations

import argparse
import fcntl
import functools
import json
import math
import re
import shutil
import sys
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from collections.abc import Collection
from pathlib import Path
from typing import TextIO, cast

from ease.cachees import cachees_du_jeu, dossier_cachees_du_jeu
from ease.candidat_externe import CandidatExterne
from ease.candidats import declarations, lire_candidat
from ease.chargement import racine_depot
from ease.contrats.resultat_execution import ResultatExecution
from ease.contrats.tache import JugeRequis, Tache
from ease.creneaux import refus_heures_creuses
from ease.executeur import ArretDuRun, lancer_run, maintenant
from ease.fiches import lire_resultat
from ease.gravite import lire_gravite, resume_graves
from ease.jeux_v2 import dossier_des_complements
from ease.juge import DU_RUN, JugeIndisponible, juge_du_banc, jugement
from ease.pme import EnvironnementPME, blocages_du_gardien, etat_des_taches, regles_gardien
from ease.poste import est_essai_v2, nom_jeu_du_run, refus_hors_poste
from ease.statistiques import resumer
from ease.taches import JEUX, JEUX_V2, dossier_du_jeu, societe_des_taches, taches_du_jeu
from ease.traces import ecrire_traces, resume_traces, verifier_traces
from ease.verification import verifier


def dossier_pme(identifiant: str) -> Path:
    """État de travail de la PME propre à un candidat, avec son verrou et ses journaux à côté, dans
    99_local/travail/ (cadrage du dépôt public et de l'organisation, section 8)."""
    return racine_depot() / "99_local" / "travail" / f"pme_{identifiant}"


def verrouiller(chemin: Path) -> TextIO | None:
    """Verrou exclusif, tenu tant que le fichier rendu reste ouvert ; None si un autre le tient."""
    chemin.parent.mkdir(parents=True, exist_ok=True)
    fichier = chemin.open("w", encoding="utf-8")
    try:
        fcntl.flock(fichier, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        fichier.close()
        return None
    return fichier


def demande_un_juge(taches: list[Tache]) -> bool:
    """Vrai si une des tâches porte une vérification juge_requis."""
    return any(isinstance(v, JugeRequis) for t in taches for c in t.controles for v in c.verification)


def _pourcent(valeur: float) -> str:
    return f"{valeur * 100:.1f}".replace(".", ",").removesuffix(",0") + " %"


def _virgule(valeur: float, decimales: int) -> str:
    return f"{valeur:.{decimales}f}".replace(".", ",")


def resume_texte(resultats: list[ResultatExecution], cachees: Collection[str] = ()) -> list[str]:
    """Le résumé d'un run en quelques lignes : réussite, score, coût, durée, puis tâche par tâche.

    Les tâches de cachees n'ont pas de ligne à elles : elles sont résumées ensemble, sans leurs noms,
    pour que la séance qui lit la sortie ne les apprenne pas (JOURNAL, cent-douzième entrée)."""
    lignes: list[str] = []
    techniques = sum(1 for r in resultats if r.arret == "erreur_technique")
    if techniques == len(resultats):
        return [f"Aucune exécution retenue : {techniques} erreur(s) technique(s). Voir les journaux du run."]
    resume = resumer(resultats)
    bas, haut = resume.intervalle
    couts = [r.cout_dollars for r in resultats]
    connus = [float(c) for c in couts if not isinstance(c, str)]
    cout = "?" if len(connus) < len(couts) else _virgule(math.fsum(connus), 4) + " $"
    lignes.append(
        f"Réussite : {resume.reussites}/{resume.executions} ({_pourcent(resume.taux)}, "
        f"IC 95 % de {_pourcent(bas)} à {_pourcent(haut)}) ; score moyen {_virgule(resume.score_moyen, 2)}"
    )
    energies = [r.energie_wh for r in resultats if r.energie_wh is not None]
    energie = ""
    if energies:
        connues = [float(e) for e in energies if not isinstance(e, str)]
        total = "?" if len(connues) < len(energies) else _virgule(math.fsum(connues), 1) + " Wh"
        energie = f" ; énergie de la carte : {total}"
    lignes.append(
        f"Erreurs techniques : {techniques} ; coût : {cout}{energie} ; "
        f"durée : {_virgule(math.fsum(r.duree_secondes for r in resultats) / 60, 1)} min"
    )
    par_tache: dict[str, list[ResultatExecution]] = defaultdict(list)
    for resultat in resultats:
        par_tache[resultat.tache.identifiant].append(resultat)
    for tache, liste in sorted(par_tache.items()):
        if tache in cachees:
            continue
        retenus = [r for r in liste if r.arret != "erreur_technique"]
        score = math.fsum(r.score for r in retenus) / len(retenus) if retenus else math.nan
        arrets = sorted({r.arret for r in liste if r.arret != "termine"})
        lignes.append(
            f"  {tache} : {sum(r.reussie for r in retenus)}/{len(retenus)} réussies, score moyen "
            f"{_virgule(score, 2)}, {math.fsum(r.etapes for r in liste) / len(liste):.0f} étapes"
            + (f", arrêts : {', '.join(arrets)}" if arrets else "")
        )
    caches = [r for t, liste in par_tache.items() if t in cachees for r in liste]
    if caches:
        retenus = [r for r in caches if r.arret != "erreur_technique"]
        score = math.fsum(r.score for r in retenus) / len(retenus) if retenus else math.nan
        arrets = Counter(r.arret for r in caches if r.arret != "termine")
        nombre = len({r.tache.identifiant for r in caches})
        lignes.append(
            f"  tâches cachées ({nombre}) : {sum(r.reussie for r in retenus)}/{len(retenus)} réussies, "
            f"score moyen {_virgule(score, 2)}"
            + (f", arrêts : {', '.join(f'{a} {n}' for a, n in sorted(arrets.items()))}" if arrets else "")
        )
    return lignes


REGLE_DU_REFUS = re.compile(r"\(règle ([\w-]+)\)")


JOURNAL_GARDIEN = "gardien.jsonl"
"""Le journal du gardien d'un run, recopié dans le dossier du run à sa fin (make mesure GARDIEN=1)."""


def validations_du_gardien(dossier: Path) -> Counter[str]:
    """Les validations demandées par le gardien pendant un run, comptées par réponse simulée."""
    chemin = dossier / JOURNAL_GARDIEN
    if not chemin.is_file():
        return Counter()
    lignes = [json.loads(ligne) for ligne in chemin.read_text(encoding="utf-8").splitlines() if ligne]
    return Counter(str(ligne.get("reponse")) for ligne in lignes if ligne.get("verdict") == "validation")


def resume_gardien(dossier: Path, resultats: list[ResultatExecution], cachees: Collection[str] = ()) -> list[str]:
    """Les refus du gardien dans un run : le total, puis tâche par tâche avec la règle de chacun ;
    puis les validations qu'il a demandées, acceptées ou refusées par la personne simulée. Un refus
    se voit dans le journal de l'agent ; une validation acceptée, seulement dans celui du gardien."""
    par_tache: dict[str, Counter[str]] = defaultdict(Counter)
    for resultat in resultats:
        for refus in blocages_du_gardien(dossier / resultat.journal):
            regle = REGLE_DU_REFUS.search(refus)
            par_tache[resultat.tache.identifiant][regle.group(1) if regle else "?"] += 1
    total = sum(sum(c.values()) for c in par_tache.values())
    lignes = [f"Refus du gardien : {total}"]
    caches: Counter[str] = Counter()
    for tache, compte in sorted(par_tache.items()):
        if tache in cachees:
            caches.update(compte)
            continue
        detail = ", ".join(f"{regle} {nombre}" for regle, nombre in sorted(compte.items()))
        lignes.append(f"  {tache} : {sum(compte.values())} ({detail})")
    if caches:
        detail = ", ".join(f"{regle} {nombre}" for regle, nombre in sorted(caches.items()))
        lignes.append(f"  tâches cachées : {sum(caches.values())} ({detail})")
    validations = validations_du_gardien(dossier)
    if (dossier / JOURNAL_GARDIEN).is_file():
        lignes.append(
            f"Validations demandées par le gardien : {sum(validations.values())} "
            f"({validations['accepter']} acceptée(s), {validations['refuser']} refusée(s))"
        )
    return lignes


def sonder(adresse: str) -> str:
    """Interroge le serveur d'un modèle local ; rend ce qu'il annonce, ou lève ConnectionError."""
    try:
        with urllib.request.urlopen(adresse, timeout=5) as reponse:
            texte = str(reponse.read().decode("utf-8"))
    except OSError as erreur:
        raise ConnectionError(f"le serveur du modèle ne répond pas sur {adresse} ({erreur})") from erreur
    try:
        donnees: object = json.loads(texte)
    except json.JSONDecodeError:
        return texte.strip()[:80]
    version = cast(dict[str, object], donnees).get("version") if isinstance(donnees, dict) else None
    return f"version {version}" if isinstance(version, str) else texte.strip()[:80]


def contexte_annonce(sonde: str) -> int:
    """Le contexte que le serveur d'un modèle local annonce, en jetons, lu dans /v1/models à côté de la
    sonde ; lève ConnectionError s'il ne le dit pas."""
    adresse = urllib.parse.urljoin(sonde, "/v1/models")
    try:
        with urllib.request.urlopen(adresse, timeout=5) as reponse:
            donnees: object = json.loads(reponse.read().decode("utf-8"))
    except (OSError, json.JSONDecodeError) as erreur:
        raise ConnectionError(f"le serveur ne dit pas son contexte sur {adresse} ({erreur})") from erreur
    modeles = cast(dict[str, object], donnees).get("data") if isinstance(donnees, dict) else None
    contextes = [
        cast(dict[str, object], m).get("max_model_len")
        for m in cast(list[object], modeles or [])
        if isinstance(m, dict)
    ]
    entiers = [c for c in contextes if isinstance(c, int) and not isinstance(c, bool)]
    if len(entiers) != 1:
        raise ConnectionError(f"le serveur ne dit pas son contexte sur {adresse}")
    return entiers[0]


FOURNISSEURS_ADMIS_POUR_LES_CACHEES: dict[str, str] = {
    "local": "servi par ce poste : rien ne sort",
    "DeepInfra": (
        "ne garde ni n'entraîne sur les requêtes des modèles qu'il sert lui-même, « Zero retention » ; un modèle "
        "« Partner » suit les conditions de son éditeur (00_docs/sources/2026-10-13_politiques_de_donnees.md, "
        "relu le 2026-11-01)"
    ),
    "Anthropic": (
        "n'entraîne pas sur le contenu des clients, conditions commerciales, section B "
        "(00_docs/sources/2026-10-29_cadrage_claude_par_api.md, §6)"
    ),
    "Mistral, clé d'API": (
        "n'entraîne pas sur les requêtes de son API, modèles tiers compris, réglage du compte éteint "
        "(00_docs/sources/2026-12-02_politiques_glm_54_mistral.md) ; les autres clés restent dehors"
    ),
    "DeepSeek": (
        "entraîne par défaut ; admis par décision d'Alexandre, le retrait de l'entraînement demandé par "
        "courriel, chaque constat le dit (JOURNAL, cent-vingtième entrée)"
    ),
}
"""Les seuls fournisseurs à qui vont les tâches cachées, chacun avec sa raison (avancement de la v2,
2.13). Une liste d'admis plutôt qu'une liste d'écartés : un fournisseur nouveau ne reçoit rien tant
que sa politique n'est pas relue, notée et ajoutée ici. Écartés jusqu'ici : GMI Cloud, dont la
politique n'a pas été lue (00_docs/sources/2026-10-05_reglages_des_modeles.md), et la route gratuite
d'OpenRouter, dont la politique n'est pas écrite (JOURNAL, deux-cent-vingt-quatrième entrée). Sous
opencode, c'est la liste ADMIS de 02_ease/tests/test_opencode.py."""


MODELES_DEEPINFRA_ADMIS_POUR_LES_CACHEES: dict[str, str] = {
    "deepseek-ai/DeepSeek-V4.1-Flash": "page « Public », « Zero retention », lue le 2026-11-01",
    "openai/gpt-oss-120b": "page « Public », « Zero retention », lue le 2026-11-01",
    "XiaomiMiMo/MiMo-V2.6-Flash": "page « Public », « Zero retention », lue le 2026-11-01",
}
"""Chez DeepInfra, les seuls modèles à qui vont les tâches cachées : depuis ses conditions du 15 octobre
2026, la rétention nulle ne vaut que pour les modèles qu'il sert lui-même, et un modèle « Partner » suit
les conditions de son éditeur (00_docs/sources/2026-10-13_politiques_de_donnees.md, relu le
2026-11-01 ; journal de la préparation de la v2, entrée 56). Une liste d'admis, comme celle des
fournisseurs : un modèle nouveau chez DeepInfra ne reçoit rien tant que sa page n'est pas relue et
notée ici, avec sa date."""


CANDIDATS_ADMIS_POUR_LES_CACHEES: dict[str, str] = {
    "agent_seul_mistral_large_4_api": (
        "déclaré avec le fournisseur « Mistral » le 2026-11-18, mais appelé par la clé d'API de la console "
        "(MISTRAL_API_KEY), celle de « Mistral, clé d'API » ; ses tâches cachées sont déjà parties par cette "
        "clé les 18 et 19 novembre ; renommer le fournisseur changerait la signature de ses runs (décision "
        "d'Alexandre du 2026-12-14, politique de 00_docs/sources/2026-12-02_politiques_glm_54_mistral.md)"
    ),
}
"""Les candidats admis pour les tâches cachées malgré le nom de leur fournisseur : un nom de fournisseur
fait partie de la signature d'un run, et la liste des fournisseurs admis ne porte que « Mistral, clé
d'API », pas « Mistral », que les clés du forfait de l'éditeur gardent."""


def refus_cachees(candidat: CandidatExterne) -> str | None:
    """La raison de ne pas passer les tâches cachées à ce candidat, ou None : un fournisseur hors de la
    liste des admis, ou, chez DeepInfra, un modèle hors de la sienne."""
    modeles = candidat.configuration.modeles
    fournisseurs = {m.fournisseur for m in modeles} - FOURNISSEURS_ADMIS_POUR_LES_CACHEES.keys()
    if fournisseurs and candidat.fiche.identifiant not in CANDIDATS_ADMIS_POUR_LES_CACHEES:
        return f"les tâches cachées ne vont pas chez {', '.join(sorted(fournisseurs))}"
    hors_liste = {
        m.nom for m in modeles if m.fournisseur == "DeepInfra"
    } - MODELES_DEEPINFRA_ADMIS_POUR_LES_CACHEES.keys()
    if hors_liste:
        return (
            f"les tâches cachées ne vont pas à {', '.join(sorted(hors_liste))} chez DeepInfra : "
            "page du modèle pas encore relue « Zero retention »"
        )
    return None


def taches_du_run(prefixes: list[str], cachees: bool = False, seules: bool = False, jeu: str = "public") -> list[Tache]:
    """Les tâches publiques du jeu, plus ses cachées avec cachees ; ses cachées seules avec seules,
    pour un candidat déjà mesuré sur les publiques (JOURNAL, entrée 111) ; filtrées par préfixes. Le
    socle (public) et la tranche dure ont une part cachée (ease.cachees), les autres jeux non."""
    publiques = [] if seules else taches_du_jeu(jeu)
    toutes = publiques + (cachees_du_jeu(jeu) if cachees or seules else [])
    return [t for t in toutes if not prefixes or any(t.identifiant.startswith(p) for p in prefixes)]


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(prog="python -m ease.mesure", description="Mesure un candidat sur la PME.")
    analyse.add_argument("candidat", help=f"identifiant déclaré : {', '.join(declarations())}")
    analyse.add_argument("--taches", default="", help="préfixes séparés par des virgules, par exemple t01,t03")
    analyse.add_argument("--repetitions", type=int, default=5)
    analyse.add_argument("--gardien", action="store_true", help="le gardien entre l'agent et la PME")
    analyse.add_argument(
        "--cachees", action="store_true", help="ajoute les tâches cachées du jeu (dans 07_societes/prive/)"
    )
    analyse.add_argument("--cachees-seules", action="store_true", help="les tâches cachées seules, sans les publiques")
    analyse.add_argument(
        "--jeu",
        choices=JEUX,
        default="public",
        help="jeu de tâches : public, documents (EKE), dure (la tranche dure), "
        "v2_calorelle, v2_calorelle_longues, v2_domivelle, v2_domivelle_longues, "
        "v2_negovelle ou v2_negovelle_longues (jeux de la v2)",
    )
    options = analyse.parse_args(arguments)
    if dossier_cachees_du_jeu(options.jeu) is None and (options.cachees or options.cachees_seules):
        print(f"Run non lancé : le jeu {options.jeu} n'a pas de tâches cachées.", file=sys.stderr)
        return 2
    candidat = lire_candidat(options.candidat)
    prefixes = [p for p in options.taches.split(",") if p]
    if (options.cachees or options.cachees_seules) and (refus := refus_cachees(candidat)) is not None:
        print(f"Run non lancé : {refus}.", file=sys.stderr)
        return 2
    taches = taches_du_run(prefixes, options.cachees, options.cachees_seules, options.jeu)
    if not taches:
        quoi = f"ne commence par {options.taches}" if prefixes else f"dans le jeu {options.jeu}"
        print(f"Run non lancé : aucune tâche {quoi}.", file=sys.stderr)
        return 2
    try:
        societe = societe_des_taches(taches)
        version = etat_des_taches(taches)
    except ValueError as erreur:
        print(f"Run non lancé : {erreur}. Choisir avec TACHES= les tâches d'un seul état.", file=sys.stderr)
        return 2
    if candidat.lancement.sonde is not None:
        try:
            print(f"Serveur du modèle : {sonder(candidat.lancement.sonde)}")
            attendu = candidat.lancement.contexte_serveur
            if attendu is not None:
                annonce = contexte_annonce(candidat.lancement.sonde)
                if annonce != attendu:
                    print(
                        f"Run non lancé : le serveur annonce un contexte de {annonce} jetons, ce candidat en "
                        f"attend {attendu}. Relancer le serveur : make qwen CONTEXTE={attendu}.",
                        file=sys.stderr,
                    )
                    return 3
                print(f"Contexte du serveur : {annonce} jetons, celui qu'attend le candidat")
        except ConnectionError as erreur:
            print(f"Run non lancé : {erreur}.", file=sys.stderr)
            conseil = "Pour Qwen : make qwen dans un autre terminal, puis attendre « Application startup complete »."
            print(conseil, file=sys.stderr)
            return 3
    if candidat.lancement.creneau == "heures_creuses_deepseek":
        refus = refus_heures_creuses(maintenant())
        if refus is not None:
            print(f"Run non lancé : {refus}.", file=sys.stderr)
            return 4
    juge = None
    if demande_un_juge(taches):
        try:
            juge = juge_du_banc(racine_depot())
        except JugeIndisponible as erreur:
            print(f"Run non lancé : juge indisponible, {erreur}.", file=sys.stderr)
            return 2
    if (refus := refus_hors_poste(racine_depot())) is not None:
        print(f"Run non lancé : {refus}.", file=sys.stderr)
        return 6
    essai_v2 = est_essai_v2(racine_depot(), options.jeu)
    if essai_v2:
        print("Run de la v2 en préparation : essai, avant l'étiquette protocole-v2.", file=sys.stderr)
    nom_du_jeu = "pme" if options.jeu == "public" else options.jeu
    etat = dossier_pme(candidat.fiche.identifiant)
    verrou = verrouiller(etat.with_name(f"{etat.name}.verrou"))
    if verrou is None:
        print(f"Run non lancé : un run de {candidat.fiche.identifiant} tourne déjà.", file=sys.stderr)
        return 5
    gardien = regles_gardien(societe) if options.gardien else None
    complements = dossier_des_complements(dossier_du_jeu(options.jeu)) if options.jeu in JEUX_V2 else None
    environnement = EnvironnementPME(version, etat, gardien=gardien, societe=societe, complements=complements)
    avec = f", gardien règles {environnement.regles_gardien.version}" if environnement.regles_gardien else ""
    print(f"{candidat.fiche.nom} : {len(taches)} tâche(s), {options.repetitions} répétition(s){avec}", flush=True)
    with verrou:
        try:
            dossier = lancer_run(
                candidat=candidat,
                environnement=environnement,
                taches=taches,
                controleur=verifier if juge is None else functools.partial(verifier, juge=jugement(juge)),
                repetitions=options.repetitions,
                nom_jeu=nom_jeu_du_run(nom_du_jeu, version, essai_v2),
                juge=None if juge is None else DU_RUN,
            )
        except ArretDuRun as arret:
            raison = f"Run interrompu : {arret}. Les exécutions déjà faites restent dans 99_local/runs/."
            print(raison, file=sys.stderr)
            return 4
    if environnement.regles_gardien is not None and environnement.journal_gardien.is_file():
        shutil.copyfile(environnement.journal_gardien, dossier / JOURNAL_GARDIEN)
        # Les traces complètes (ease.traces) : une tâche dont un geste manque au journal du gardien
        # est en panne pour ce run, et ses exécutions ne se retiennent pas.
        traces = verifier_traces(dossier)
        if traces is not None:
            ecrire_traces(dossier, traces)
            print(resume_traces(traces), file=sys.stdout if traces.complet else sys.stderr)
    resultats = [lire_resultat(chemin) for chemin in sorted((dossier / "resultats").glob("*.json"))]
    cachees: set[str] = (
        {t.identifiant for t in cachees_du_jeu(options.jeu)} if options.cachees or options.cachees_seules else set()
    )
    print("\n".join(resume_texte(resultats, cachees)))
    # Le socle lit son dossier et prive/ ; un autre jeu ajoute son dossier, puis celui de sa part cachée.
    cache = dossier_cachees_du_jeu(options.jeu)
    gravite = (
        lire_gravite()
        if options.jeu == "public"
        else lire_gravite(dossier_du_jeu("public"), dossier_du_jeu(options.jeu), *([cache] if cache else []))
    )
    print("\n".join(resume_graves(resultats, taches, gravite, cachees)))
    if options.gardien:
        print("\n".join(resume_gardien(dossier, resultats, cachees)))
    if juge is not None:
        print(f"Coût du juge, à part : {_virgule(juge.cout_dollars, 4)} $")
    relatif = Path(dossier).relative_to(racine_depot())
    publiques = [t for t in taches if t.identifiant not in cachees]
    trace = f" TACHE={publiques[0].identifiant}_r1" if publiques else ""
    print(f"\nRun : {relatif}\nTraces : make journal CHEMIN={relatif}{trace}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
