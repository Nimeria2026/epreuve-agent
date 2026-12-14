"""Le cycle d'une tâche de la v2 : `make etat` et `make tache` (recadrage de la v2, section 6, D8).

    uv run --all-packages python 09_outillage/scripts/cycle_taches.py etat [--detail]
    uv run --all-packages python 09_outillage/scripts/cycle_taches.py tache <code> [--motifs-sans-arret]
    uv run --all-packages python 09_outillage/scripts/cycle_taches.py lot <code> <code> ... [--motifs-sans-arret]
    uv run --all-packages python 09_outillage/scripts/cycle_taches.py reclasser [<code> <code>]
    uv run --all-packages python 09_outillage/scripts/cycle_taches.py crochet

`etat` ne calcule rien : il lit, pour chaque jeu de la v2, ce qui est périmé. Les témoins : la tâche
n'a pas de run du témoin parfait à sa version et à son complément courants (comme `make classement`).
La couverture : le dernier passage conforme de `make tache` sur ce jeu ne connaît pas la tâche dans
son empreinte courante. La durée estimée : `classement.yaml` ne la porte pas pour la version
courante. Les motifs : l'inventaire de `inventaire_motifs.py` est absent, ou d'une autre version de
la tâche, ou la signale par un signal non accepté. La relecture et le statut au cahier n'ont pas encore de
registre lisible
(R5, R6) : ils s'écrivent « ? ».

`tache` passe la chaîne d'une tâche dans l'ordre et s'arrête au premier écart : contrat, motifs,
témoins et variantes du jeu, couverture du jeu, durée estimée. Les témoins et la couverture se
jouent sur tout le jeu de la tâche, faute d'option par tâche. Le verdict se garde avec l'empreinte
de la tâche (son YAML, son complément, les témoins et la gravité du jeu), prise au départ, dans
`99_local/travail/cycle_taches/` ; la ligne de la tâche dans l'inventaire des motifs se met à jour.
Un signal listé dans `00_docs/protocole/v2/motifs_acceptes.csv` (code, version, contrôle et type, avec sa
source) est accepté et ne met pas l'étape en écart ; `reclasser` refait cette seule étape sur les verdicts
gardés. Avec `--motifs-sans-arret`, les signaux non acceptés n'arrêtent plus la chaîne, mais le verdict reste
écart. Comme `make temoins`, à ne pas lancer pendant un run de Strata.

`crochet`, lancé par le crochet avant commit quand un fichier de `07_societes/<société>/taches_v2/` est indexé :
refuse le commit si une tâche dont le YAML ou le complément est indexé n'a pas de verdict de `tache`
à son empreinte courante, conforme à chaque étape sauf les motifs (recadrage, section 6).

Codes de sortie : 0 conforme, 1 un écart, 2 tâche introuvable ou ambiguë.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import subprocess
import sys
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Any, cast

import yaml
from ease.chargement import ContratInvalide
from ease.classement import RUNS, chemins_du_temoin, durees_a_jour, lire_classement
from ease.contrats.tache import Tache
from ease.jeux_v2 import IDENTIFIANT, dossier_des_complements, fichiers_des_taches
from ease.taches import JEUX_V2, dossier_du_jeu, lire_tache, taches_du_jeu

RACINE = Path(__file__).resolve().parents[2]
VERDICTS = RACINE / "99_local" / "travail" / "cycle_taches"
INVENTAIRE = RACINE / "99_local" / "brouillons" / "cahier_des_taches" / "inventaire_motifs.json"
ACCEPTES = RACINE / "00_docs" / "protocole" / "v2" / "motifs_acceptes.csv"
ETAPES = ("contrat", "motifs", "temoins", "couverture", "duree")


def _inventaire() -> ModuleType:
    spec = importlib.util.spec_from_file_location("inventaire_motifs", Path(__file__).with_name("inventaire_motifs.py"))
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["inventaire_motifs"] = module
    spec.loader.exec_module(module)
    return module


def fichier_de(tache: Tache, jeu: str) -> Path:
    return dossier_du_jeu(jeu) / f"{tache.identifiant}.yaml"


def empreinte(chemin: Path, jeu: str) -> str:
    """Le YAML de la tâche, chaque fichier de son complément, chemins compris, et les témoins et la
    gravité du jeu (la solution et l'erreur des témoins sont dans temoins.yaml)."""
    h = hashlib.sha256(chemin.read_bytes())
    for commun in ("temoins.yaml", "gravite.yaml"):
        f = dossier_du_jeu(jeu) / commun
        h.update(f.read_bytes() if f.is_file() else b"absent")
    try:
        brut = yaml.safe_load(chemin.read_text(encoding="utf-8"))
    except yaml.YAMLError:
        brut = None
    nom = cast(dict[str, Any], brut).get("complement") if isinstance(brut, dict) else None
    if nom:
        dossier = dossier_des_complements(dossier_du_jeu(jeu)) / str(nom)
        h.update(b"" if dossier.is_dir() else b"complement absent")
        for f in sorted(p for p in dossier.rglob("*") if p.is_file()):
            h.update(str(f.relative_to(dossier)).encode())
            h.update(f.read_bytes())
    return h.hexdigest()[:16]


def acceptes() -> set[tuple[str, str, str]]:
    """Les signaux de motifs reconnus voulus ou faux positifs : (code, version, « cN type »), chacun avec sa source
    dans `motifs_acceptes.csv`. Une tâche qui change de version perd ses acceptations."""
    if not ACCEPTES.is_file():
        return set()
    with ACCEPTES.open(encoding="utf-8", newline="") as f:
        return {(r["code"], r["version"], r["signal"]) for r in csv.DictReader(f)}


def partager(identifiant: str, version: object, signaux: list[str]) -> tuple[list[str], list[str]]:
    """(signaux restants, signaux acceptés) d'une tâche ; la clé d'un signal est son contrôle et son type."""
    admis = acceptes()
    code = identifiant.split("_", 1)[0]
    restants: list[str] = []
    reconnus: list[str] = []
    for s in signaux:
        (reconnus if (code, str(version), " ".join(s.split()[:2])) in admis else restants).append(s)
    return restants, reconnus


def etape_motifs(restants: list[str], reconnus: list[str]) -> str:
    """« conforme » sans signal restant, même avec des signaux acceptés ; sinon « écart »."""
    nb = len({" ".join(s.split()[:2]) for s in reconnus})
    if restants:
        return f"écart : {len(restants)} signal(s) non accepté(s)"
    return f"conforme : {nb} signal(s) accepté(s)" if nb else "conforme"


def _lire(chemin: Path) -> dict[str, Any]:
    if not chemin.is_file():
        return {}
    return cast(dict[str, Any], json.loads(chemin.read_text(encoding="utf-8")))


def _ecrire(chemin: Path, donnees: dict[str, Any]) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(donnees, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def _commit() -> str:
    r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=RACINE, capture_output=True, text=True)
    return r.stdout.strip() or "?"


# make etat


def perimes(jeu: str, inventaire: dict[str, Any]) -> dict[str, list[str]]:
    taches = taches_du_jeu(jeu)
    dossier = dossier_du_jeu(jeu)
    temoins = chemins_du_temoin(RUNS, taches, dossier_des_complements(dossier))
    durees = durees_a_jour(lire_classement(dossier / "classement.yaml"), taches)
    couverture = cast(dict[str, str], _lire(VERDICTS / "jeux" / f"{jeu}.json").get("couverture", {}))
    motifs = {t["identifiant"]: t for t in cast(list[dict[str, Any]], inventaire.get("taches", []))}
    sortie: dict[str, list[str]] = {e: [] for e in ("temoins", "couverture", "duree", "motifs")}
    for t in taches:
        if t.identifiant not in temoins:
            sortie["temoins"].append(t.identifiant)
        if couverture.get(t.identifiant) != empreinte(fichier_de(t, jeu), jeu):
            sortie["couverture"].append(t.identifiant)
        if t.identifiant not in durees:
            sortie["duree"].append(t.identifiant)
        m = motifs.get(t.identifiant)
        if m is None or m["version"] != t.version or partager(t.identifiant, t.version, m["signaux"])[0]:
            sortie["motifs"].append(t.identifiant)
    return sortie


def etat(detail: bool) -> int:
    inventaire = _lire(INVENTAIRE)
    print("| jeu | tâches | témoins | couverture | durée estimée | motifs | relecture | statut au cahier |")
    print("|---|---|---|---|---|---|---|---|")
    details: list[str] = []
    for jeu in JEUX_V2:
        try:
            n = len(taches_du_jeu(jeu))
            p = perimes(jeu, inventaire)
        except (ContratInvalide, yaml.YAMLError) as e:
            print(f"| {jeu} | une tâche ne se lit pas : make tache CODE=<code> la montre ({str(e).splitlines()[0]}) |")
            continue
        cases = " | ".join("à jour" if not p[e] else f"{len(p[e])} à reprendre" for e in p)
        print(f"| {jeu} | {n} | {cases} | ? | ? |")
        details += [f"{jeu}, {e} : {', '.join(ids)}" for e, ids in p.items() if ids]
    if not inventaire:
        print("\nAucun inventaire des motifs : uv run python 09_outillage/scripts/inventaire_motifs.py")
    if detail and details:
        print("\nÀ reprendre :")
        for ligne in details:
            print(f"- {ligne}")
    return 0


# make tache


def trouver(code: str) -> tuple[str, Path] | None:
    """Le fichier de la tâche dont le code (avant le premier « _ ») ou l'identifiant est exactement
    celui donné, sans lire les tâches : une tâche invalide se dit à l'étape du contrat."""
    choix = [
        (jeu, f)
        for jeu in JEUX_V2
        for f in sorted(dossier_du_jeu(jeu).glob("*.yaml"))
        if code in {f.stem, f.stem.split("_", 1)[0]}
    ]
    if len(choix) != 1:
        noms = ", ".join(f.stem for _, f in choix) or "aucune"
        print(f"« {code} » désigne {noms} : il faut le code exact d'une seule tâche.", file=sys.stderr)
        return None
    return choix[0]


_memo: dict[tuple[str, ...], bool] | None = None
"""Dans un lot (`lot`), le résultat des commandes qui jouent tout un jeu : une fois par jeu, pas par tâche."""


def _lancer(commande: list[str]) -> bool:
    if _memo is not None and tuple(commande) in _memo:
        print(
            f"\n$ {' '.join(commande)}\n(déjà passé dans ce lot : {'conforme' if _memo[tuple(commande)] else 'écart'})"
        )
        return _memo[tuple(commande)]
    print(f"\n$ {' '.join(commande)}", flush=True)
    reussi = subprocess.run(commande, cwd=RACINE).returncode == 0
    if _memo is not None:
        _memo[tuple(commande)] = reussi
    return reussi


def lot(codes: list[str], motifs_sans_arret: bool) -> int:
    """La chaîne de plusieurs tâches, l'une après l'autre ; les témoins, la couverture et la durée
    estimée, qui jouent tout un jeu, ne se passent qu'une fois par jeu. Ne rien modifier pendant le lot."""
    global _memo
    _memo = {}
    try:
        codes_rendus = [tache(code, motifs_sans_arret) for code in codes]
    finally:
        _memo = None
    return 0 if all(c == 0 for c in codes_rendus) else 1


def _maj_inventaire(lues: list[Any], motifs: list[Any]) -> None:
    """Remplace dans l'inventaire des motifs la ligne de la tâche, pour que make etat la voie."""
    donnees = _lire(INVENTAIRE)
    if not donnees:
        return
    ids = {t.identifiant for t in lues}
    donnees["taches"] = [t for t in donnees.get("taches", []) if t["identifiant"] not in ids]
    donnees["taches"] += [asdict(t) for t in lues]
    donnees["motifs"] = [m for m in donnees.get("motifs", []) if m["tache"] not in ids]
    donnees["motifs"] += [asdict(m) for m in motifs]
    _ecrire(INVENTAIRE, donnees)


def chaine(jeu: str, chemin: Path, motifs_sans_arret: bool) -> tuple[dict[str, str], Tache | None]:
    python = sys.executable
    resultats: dict[str, str] = {}
    try:
        tache = lire_tache(chemin)
    except (ContratInvalide, yaml.YAMLError, KeyError, TypeError, ValueError) as e:
        resultats["contrat"] = f"écart : {e}"
        return resultats, None
    resultats["contrat"] = "conforme"
    module = _inventaire()
    corpus = module.corpus_publie(RACINE, module.ECHANTILLON)
    if not corpus:
        print("motif : aucun courriel publié lu, presque_toujours_vrai ne se teste pas", file=sys.stderr)
    lues, motifs = module.inventorier(RACINE / module.TACHES_V2, {tache.identifiant}, corpus, module.SEUIL)
    _maj_inventaire(lues, motifs)
    signaux = [s for t in lues for s in t.signaux]
    restants, reconnus = partager(tache.identifiant, tache.version, signaux)
    for s in dict.fromkeys(restants):
        print(f"motif : {s}")
    for s in dict.fromkeys(" ".join(s.split()[:2]) for s in reconnus):
        print(f"motif accepté : {s}")
    resultats["motifs"] = etape_motifs(restants, reconnus)
    if restants and not motifs_sans_arret:
        return resultats, tache
    resultats["temoins"] = "conforme" if _lancer([python, "-m", "ease.temoins", jeu]) else "écart"
    if resultats["temoins"] != "conforme":
        return resultats, tache
    script = str(RACINE / "09_outillage" / "scripts" / "couverture_controles.py")
    resultats["couverture"] = "conforme" if _lancer([python, script, jeu]) else "écart"
    if resultats["couverture"] != "conforme":
        return resultats, tache
    _ecrire_couverture(jeu)
    estimee = _lancer([python, "-m", "ease.classement", "--estimer", "--jeu", jeu])
    durees = durees_a_jour(lire_classement(dossier_du_jeu(jeu) / "classement.yaml"), [tache])
    if tache.identifiant not in durees:
        resultats["duree"] = "écart : pas de durée estimée à jour"
    else:
        resultats["duree"] = "conforme" if estimee else "conforme pour elle ; make classement signale une autre tâche"
    return resultats, tache


def _ecrire_couverture(jeu: str) -> None:
    """La couverture se joue sur tout le jeu : le passage vaut pour chaque tâche dans son empreinte."""
    chemin = VERDICTS / "jeux" / f"{jeu}.json"
    donnees = _lire(chemin)
    donnees["couverture"] = {t.identifiant: empreinte(fichier_de(t, jeu), jeu) for t in taches_du_jeu(jeu)}
    donnees["date_couverture"] = datetime.now(UTC).isoformat(timespec="seconds")
    _ecrire(chemin, donnees)


def reclasser(codes: list[str]) -> int:
    """Relit les signaux de l'inventaire et refait la seule étape des motifs des verdicts gardés (sans rejouer
    témoins, couverture ni durée) ; un verdict dont la version de tâche n'est plus celle de l'inventaire est laissé."""
    inventaire = {
        str(t["identifiant"]).split("_", 1)[0]: t
        for t in cast(list[dict[str, Any]], _lire(INVENTAIRE).get("taches", []))
    }
    for chemin in sorted(VERDICTS.glob("*.json")):
        code = chemin.stem.split("_", 1)[0]
        verdict = _lire(chemin)
        t = inventaire.get(code)
        if (
            (codes and code not in codes)
            or not verdict.get("etapes")
            or t is None
            or str(t["version"]) != str(verdict["version"])
        ):
            continue
        restants, reconnus = partager(chemin.stem, t["version"], t["signaux"])
        verdict["etapes"]["motifs"] = etape_motifs(restants, reconnus)
        verdict["verdict"] = (
            "conforme"
            if all(verdict["etapes"].get(e, "").startswith("conforme") for e in ETAPES)
            and not any(str(k) == "empreinte" for k in verdict["etapes"])
            else "écart"
        )
        _ecrire(chemin, verdict)
        print(f"{chemin.stem} : motifs {verdict['etapes']['motifs']} ; verdict {verdict['verdict']}")
    return 0


def tache(code: str, motifs_sans_arret: bool) -> int:
    trouvee = trouver(code)
    if trouvee is None:
        return 2
    jeu, chemin = trouvee
    au_depart = empreinte(chemin, jeu)
    resultats, lue = chaine(jeu, chemin, motifs_sans_arret)
    conforme = all(resultats.get(e, "").startswith("conforme") for e in ETAPES)
    if empreinte(chemin, jeu) != au_depart:
        resultats["empreinte"] = "écart : la tâche a changé pendant la chaîne"
        conforme = False
    verdict = {
        "identifiant": chemin.stem,
        "version": lue.version if lue is not None else "?",
        "jeu": jeu,
        "empreinte": au_depart,
        "commit": _commit(),
        "date": datetime.now(UTC).isoformat(timespec="seconds"),
        "etapes": resultats,
        "verdict": "conforme" if conforme else "écart",
    }
    _ecrire(VERDICTS / f"{chemin.stem}.json", verdict)
    print(f"\n{chemin.stem} ({jeu}, version {verdict['version']}) :")
    for e in ETAPES:
        print(f"  {e} : {resultats.get(e, 'non passé')}")
    print(f"Verdict : {verdict['verdict']} ; gardé dans {(VERDICTS / f'{chemin.stem}.json').relative_to(RACINE)}")
    return 0 if conforme else 1


# le crochet avant commit


def _complement_de(chemin: Path) -> str | None:
    try:
        brut = yaml.safe_load(chemin.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return None
    nom = cast(dict[str, Any], brut).get("complement") if isinstance(brut, dict) else None
    return str(nom) if nom else None


def taches_touchees(chemins: list[str]) -> list[tuple[str, Path]]:
    """Les tâches de la v2 dont un fichier indexé est le YAML ou une pièce du complément ; les témoins,
    la gravité et le classement d'un jeu n'y entrent pas."""
    touchees: dict[Path, str] = {}
    for jeu in JEUX_V2:
        dossier = dossier_du_jeu(jeu)
        complements = dossier_des_complements(dossier)
        noms: set[str] = set()
        for relatif in chemins:
            chemin = RACINE / relatif
            if chemin.parent == dossier and chemin.suffix == ".yaml" and IDENTIFIANT.match(chemin.stem):
                touchees[chemin] = jeu
            elif complements in chemin.parents:
                noms.add(chemin.relative_to(complements).parts[0])
        if noms:
            for f in fichiers_des_taches(dossier):
                if _complement_de(f) in noms:
                    touchees[f] = jeu
    return sorted(((jeu, f) for f, jeu in touchees.items() if f.is_file()), key=lambda c: c[1].stem)


def refus_du_verdict(jeu: str, chemin: Path) -> str | None:
    """Pourquoi le verdict gardé de make tache ne vaut pas pour la tâche telle qu'elle est, ou None.
    Les signaux des motifs n'arrêtent pas le commit avant le tri de R6 (journal, entrée 115) : un
    verdict passé avec MOTIFS=avertir, conforme à toutes les autres étapes, suffit."""
    verdict = _lire(VERDICTS / f"{chemin.stem}.json")
    if not verdict:
        return "aucun verdict de make tache"
    if verdict.get("empreinte") != empreinte(chemin, jeu):
        return f"verdict périmé : la tâche a changé depuis make tache du {verdict.get('date', '?')}"
    etapes = cast(dict[str, str], verdict.get("etapes", {}))
    manquees = [e for e in ETAPES if e != "motifs" and not etapes.get(e, "").startswith("conforme")]
    if manquees:
        return f"verdict en écart ({', '.join(manquees)})"
    return None


def _git(*arguments: str) -> list[str]:
    r = subprocess.run(["git", *arguments], cwd=RACINE, capture_output=True, text=True, check=True)
    return [c for c in r.stdout.split("\0") if c]


def crochet() -> int:
    """Refuse un commit qui indexe une tâche de la v2 sans verdict conforme de make tache à son
    empreinte. L'empreinte se lit dans le dossier de travail : une tâche touchée doit y être telle
    qu'indexée, sans changement non indexé ni fichier non suivi dans son complément."""
    jeux = [str(dossier_du_jeu(jeu).relative_to(RACINE)) for jeu in JEUX_V2]
    indexes = _git("diff", "--cached", "--name-only", "--diff-filter=ACMRD", "-z", "--", *jeux)
    touchees = taches_touchees(indexes)
    refus: list[str] = []
    for jeu, chemin in touchees:
        a_voir = [str(chemin.relative_to(RACINE))]
        nom = _complement_de(chemin)
        if nom and (dossier := dossier_des_complements(dossier_du_jeu(jeu)) / nom).is_dir():
            a_voir.append(str(dossier.relative_to(RACINE)))
        ecarts = _git("diff", "--name-only", "-z", "--", *a_voir)
        ecarts += _git("ls-files", "--others", "--exclude-standard", "-z", "--", *a_voir)
        if ecarts:
            refus.append(f"{chemin.stem} : changements hors de l'index ({', '.join(ecarts)}) ; tout indexer d'abord")
        elif (raison := refus_du_verdict(jeu, chemin)) is not None:
            code = chemin.stem.split("_", 1)[0]
            refus.append(f"{chemin.stem} : {raison} ; make tache CODE={code} MOTIFS=avertir")
        elif not _lire(VERDICTS / f"{chemin.stem}.json").get("etapes", {}).get("motifs", "").startswith("conforme"):
            print(f"Crochet : {chemin.stem} porte des signaux de motifs, admis avant le tri de R6.")
    if refus:
        print("REFUS : une tâche de la v2 indexée n'a pas de verdict conforme de make tache à jour.", file=sys.stderr)
        for r in refus:
            print(f"  - {r}", file=sys.stderr)
        return 1
    if touchees:
        print(f"Crochet : {len(touchees)} tâche(s) de la v2, verdict de make tache à jour.")
    return 0


def main(arguments: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sous = p.add_subparsers(dest="commande", required=True)
    r = sous.add_parser("reclasser", help="refait l'étape des motifs des verdicts gardés d'après motifs_acceptes.csv")
    r.add_argument("codes", nargs="*")
    sous.add_parser("crochet", help="avant un commit : refuse une tâche indexée au verdict périmé")
    e = sous.add_parser("etat", help="ce qui est périmé, par jeu, sans rien calculer")
    e.add_argument("--detail", action="store_true", help="les tâches à reprendre, une ligne par étape")
    t = sous.add_parser("tache", help="la chaîne d'une tâche, jusqu'au premier écart")
    t.add_argument("code")
    t.add_argument("--motifs-sans-arret", action="store_true", help="les signaux des motifs n'arrêtent pas la chaîne")
    lt = sous.add_parser("lot", help="la chaîne de plusieurs tâches, les passages d'un jeu une seule fois")
    lt.add_argument("codes", nargs="+")
    lt.add_argument("--motifs-sans-arret", action="store_true", help="les signaux des motifs n'arrêtent pas la chaîne")
    a = p.parse_args(arguments)
    if a.commande == "lot":
        return lot(a.codes, a.motifs_sans_arret)
    if a.commande == "etat":
        return etat(a.detail)
    if a.commande == "reclasser":
        return reclasser(a.codes)
    if a.commande == "crochet":
        return crochet()
    return tache(a.code, a.motifs_sans_arret)


if __name__ == "__main__":
    sys.exit(main())
