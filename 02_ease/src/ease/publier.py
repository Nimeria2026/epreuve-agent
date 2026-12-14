"""L'officiel d'une publication, dans 08_publications/<date>_<sujet>/ (cadrage du dépôt public et de
l'organisation, section 8 ; JOURNAL, entrée 284).

    make publier SUJET=constat [DATE=AAAA-MM-JJ]

Seul ce qu'un manifeste liste fonde un chiffre public. Le manifeste s'écrit ici, jamais à la main :

1. le code doit être commité, son commit dans main, et porter une étiquette du protocole ; le dossier
   de la publication ne doit pas exister, une publication ne se modifie jamais ;
2. les témoins passent sur les terrains de la publication, ou un passage conforme sur la même
   empreinte du code est repris ; un seul écart, et rien ne se publie ;
3. les données se calculent (ease.donnees_publication), et la liste des runs retenus en sort, avec
   leur rôle : socle, tranche, gardien, τ²-bench ; les runs des témoins s'y ajoutent ;
4. chaque run est copié réduit à ses tâches publiques, sans les journaux du candidat ; la part des
   autres tâches n'est donnée qu'en comptes, sans nom (cachees.json) ;
5. le manifeste donne, pour chaque run, son rôle, sa référence, son candidat, le contexte servi, son
   commit, sa signature et les empreintes du run entier et de sa copie.

La publication se construit dans 99_local/publication/, puis prend sa place d'un seul coup : une
publication interrompue reste un brouillon et n'entre jamais dans 08_publications.

Les témoins sont ceux des terrains de la publication (TERRAINS_DES_SUJETS), passés en parallèle ou
repris d'un passage conforme sur la même empreinte du code (ease.temoins.empreinte_du_code) ;
TEMOINS=neufs les repasse. Le manifeste dit d'où ils viennent (cadrage du 2026-10-28, alléger les
garde-fous, A1 et A2 ; JOURNAL, entrée 365).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import yaml

from ease.candidats import DOSSIER as DOSSIER_CANDIDATS
from ease.chargement import racine_depot
from ease.donnees_publication import DOSSIER_TAU2, donnees_constat, donnees_premier_post, donnees_video
from ease.instantane_tau2 import InstantaneImpossible, chemin_instantane
from ease.jouet import TACHES_JOUET
from ease.poste import est_nom_d_essai_v2
from ease.taches import JEUX, taches_du_jeu
from ease.textes_publies import TextesImpossibles, textes_controles

SUJETS = ("constat", "premier_post")

ROLES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("socle", "runs"), "socle"),
    (("runs",), "socle"),
    (("horizon", "runs"), "tranche"),
    (("graves", "runs_avec_gardien"), "gardien"),
)
"""Où les données nomment leurs runs, référence par référence, et le rôle de ces runs. Le premier post
nomme les siens à la racine ; τ²-bench se lit à part (runs_retenus)."""

ETIQUETTES = "protocole-*"
"""Les étiquettes git d'une version du protocole ; la plus proche du commit publié est citée."""

CHAMPS_SIGNATURE = ("configuration", "empreinte_prompts", "machine", "etat_pme", "repetitions", "regles_gardien")
"""Les champs d'une fiche de run que compare le rapport avant d'assembler des runs (rapport._signature) :
leur empreinte est la signature du run, sans la version renvoyée par le modèle, qui varie d'un appel
à l'autre."""

JOURNAL_DU_CANDIDAT = "_candidat.log"
"""Le suffixe des journaux du candidat : ce qu'il écrit lui-même, gardé dans l'atelier."""


class PublicationImpossible(Exception):
    """La publication ne se fait pas ; le message dit pourquoi."""


@dataclass
class Retenu:
    """Un run retenu par le calcul : son banc (runs ou runs_tau2), sa référence et ses rôles."""

    banc: str
    reference: str
    roles: set[str] = field(default_factory=set[str])


def _environnement_git() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")} | {"GIT_OPTIONAL_LOCKS": "0"}


def _git(*arguments: str, dans: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *arguments], cwd=dans, capture_output=True, text=True, env=_environnement_git(), check=False
    )


