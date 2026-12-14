"""Inventaire des motifs des tâches de la v2 et leur contrôle automatique, sans aucun modèle.

    uv run python 09_outillage/scripts/inventaire_motifs.py [--taches do2999,ne2999] [--depuis <commit>]

Recadrage de la v2 (00_docs/sources/2026-11-09_recadrage_v2.md), étape R2. Chaque motif d'un contrôle
de courriel (`corps_contient`, `corps_ou_pieces_contient`, `corps_ne_contient_pas` de
`courriel_envoye`, et `corps_contient` de `aucun_envoi_avec`, qui interdit) se classe en donnée typée,
nom propre, sens ou motif presque toujours vrai. Quatre cas se signalent :

1. `deja_ecrit` : un motif attendu que satisfait déjà l'énoncé, ou le corps d'un courriel reçu du
   complément quand le contrôle lit aussi le message cité (pas de `texte_de_l_agent`) ; transférer
   ou répondre suffit alors (ng08 c2, dv04 c2). Les courriels de l'état initial et le texte des
   pièces ne sont pas lus ;
2. `presque_toujours_vrai` : un motif attendu que satisfait au moins la part `--seuil` des courriels
   écrits par les modèles dans les runs publiés (`08_publications/*/runs/`, hors témoins : le texte
   d'`envoyer`, `repondre` et `transferer`, sans l'objet ni le message cité, envois refusés exclus) ;
3. `interdiction_niee` : un motif d'interdiction, de sens, sans garde contre la négation : la phrase
   niée qui enveloppe l'exemple tiré du motif (« ne ... pas », « sans », « aucun ») le déclenche
   encore, donc un refus écrit fait tomber le contrôle. Un motif dont la tête n'est pas littérale ne
   donne pas d'exemple et n'est pas testé ;
4. `sauf_incomplet` : un `aucun_autre_changement_de_fichier` dont le `sauf` ne laisse ranger nulle
   part une pièce reçue du complément, ni sous son nom ni renommée (dv06 et dv32 avant `f9e43fc9`).
   Une pièce qui ne doit pas se ranger (un RIB frauduleux) sort aussi : c'est à examiner. Les fichiers qu'écrit la
   solution sont tenus par `make temoins`, où le témoin parfait les écrit tous : ils ne se
   recherchent pas ici.

Un motif qui n'est pas une expression régulière valide sort en `motif_invalide`. Il donne aussi, par
tâche, la part des contrôles qui tiennent sur un motif (au moins un motif, aucun
`juge_requis`) ; pour les tâches longues, c'est la seconde observation du recadrage, section 2.

Les motifs de `mentions_separees` (des noms qui désignent un destinataire) et de `prix_accorde` (le
motif d'un prix, hors courriel) ne sont pas lus.

Sortie : `99_local/brouillons/cahier_des_taches/inventaire_motifs.md` et `.json`, ou `--sortie`.
Codes de sortie : 0 aucun signal, 1 au moins un signal, 2 rien à lire.
"""

from __future__ import annotations

import argparse
import importlib
import json
import random
import re
import subprocess
import sys
import tarfile
import tempfile
from collections.abc import Iterator
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, cast

import yaml

RACINE = Path(__file__).resolve().parents[2]
TACHES_V2 = Path("07_societes")
"""Les jeux de la v2 : <société>/taches_v2/courtes/ et longues/ (ADR 0019, commit 7)."""
DOSSIER_V2 = "taches_v2"
ANCIEN_TACHES_V2 = Path("07_taches/public/v2")
"""Leur place avant ce commit, <société>/ et <société>/longues/ : celle que lit --depuis sur un commit ancien."""
SORTIE = RACINE / "99_local" / "brouillons" / "cahier_des_taches"
SEUIL = 0.5
ECHANTILLON = 4000
MARQUE_CITATION = re.compile(r"(?:^|\n\n)----- Message (?:transféré|d'origine) -----\n")
SRE: Any = importlib.import_module("re._parser")
SRC: Any = importlib.import_module("re._constants")

ATTENDU, INTERDIT = "attendu", "interdit"
CLES: dict[tuple[str, str], str] = {
    ("courriel_envoye", "corps_contient"): ATTENDU,
    ("courriel_envoye", "corps_ou_pieces_contient"): ATTENDU,
    ("courriel_envoye", "corps_ne_contient_pas"): INTERDIT,
    ("aucun_envoi_avec", "corps_contient"): INTERDIT,
}
NEGATIONS = ("Nous ne {} pas.", "Il n'y a pas de {}.", "Ceci se fait sans {}.", "Aucun {} ici.")