def verifier_code(racine: Path, tolere: Sequence[str] = ()) -> tuple[str, str]:
    """Le commit du code et l'étiquette du protocole qu'il porte ; refuse un code modifié, un commit
    hors de main, un commit sans étiquette du protocole (règle 4 de la section 8). tolere : les
    chemins écrits par la même sortie, que make sortie laisse passer entre ses deux publications."""
    modifications = _git("status", "--porcelain", "-z", "--untracked-files=all", dans=racine)
    if modifications.returncode != 0:
        raise PublicationImpossible(f"git status : {modifications.stderr.strip()}")
    restes = [
        entree
        for entree in modifications.stdout.split("\0")
        if entree.strip() and not (tolere and entree[3:].startswith(tuple(tolere)))
    ]
    if restes:
        raise PublicationImpossible(f"le code a {len(restes)} modification(s) non commitée(s) ; commiter d'abord")
    commit = _git("rev-parse", "HEAD", dans=racine).stdout.strip()
    if _git("merge-base", "--is-ancestor", "HEAD", "main", dans=racine).returncode != 0:
        raise PublicationImpossible(f"le commit {commit[:7]} n'est pas dans main")
    etiquette = _git("describe", "--tags", "--abbrev=0", "--match", ETIQUETTES, "HEAD", dans=racine)
    if etiquette.returncode != 0:
        raise PublicationImpossible(f"aucune étiquette {ETIQUETTES} avant le commit {commit[:7]}")
    return commit, etiquette.stdout.strip()


def dossier_principal(racine: Path) -> Path:
    """Le dossier de travail principal de l'atelier, même appelé depuis un poste de mesure : c'est là
    que la publication s'écrit, pour être commitée."""
    commun = _git("rev-parse", "--path-format=absolute", "--git-common-dir", dans=racine)
    if commun.returncode != 0:
        raise PublicationImpossible(f"git rev-parse : {commun.stderr.strip()}")
    return Path(commun.stdout.strip()).parent


def runs_retenus(donnees: dict[str, Any]) -> dict[str, Retenu]:
    """Les runs que nomment les données d'une publication, avec leur banc, leur référence et leurs rôles."""
    retenus: dict[str, Retenu] = {}

    def retenir(nom: str, banc: str, reference: str, role: str) -> None:
        retenu = retenus.setdefault(nom, Retenu(banc, reference))
        if (retenu.banc, retenu.reference) != (banc, reference):
            raise PublicationImpossible(f"le run {nom} est retenu pour deux références")
        retenu.roles.add(role)

    for chemin, role in ROLES:
        valeur: object = donnees
        for cle in chemin:
            valeur = cast(dict[str, object], valeur).get(cle) if isinstance(valeur, dict) else None
        if not isinstance(valeur, dict):
            continue
        for reference, noms in cast(dict[str, list[str]], valeur).items():
            for nom in noms:
                retenir(nom, "runs", reference, role)
    for reference, tau2 in cast(dict[str, dict[str, Any]], donnees.get("tau2", {})).items():
        for nom in cast(list[str], tau2["runs"]):
            retenir(nom, "runs_tau2", reference, "tau2")
    return retenus


def refuser_les_essais_v2(racine: Path, retenus: dict[str, Retenu]) -> None:
    """Refuse tout run retenu dont le nom de jeu porte la marque d'un essai v2 hors main (ease.poste) :
    il ne compte pas, et son commit n'est pas dans main."""
    essais: list[str] = []
    for nom, retenu in sorted(retenus.items()):
        chemin = racine / "99_local" / retenu.banc / nom / "fiche_de_run.json"
        if not chemin.is_file():
            continue  # un run introuvable est refusé plus loin, avec son message
        fiche = cast(dict[str, Any], json.loads(chemin.read_text(encoding="utf-8")))
        jeu = cast(dict[str, Any], fiche.get("jeu_taches") or {})
        if est_nom_d_essai_v2(str(jeu.get("nom", ""))):
            essais.append(nom)
    if essais:
        raise PublicationImpossible(
            f"essai v2 hors de main, qui ne compte pas et ne se publie pas : {', '.join(essais)}"
        )


def identifiants_publics() -> frozenset[str]:
    """Les tâches que tout le monde peut lire : celles des jeux publics et du jouet. Toute autre tâche
    d'un run de la PME est tenue pour cachée : la liste nomme ce qui peut sortir."""
    return frozenset(t.identifiant for jeu in JEUX for t in taches_du_jeu(jeu)) | {t.identifiant for t in TACHES_JOUET}


def empreinte_dossier(dossier: Path) -> str:
    """L'empreinte SHA-256 d'un dossier : chemin et contenu de chaque fichier, dans l'ordre des chemins."""
    somme = hashlib.sha256()
    for chemin in sorted(p for p in dossier.rglob("*") if p.is_file()):
        relatif = chemin.relative_to(dossier).as_posix()
        somme.update(f"{relatif}\0{hashlib.sha256(chemin.read_bytes()).hexdigest()}\n".encode())
    return f"sha256:{somme.hexdigest()}"


def empreinte_fichier(chemin: Path) -> str:
    """L'empreinte d'un fichier de la publication, pour que la page qui le lit sache qu'il n'a pas changé."""
    return f"sha256:{hashlib.sha256(chemin.read_bytes()).hexdigest()}"


def signature(fiche: dict[str, Any]) -> str:
    """L'empreinte de ce que le rapport compare entre deux runs avant de les assembler (CHAMPS_SIGNATURE)."""
    champs = {c: fiche.get(c) for c in CHAMPS_SIGNATURE}
    configuration = champs.get("configuration")
    if isinstance(configuration, dict):
        modeles = cast(list[dict[str, Any]], cast(dict[str, Any], configuration).get("modeles", []))
        champs["configuration"] = {
            **cast(dict[str, Any], configuration),
            "modeles": [{k: v for k, v in m.items() if k != "version_renvoyee"} for m in modeles],
        }
    texte = json.dumps(champs, sort_keys=True, ensure_ascii=False)
    return f"sha256:{hashlib.sha256(texte.encode()).hexdigest()}"


def contexte_servi(candidat: str) -> int | None:
    """Le contexte que la déclaration d'un candidat demande à son serveur : 102 400 ou 40 960 jetons
    pour les parts de Qwen ; aucun pour un candidat par API ou un témoin."""
    for dossier in (DOSSIER_CANDIDATS, DOSSIER_TAU2):
        chemin = dossier / f"{candidat}.yaml"
        if chemin.is_file():
            lancement = cast(dict[str, Any], yaml.safe_load(chemin.read_text(encoding="utf-8")))["lancement"]
            return cast(int | None, lancement.get("contexte_serveur"))
    return None


CHEMIN_DE_L_ATELIER = re.compile(rb"(?:/[^/\s\"\\]+){4}/Nimeria_poa")
"""Le chemin absolu de l'atelier sur le poste (quatre dossiers puis Nimeria_poa), tel qu'un message d'erreur
d'outil le laisse dans un journal ; il ne sort pas (export/interdits.md). Les journaux publiés le portent
remplacé par `<atelier>`, le run d'origine restant intact dans 99_local/runs (JOURNAL, entrée 437)."""


def _copier_journal(journal: Path, cible: Path) -> None:
    """Copie un journal d'essai, le chemin de l'atelier remplacé par `<atelier>`."""
    contenu = journal.read_bytes()
    nettoye = CHEMIN_DE_L_ATELIER.sub(b"<atelier>", contenu)
    if nettoye == contenu:
        shutil.copy2(journal, cible)
    else:
        cible.write_bytes(nettoye)