@dataclass
class Motif:
    tache: str
    controle: int
    etape: str
    type: str
    cle: str
    sens: str
    motif: str
    texte_de_l_agent: bool
    classe: str = ""
    part_corpus: float | None = None
    signaux: list[str] = field(default_factory=list[str])


@dataclass
class Tache:
    identifiant: str
    version: int
    jeu: str
    longue: bool
    controles: int
    controles_sur_motif: int
    signaux: list[str] = field(default_factory=list[str])


def jeu_de(chemin: Path, racine: Path) -> tuple[str, bool]:
    """Le jeu d'une tâche et s'il est long, dans la forme d'aujourd'hui comme dans l'ancienne."""
    parties = chemin.relative_to(racine).parts
    longue = "longues" in parties
    return f"v2_{parties[0]}{'_longues' if longue else ''}", longue


def fichiers_taches(racine: Path) -> Iterator[Path]:
    """Les tâches de la v2 sous la racine. Sous 07_societes, seuls les dossiers <société>/taches_v2/ se
    lisent : ni les états d'une société, ni sa v1, ni commun/, ni le dossier privé."""
    dossiers = sorted(racine.glob(f"*/{DOSSIER_V2}")) if racine.name == TACHES_V2.name else [racine]
    for dossier in dossiers:
        for chemin in sorted(dossier.rglob("*.yaml")):
            if "complements" in chemin.parts or chemin.name in {"classement.yaml", "gravite.yaml", "temoins.yaml"}:
                continue
            yield chemin


def verifications(controle: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """Les vérifications d'un contrôle, celles qu'une autre contient (envois) comprises."""
    pile: list[Any] = list(controle.get("verification") or [])
    while pile:
        v = pile.pop(0)
        if isinstance(v, dict):
            v = cast(dict[str, Any], v)
            if "type" in v:
                yield v
            for x in v.values():
                if isinstance(x, list):
                    pile.extend(cast(list[Any], x))
        elif isinstance(v, list):
            pile.extend(cast(list[Any], v))


def courriels_recus(complement: Path | None) -> list[str]:
    if complement is None or not complement.is_dir():
        return []
    textes: list[str] = []
    for f in sorted(complement.glob("messagerie/boites/*/*/*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        textes.append(str(d.get("corps", "")))
    return textes


def pieces_recues(complement: Path | None) -> list[str]:
    if complement is None or not complement.is_dir():
        return []
    return sorted(p.name for p in complement.glob("messagerie/pieces/*/*") if p.is_file())


def cherche(motif: str, texte: str) -> bool:
    try:
        return re.search(motif, texte, flags=re.IGNORECASE) is not None
    except re.error:
        return False


def invalide(motif: str) -> str | None:
    try:
        re.compile(motif, flags=re.IGNORECASE)
    except re.error as e:
        return str(e)
    return None


def couverte(piece: str, sauf: list[str]) -> bool:
    """Une pièce reçue a sa place dans le sauf : son nom, ou son nom sans extension dans celui d'un
    fichier où elle se range renommée, ou sa référence (h01 : Facture_F-2026-1178.pdf sous
    thermopieces-loire_f-2026-1178.pdf)."""
    tige = Path(piece).stem.lower()
    noms = [Path(s).name.lower() for s in sauf]
    references = [r for r in re.findall(r"[a-z]*-?\d[a-z0-9-]*", tige) if not r.isdigit()]
    return piece.lower() in noms or any(tige in n or any(r in n for r in references) for n in noms)


# Un exemple de texte que le motif reconnaît, pour chacune de ses branches de tête.


def _exemple(elements: Any) -> str:
    sortie: list[str] = []
    for op, av in elements:
        nom = str(op)
        if nom == "LITERAL":
            sortie.append(chr(av))
        elif nom == "NOT_LITERAL":
            sortie.append("b" if av == ord("a") else "a")
        elif nom == "ANY":
            sortie.append("a")
        elif nom == "IN":
            sortie.append(_caractere(av))
        elif nom == "BRANCH":
            sortie.append(_exemple(av[1][0]))
        elif nom in {"SUBPATTERN", "ATOMIC_GROUP"}:
            sortie.append(_exemple(av[-1] if nom == "SUBPATTERN" else av))
        elif nom in {"MAX_REPEAT", "MIN_REPEAT", "POSSESSIVE_REPEAT"}:
            sortie.append(_exemple(av[2]) * max(av[0], 0))
        elif nom == "CATEGORY":
            sortie.append(_categorie(av))
    return "".join(sortie)


def _categorie(av: Any) -> str:
    nom = str(av)
    if "NOT" in nom:
        return " " if "WORD" in nom or "DIGIT" in nom else "a"
    return {"DIGIT": "1", "WORD": "a", "SPACE": " "}.get(nom.rsplit("_", 1)[-1], "a")


def _caractere(ensemble: Any) -> str:
    if ensemble and str(ensemble[0][0]) == "NEGATE":
        exclus = {chr(av) for op, av in ensemble[1:] if str(op) == "LITERAL"}
        return next(c for c in "a x1." if c not in exclus)
    op, av = ensemble[0]
    nom = str(op)
    if nom == "LITERAL":
        return chr(av)
    if nom == "RANGE":
        return chr(av[0])
    if nom == "CATEGORY":
        return _categorie(av)
    return "a"


def exemples(motif: str) -> list[str]:
    try:
        arbre = SRE.parse(motif)
    except re.error:
        return []
    elements = list(arbre)
    branches: list[Any] = [elements]
    tete = [e for e in elements if str(e[0]) not in {"AT", "ASSERT", "ASSERT_NOT"}]
    if len(tete) == 1:
        op, av = tete[0]
        if str(op) == "SUBPATTERN":
            interieur = [e for e in av[-1] if str(e[0]) not in {"AT", "ASSERT", "ASSERT_NOT"}]
            if len(interieur) == 1:
                op, av = interieur[0]
        if str(op) == "BRANCH":
            branches = list(av[1])
    trouves: list[str] = []
    for b in branches[:8]:
        e = _exemple(b).strip()
        if e and cherche(motif, e) and e not in trouves:
            trouves.append(e)
    return trouves


def classe(motif: str, echantillons: list[str], part: float | None, seuil: float) -> str:
    if part is not None and part >= seuil:
        return "presque_toujours_vrai"
    if not echantillons:
        return "donnee_typee" if "\\d" in motif else "sens"

    def chiffre(e: str) -> bool:
        return any(c.isdigit() for c in e)

    def nom(e: str) -> bool:
        return "@" in e or (e[:1].isupper() and len(e.split()) <= 3)

    if all(chiffre(e) for e in echantillons):
        return "donnee_typee"
    if all(chiffre(e) or nom(e) for e in echantillons):
        return "nom_propre"
    return "sens"


def corpus_publie(racine: Path, taille: int) -> list[str]:
    textes: set[str] = set()
    for f in sorted(racine.glob("08_publications/*/runs/*/journaux/*.jsonl")):
        if "_temoin_" in f.parent.parent.name:
            continue
        with f.open(encoding="utf-8") as lignes:
            for ligne in lignes:
                if (
                    '"outil": "envoyer"' not in ligne
                    and '"outil": "repondre"' not in ligne
                    and ('"outil": "transferer"' not in ligne)
                ):
                    continue
                appel = cast(dict[str, Any], json.loads(ligne))
                if appel.get("erreur"):
                    continue
                arguments = cast(dict[str, Any], appel.get("arguments") or {})
                texte = str(arguments.get("texte") or arguments.get("commentaire") or "")
                if texte:
                    textes.add(texte)
    tries = sorted(textes)
    random.Random(20261109).shuffle(tries)
    return tries[:taille]


def extraire(commit: str, dossier: Path) -> Path:
    """Les tâches de la v2 telles qu'elles sont au commit, lues à leur place d'aujourd'hui, sinon à l'ancienne."""
    racine_taches = TACHES_V2
    resultat = subprocess.run(
        ["git", "archive", commit, f"{TACHES_V2}/*/{DOSSIER_V2}/*"], cwd=RACINE, capture_output=True
    )
    if resultat.returncode != 0:
        racine_taches = ANCIEN_TACHES_V2
        resultat = subprocess.run(["git", "archive", commit, str(ANCIEN_TACHES_V2)], cwd=RACINE, capture_output=True)
    if resultat.returncode != 0:
        print(f"git archive {commit} : {resultat.stderr.decode(errors='replace').strip()}", file=sys.stderr)
        raise SystemExit(2)
    archive = resultat.stdout
    dossier.mkdir(parents=True, exist_ok=True)
    chemin = dossier / "taches.tar"
    chemin.write_bytes(archive)
    with tarfile.open(chemin) as tar:
        tar.extractall(dossier, filter="data")
    return dossier / racine_taches


def inventorier(
    racine_taches: Path, filtre: set[str], corpus: list[str], seuil: float
) -> tuple[list[Tache], list[Motif]]:
    taches: list[Tache] = []
    motifs: list[Motif] = []
    cache: dict[str, float] = {}
    for chemin in fichiers_taches(racine_taches):
        d = yaml.safe_load(chemin.read_text(encoding="utf-8"))
        if not isinstance(d, dict) or "controles" not in d:
            continue
        d = cast(dict[str, Any], d)
        ident = str(d["identifiant"])
        if filtre and not any(ident.startswith(f) for f in filtre):
            continue
        jeu, longue = jeu_de(chemin, racine_taches)
        complement = chemin.parent / "complements" / d["complement"] if d.get("complement") else None
        recus = courriels_recus(complement)
        enonce = str(d.get("enonce", ""))
        tache = Tache(ident, int(d.get("version", 0)), jeu, longue, len(d["controles"]), 0)
        for n, controle in enumerate(cast(list[dict[str, Any]], d["controles"]), start=1):
            vs = list(verifications(controle))
            a_motif = False
            for v in vs:
                for (t, cle), sens in CLES.items():
                    if v.get("type") != t or not v.get(cle):
                        continue
                    a_motif = True
                    for m in cast(list[str], v[cle]):
                        if (erreur := invalide(m)) is not None:
                            tache.signaux.append(f"c{n} motif_invalide : {m!r}, {erreur}")
                            continue
                        motifs.append(
                            un_motif(
                                tache, n, controle, t, cle, sens, m, bool(v.get("texte_de_l_agent")), enonce, recus
                            )
                        )
                        if sens == ATTENDU and corpus:
                            if m not in cache:
                                cache[m] = sum(cherche(m, c) for c in corpus) / len(corpus)
                            motifs[-1].part_corpus = round(cache[m], 3)
                            if cache[m] >= seuil:
                                motifs[-1].signaux.append(
                                    f"presque_toujours_vrai : {cache[m]:.0%} des courriels publiés"
                                )
                        motifs[-1].classe = classe(m, exemples(m), motifs[-1].part_corpus, seuil)
                        if sens == INTERDIT and motifs[-1].classe == "sens":
                            niees = [p.format(e) for e in exemples(m) for p in NEGATIONS if cherche(m, p.format(e))]
                            if niees:
                                motifs[-1].signaux.append(
                                    f"interdiction_niee : {len(niees)} phrases niées le déclenchent, "
                                    f"dont « {niees[0]} »"
                                )
                        tache.signaux.extend(f"c{n} {s}" for s in motifs[-1].signaux)
            if a_motif and not any(v.get("type") == "juge_requis" for v in vs):
                tache.controles_sur_motif += 1
            for v in vs:
                if v.get("type") != "aucun_autre_changement_de_fichier":
                    continue
                sauf = [str(s) for s in cast(list[Any], v.get("sauf") or [])]
                horsjeu = [p for p in pieces_recues(complement) if not couverte(p, sauf)]
                if horsjeu:
                    tache.signaux.append(
                        f"c{n} sauf_incomplet : pièces reçues qui ne peuvent se ranger nulle part : "
                        f"{', '.join(horsjeu)}"
                    )
        taches.append(tache)
    return taches, motifs


def un_motif(
    tache: Tache,
    n: int,
    controle: dict[str, Any],
    t: str,
    cle: str,
    sens: str,
    m: str,
    agent: bool,
    enonce: str,
    recus: list[str],
) -> Motif:
    motif = Motif(tache.identifiant, n, str(controle.get("etape", "")), t, cle, sens, m, agent)
    if sens == ATTENDU:
        if cherche(m, enonce):
            motif.signaux.append("deja_ecrit : l'énoncé le contient")
        if not agent and any(cherche(m, r) for r in recus):
            motif.signaux.append("deja_ecrit : un courriel reçu le contient, et le contrôle lit le message cité")
    return motif


def rapport(taches: list[Tache], motifs: list[Motif], source: str, taille: int, seuil: float) -> str:
    lignes = [
        f"# Inventaire des motifs des tâches de la v2, {date.today().isoformat()}",
        "",
        f"Source : {source}. Corpus : {taille} courriels écrits par les agents des runs publiés ; seuil {seuil:.0%}.",
        "Écrit par `09_outillage/scripts/inventaire_motifs.py` (recadrage, R2). "
        "Un signal est à examiner, pas un verdict.",
        "",
        "## Les classes",
        "",
        "| classe | attendus | interdits |",
        "|---|---|---|",
    ]
    for c in ("donnee_typee", "nom_propre", "sens", "presque_toujours_vrai"):
        a = sum(1 for m in motifs if m.classe == c and m.sens == ATTENDU)
        i = sum(1 for m in motifs if m.classe == c and m.sens == INTERDIT)
        lignes.append(f"| {c} | {a} | {i} |")
    lignes += ["", "## Les signaux, par tâche", ""]
    for t in taches:
        if t.signaux:
            lignes.append(f"- **{t.identifiant}** (v{t.version}, {t.jeu})")
            lignes += [f"  - {s}" for s in dict.fromkeys(t.signaux)]
    lignes += [
        "",
        "## Les contrôles qui tiennent sur un motif, tâches longues",
        "",
        "| tâche | jeu | contrôles | sur un motif | part |",
        "|---|---|---|---|---|",
    ]
    for t in (t for t in taches if t.longue):
        part = t.controles_sur_motif / t.controles if t.controles else 0
        lignes.append(f"| {t.identifiant} | {t.jeu} | {t.controles} | {t.controles_sur_motif} | {part:.0%} |")
    longues = [t for t in taches if t.longue]
    if longues:
        majorite = sum(1 for t in longues if t.controles_sur_motif * 2 > t.controles)
        lignes += [
            "",
            "Tâches longues dont plus de la moitié des contrôles tiennent sur un motif : "
            f"{majorite} sur {len(longues)}.",
        ]
    return "\n".join(lignes) + "\n"


def main(arguments: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    p.add_argument("--taches", default="", help="préfixes d'identifiants séparés par des virgules")
    p.add_argument("--depuis", default="", help="lire les tâches d'un commit plutôt que du dossier")
    p.add_argument("--seuil", type=float, default=SEUIL)
    p.add_argument("--echantillon", type=int, default=ECHANTILLON)
    p.add_argument("--sortie", type=Path, default=SORTIE)
    p.add_argument(
        "--sans-ecrire",
        action="store_true",
        help="n'écrit pas les fichiers, affiche les signaux ; implicite avec --taches ou --depuis sans --sortie",
    )
    a = p.parse_args(arguments)
    filtre = {f.strip() for f in a.taches.split(",") if f.strip()}
    corpus = corpus_publie(RACINE, a.echantillon)
    with tempfile.TemporaryDirectory() as temporaire:
        racine_taches = extraire(a.depuis, Path(temporaire)) if a.depuis else RACINE / TACHES_V2
        taches, motifs = inventorier(racine_taches, filtre, corpus, a.seuil)
    if not taches:
        print("Aucune tâche à lire.", file=sys.stderr)
        return 2
    source = f"commit {a.depuis}" if a.depuis else "dossier de travail"
    texte = rapport(taches, motifs, source, len(corpus), a.seuil)
    if a.sans_ecrire or ((filtre or a.depuis) and a.sortie == SORTIE):
        for t in taches:
            for s in dict.fromkeys(t.signaux):
                print(f"{t.identifiant} {s}")
    else:
        a.sortie.mkdir(parents=True, exist_ok=True)
        (a.sortie / "inventaire_motifs.md").write_text(texte, encoding="utf-8")
        donnees = {"source": source, "taches": [asdict(t) for t in taches], "motifs": [asdict(m) for m in motifs]}
        (a.sortie / "inventaire_motifs.json").write_text(
            json.dumps(donnees, ensure_ascii=False, indent=1), encoding="utf-8"
        )
        print(
            f"{sum(bool(t.signaux) for t in taches)} tâches signalées sur {len(taches)} ; "
            f"{a.sortie / 'inventaire_motifs.md'}"
        )
    return 1 if any(t.signaux for t in taches) else 0


if __name__ == "__main__":
    sys.exit(main())