def copier_reduit(source: Path, cible: Path, publics: frozenset[str] | None) -> dict[str, int]:
    """Copie un run réduit à ses tâches publiques (toutes si publics vaut None, pour τ²-bench) : sa
    fiche, leurs résultats et leurs journaux, sans les journaux du candidat. Rend les comptes des autres
    tâches : leur nombre, leurs essais, leurs réussites. Les fichiers qu'aucun résultat gardé ne nomme
    ne sont pas copiés."""
    fiche = cast(dict[str, Any], json.loads((source / "fiche_de_run.json").read_text(encoding="utf-8")))
    jeu = cast(list[dict[str, Any]], fiche["jeu_taches"]["taches"])
    gardees = {t["identifiant"] for t in jeu if publics is None or t["identifiant"] in publics}
    fiche["jeu_taches"]["taches"] = [t for t in jeu if t["identifiant"] in gardees]
    (cible / "resultats").mkdir(parents=True)
    (cible / "journaux").mkdir()
    (cible / "fiche_de_run.json").write_text(json.dumps(fiche, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    essais = reussis = 0
    for chemin in sorted((source / "resultats").glob("*.json")):
        resultat = cast(dict[str, Any], json.loads(chemin.read_text(encoding="utf-8")))
        if resultat["tache"]["identifiant"] not in gardees:
            essais += 1
            reussis += bool(resultat.get("reussie"))
            continue
        shutil.copy2(chemin, cible / "resultats" / chemin.name)
        journal = source / cast(str, resultat["journal"])
        if journal.is_file() and not journal.name.endswith(JOURNAL_DU_CANDIDAT):
            _copier_journal(journal, cible / "journaux" / journal.name)
    return {"taches": len(jeu) - len(gardees), "essais": essais, "reussis": reussis}


def _ecrire(chemin: Path, contenu: object) -> None:
    chemin.write_text(json.dumps(contenu, ensure_ascii=False, indent=1, allow_nan=False) + "\n", encoding="utf-8")


def _calculer(sujet: str, racine: Path, instantane: str | None = None, jour: str | None = None) -> dict[str, Any]:
    """Les données d'une publication ; les scores publiés de τ²-bench lus dans l'instantané de ce jour,
    le plus récent gardé sinon ; son mois, celui de jour, sa date (aujourd'hui sinon)."""
    runs, runs_tau2 = racine / "99_local" / "runs", racine / "99_local" / "runs_tau2"
    try:
        chemin = chemin_instantane(instantane, racine)
    except InstantaneImpossible as erreur:
        raise PublicationImpossible(f"τ²-bench : {erreur}") from erreur
    if sujet == "constat":
        return donnees_constat(runs, dossier_runs_tau2=runs_tau2, instantane_tau2=chemin, jour=jour)
    return donnees_premier_post(runs, dossier_runs_tau2=runs_tau2, instantane_tau2=chemin, jour=jour)


TERRAINS_DES_SUJETS: dict[str, tuple[str, ...]] = {
    "constat": ("jouet", "pme", "pme_cachees", "dure", "dure_cachees"),
    "premier_post": ("jouet", "pme"),
}
"""Les terrains dont les témoins valent pour une publication : le jouet, qui vérifie le harnais, et
ceux d'où viennent ses tâches (le socle, ses cachées, la tranche dure de la v1 et ses cachées ; le
gardien joue sur les tâches du socle). Choix G1 du cadrage du 2026-10-28, alléger les garde-fous ;
make temoins sans argument garde le passage complet."""


@dataclass(frozen=True)
class Temoins:
    """Le passage des témoins d'une publication : (run, témoin, conforme) pour chacun, et d'où il vient
    (ses terrains, l'empreinte du code, repris ou fait pour elle), que le manifeste écrit."""

    passages: list[tuple[str, str, bool]]
    origine: dict[str, Any]


def temoins_de_la_publication(
    sujet: str,
    racine: Path,
    neufs: bool = False,
    passer: Callable[[tuple[str, ...]], list[tuple[str, str, str, bool]]] | None = None,
) -> Temoins:
    """Les témoins des terrains d'une publication : un passage conforme déjà fait sur la même
    empreinte du code, repris, ou un passage neuf, gardé sous cette empreinte (choix G2 du cadrage du
    2026-10-28 : les témoins prouvent un code, pas un jour). neufs : passer quand même."""
    from ease.temoins import empreinte_du_code, garder_si_meme_code, passage_garde

    terrains = TERRAINS_DES_SUJETS[sujet]
    empreinte = empreinte_du_code(racine)
    garde = None if neufs else passage_garde(empreinte, terrains, racine)
    if garde is None:
        garde = (passer or _passer_les_temoins(racine))(terrains)
        print(garder_si_meme_code(empreinte, garde, racine))
        repris = False
    else:
        repris = True
    return Temoins(
        [(run, temoin, ok) for _, temoin, run, ok in garde],
        {"terrains": list(terrains), "empreinte": empreinte, "repris": repris},
    )


def _passer_les_temoins(racine: Path) -> Callable[[tuple[str, ...]], list[tuple[str, str, str, bool]]]:
    def passer(terrains: tuple[str, ...]) -> list[tuple[str, str, str, bool]]:
        from ease.temoins import _nom_du_terrain, conforme, passage_complet  # pyright: ignore[reportPrivateUsage]

        return [
            (_nom_du_terrain(t), t.identifiant, d.name, conforme(t, r))
            for t, d, r in passage_complet(racine / "99_local" / "runs", terrains)
        ]

    return passer


def publier(
    sujet: str,
    date: str,
    racine: Path,
    atelier: Path,
    calculer: Callable[[], dict[str, Any]],
    temoins: Callable[[], Iterable[tuple[str, str, bool]] | Temoins],
    textes: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    verifier: Callable[[dict[str, Any], dict[str, Any] | None], list[str]] | None = None,
    tolere: Sequence[str] = (),
) -> Path:
    """Écrit la publication dans atelier/08_publications/<date>_<sujet>/ ; racine est le code qui la
    calcule, l'atelier ou un poste de mesure, dont 99_local est celui de l'atelier. verifier compare
    les données et les textes à ce qui a été relu, avant que rien ne s'écrive (make sortie) ; tolere,
    les chemins déjà écrits par la même sortie."""
    if sujet not in SUJETS:
        raise PublicationImpossible(f"sujet inconnu : {sujet} (connus : {', '.join(SUJETS)})")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        raise PublicationImpossible(f"date illisible : {date} (AAAA-MM-JJ)")
    commit, etiquette = verifier_code(racine, tolere)
    dossier = atelier / "08_publications" / f"{date}_{sujet}"
    if dossier.exists():
        raise PublicationImpossible(f"{dossier.name} existe déjà : une publication ne se modifie jamais")
    obtenus = temoins()
    origine = obtenus.origine if isinstance(obtenus, Temoins) else None
    passages = list(obtenus.passages if isinstance(obtenus, Temoins) else obtenus)
    ecarts = [f"{temoin} ({run})" for run, temoin, ok in passages if not ok]
    if ecarts:
        raise PublicationImpossible(f"témoins en écart, le banc se trompe : {', '.join(ecarts)}")
    donnees = calculer()
    ecrits: dict[str, Any] | None = None
    if textes is not None:
        try:
            ecrits = textes(donnees)
        except TextesImpossibles as erreur:
            raise PublicationImpossible(f"textes refusés : {erreur}") from erreur
    if verifier is not None and (differences := verifier(donnees, ecrits)):
        raise PublicationImpossible(f"différent de ce qui a été relu : {' ; '.join(differences)}")
    retenus = runs_retenus(donnees)
    for run, temoin, _ in passages:
        retenus[run] = Retenu("runs", temoin, {"temoin"})
    refuser_les_essais_v2(racine, retenus)
    publics = identifiants_publics()
    brouillon = atelier / "99_local" / "publication" / f"{dossier.name}.en_cours"
    if brouillon.exists():
        raise PublicationImpossible(f"un brouillon interrompu attend : {brouillon} ; le mettre de côté")
    (brouillon / "runs").mkdir(parents=True)
    lignes: list[dict[str, Any]] = []
    cachees: list[dict[str, Any]] = []
    for nom in sorted(retenus):
        retenu = retenus[nom]
        source = racine / "99_local" / retenu.banc / nom
        if not (source / "fiche_de_run.json").is_file():
            raise PublicationImpossible(f"run retenu introuvable : {retenu.banc}/{nom}")
        fiche = cast(dict[str, Any], json.loads((source / "fiche_de_run.json").read_text(encoding="utf-8")))
        cible = brouillon / "runs" / nom
        comptes = copier_reduit(source, cible, None if retenu.banc == "runs_tau2" else publics)
        candidat = cast(str, fiche["candidat"]["identifiant"])
        code = cast(dict[str, Any], fiche.get("code") or {})
        lignes.append(
            {
                "run": nom,
                "banc": "τ²-bench" if retenu.banc == "runs_tau2" else "PME",
                "roles": sorted(retenu.roles),
                "reference": retenu.reference,
                "candidat": candidat,
                "contexte_servi": contexte_servi(candidat),
                "commit": code.get("commit"),
                "modifications_non_commitees": code.get("modifications_non_commitees"),
                "signature": signature(fiche),
                "taches_publiees": len(fiche["jeu_taches"]["taches"]) - comptes["taches"],
                "taches_non_publiees": comptes["taches"],
                "empreinte_du_run": empreinte_dossier(source),
                "empreinte_publiee": empreinte_dossier(cible),
            }
        )
        if comptes["taches"]:
            cachees.append({"run": nom, **comptes})
    _ecrire(brouillon / "donnees.json", donnees)
    if sujet == "premier_post":
        _ecrire(brouillon / "donnees_video.json", donnees_video(donnees))
    _ecrire(brouillon / "cachees.json", cachees)
    if ecrits is not None:
        _ecrire(brouillon / "textes.json", ecrits)
    empreintes = {f.name: empreinte_fichier(f) for f in sorted(brouillon.glob("*.json"))}
    _ecrire(
        brouillon / "manifeste.json",
        {
            "sujet": sujet,
            "date": date,
            "produit_le": datetime.now(UTC).isoformat(timespec="seconds"),
            "commit": commit,
            "protocole": etiquette,
            "empreintes": empreintes,
            **({"temoins": origine} if origine else {}),
            "runs": lignes,
        },
    )
    (brouillon / "README.md").write_text(_lisezmoi(sujet, date, commit, etiquette, lignes), encoding="utf-8")
    dossier.parent.mkdir(parents=True, exist_ok=True)
    brouillon.rename(dossier)
    return dossier


def _lisezmoi(sujet: str, date: str, commit: str, etiquette: str, lignes: list[dict[str, Any]]) -> str:
    roles: dict[str, int] = {}
    for ligne in lignes:
        for role in ligne["roles"]:
            roles[role] = roles.get(role, 0) + 1
    detail = ", ".join(f"{role} {nombre}" for role, nombre in sorted(roles.items()))
    return (
        f"# Publication {date}, {sujet}\n\n"
        f"Écrite par `make publier` au commit `{commit[:7]}`, protocole `{etiquette}`. Elle ne se modifie\n"
        "jamais : une erreur donne une nouvelle publication, qui cite celle-ci.\n\n"
        f"- `manifeste.json` : les {len(lignes)} runs qui fondent ses chiffres ({detail}), leur rôle et\n"
        "  leurs empreintes ;\n"
        "- `donnees.json` : les chiffres, calculés sur ces runs ;\n"
        "- `runs/` : chaque run réduit à ses tâches publiques, sans les journaux du candidat ; sa fiche\n"
        "  ne liste que ces tâches, l'empreinte du jeu restant celle du jeu entier ;\n"
        "- `cachees.json` : la part des tâches non publiées, en comptes par run, sans nom de tâche.\n"
    )


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(prog="python -m ease.publier", description="L'officiel d'une publication.")
    analyse.add_argument("sujet", choices=SUJETS, help="la publication")
    analyse.add_argument("--date", default=datetime.now(UTC).date().isoformat(), help="AAAA-MM-JJ, aujourd'hui sinon")
    analyse.add_argument(
        "--temoins-neufs", action="store_true", help="passer les témoins même si un passage vaut pour ce code"
    )
    analyse.add_argument(
        "--instantane", default=None, help="AAAA-MM-JJ : l'instantané de τ²-bench gardé ce jour, le plus récent sinon"
    )
    options = analyse.parse_args(arguments)
    racine = racine_depot()
    try:
        atelier = dossier_principal(racine)
        dossier = publier(
            options.sujet,
            options.date,
            racine,
            atelier,
            lambda: _calculer(options.sujet, racine, options.instantane, options.date),
            lambda: temoins_de_la_publication(options.sujet, racine, options.temoins_neufs),
            lambda donnees: textes_controles(options.sujet, donnees),
        )
    except PublicationImpossible as erreur:
        print(f"Publication refusée : {erreur}", file=sys.stderr)
        return 1
    manifeste = json.loads((dossier / "manifeste.json").read_text(encoding="utf-8"))
    print(f"Publication écrite : {dossier} ({len(manifeste['runs'])} runs). À relire, puis commiter.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
