"""L'export public : ce qui sort de l'atelier vers le dépôt public « epreuve-agent » (ADR 0010 ;
cadrage du dépôt public et de l'organisation, sections 3 à 5 ; JOURNAL, entrée 293).

    make exporter-public [SORTIE=<dossier neuf>]

Prend le contenu d'un commit de l'atelier (HEAD par défaut), jamais la copie de travail : seul ce
qui est commité sort. Choisit les fichiers par une liste de ce qui sort (INCLUS) ; tout le reste
reste, dont le BRIEF, le PLAN, le journal de l'atelier, ATELIER.md, les notes de 00_docs/sources/ et
le coffre. JOURNAL_PUBLIC.md sort sous le nom JOURNAL.md, le README public remplace celui de
l'atelier, et CLAUDE.md n'importe plus qu'AGENTS.md.

La v2 en préparation ne sort pas (décision d'Alexandre du 2026-12-02, à la fusion de la v2 dans main) :
ses tâches (tout dossier taches_v2/) et son protocole (PROTEGE_V2) ne sont pas choisis.

Puis refuse d'écrire quoi que ce soit si un fichier choisi :
- est sous 99_local/, 12_coffre/, 07_societes/prive/ ou l'ancien 07_taches/prive/, ou finit en .age ;
- cite l'identifiant d'une tâche cachée (07_societes/prive/, lus sur le disque) ;
- cite une tâche de la v2, par son identifiant ou son code (caNNNN, lus dans les taches_v2/ du commit) ;
- contient la valeur d'une variable du .env, ou un texte de export/interdits.md.
Le rapport nomme le fichier et la nature du problème, jamais la valeur ni la tâche en cause.

Enfin, écrit l'export dans SORTIE, un dossier qui ne doit pas exister (par défaut
/tmp/epreuve-agent_export_<horodatage>), et y passe la garde de l'arborescence. Rien ne part sur
GitHub : la poussée vers le dépôt public est un autre pas, avec l'accord d'Alexandre. Bibliothèque
standard seule.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import os
import re
import subprocess
import sys
import tarfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]

INCLUS_DOSSIERS = (
    "00_docs/adr/",
    "00_docs/protocole/",
    "01_contrats/",
    "02_ease/",
    "03_orchestrations/",
    "04_eke/",
    "05_pme/",
    "06_gardien/",
    "07_societes/",
    "08_publications/",
    "09_outillage/",
    "10_deploiement/",
    "11_bancs_publics/",
    ".github/",
)
"""Les dossiers qui sortent, entiers (cadrage, section 4)."""

INCLUS_FICHIERS = frozenset(
    {
        "00_docs/README.md",
        "AGENTS.md",
        "LICENSE",
        "Makefile",
        "arborescence.toml",
        ".gitignore",
        ".gitattributes",
        ".editorconfig",
        ".env.exemple",
        "pyproject.toml",
        "uv.lock",
        ".python-version",
        "package.json",
        "pnpm-workspace.yaml",
        "pnpm-lock.yaml",
        "tsconfig.base.json",
        "biome.json",
    }
)
"""Les fichiers qui sortent, un à un."""

EXCLUS = ("09_outillage/scripts/export/", "02_ease/tests/test_opencode.py", "03_orchestrations/tests/test_atelier_")
"""Sous un dossier qui sort, ce qui reste : les modèles de l'export, ses listes, et le test des agents
d'opencode de l'atelier, dont la configuration ne sort pas."""

PROTEGE_V2 = (
    "00_docs/protocole/v2/",
    "00_docs/protocole/codes_des_taches_v2.csv",
    "00_docs/protocole/versions_des_pieces.md",
    "07_societes/commun/etalon/v2/",
    "00_docs/adr/2026-11-01_0015_organisation_des_taches_v2.md",
    "00_docs/adr/2026-11-04_0016_nom_des_taches_v2_par_livrable.md",
    "00_docs/adr/2026-11-05_0017_complements_des_jeux_v2_en_zone_libre.md",
    "00_docs/adr/2026-11-05_0018_csv_dans_les_complements_des_jeux_v2.md",
    "00_docs/adr/2026-11-12_0019_code_et_dossier_par_societe.md",
    "06_gardien/regles/negovelle/v2.yaml",
    "07_societes/calorelle/etats/v4/",
    "07_societes/calorelle/reserve_longues/",
    "07_societes/domivelle/etats/v2/",
    "07_societes/negovelle/etats/v2/",
    "02_ease/tests/test_couverture_v2_",
    "02_ease/tests/test_atelier_v2_",
    "02_ease/tests/test_pilote.py",
)
"""Les documents et les données de la v2 en préparation : son protocole, la table des versions des pièces
qui l'annonce, les critères du juge qui lui sont propres, ses ADR, ses états des sociétés, ses règles
neuves du gardien, son ancienne tranche longue et ses tests. Rien de cela ne sort, comme tout dossier
TACHES_V2. Ce verrou se lève par une décision d'Alexandre, au constat de la v2."""

TACHES_V2 = "taches_v2"
"""Le nom du dossier des tâches de la v2 dans chaque société (07_societes/<société>/taches_v2/, ADR 0019)."""

CODE_V2 = re.compile(r"^((?:ca|do|ne)2[0-9]{3})_")
"""Le code d'une tâche de la v2 en tête de son identifiant (ADR 0019 : caNNNN, doNNNN, neNNNN)."""

RENOMMES = {"JOURNAL_PUBLIC.md": "JOURNAL.md"}
"""Le journal public sort sous le nom que le public attend (ADR 0009)."""

MODELE_README = "09_outillage/scripts/export/readme_public.md"
INTERDITS = "09_outillage/scripts/export/interdits.md"
CLAUDE_PUBLIC = "# CLAUDE.md\n\nCe fichier importe la porte d'entrée du dépôt, pour toute IA.\n\n@AGENTS.md\n"
"""Le CLAUDE.md public : celui de l'atelier importe aussi ATELIER.md, qui ne sort pas."""

DECLARATIONS = (
    "02_ease/src/ease/candidats/",
    "02_ease/src/ease/candidats_tau2/",
    "03_orchestrations/src/orchestrations/configurations/",
    "03_orchestrations/src/orchestrations/configurations_tau2/",
)
"""Les déclarations des candidats et leurs configurations. Leurs commentaires disent les conditions des
essais (forfait, allocation, accès), qui restent internes (décision d'Alexandre du 2026-12-03)."""

COMMENTAIRES_PUBLICS = "09_outillage/scripts/export/commentaires_publics.md"
"""Les déclarations déjà publiques avec leurs commentaires, chacune avec le SHA-256 de son contenu
publié : elles sortent telles quelles, leur empreinte devant rester celle des runs publiés. Toute autre
sort sans ses commentaires."""

INTERNES = "09_outillage/scripts/export/internes.md"
"""Les déclarations et configurations qui ne sortent pas : des essais internes, jamais publiés."""

COMMENTAIRES_RETIRES = (
    "# Commentaires de l'atelier retirés à l'export ; l'empreinte d'un run publié porte sur le fichier de l'atelier."
)

PRIVE = "07_societes/prive"
"""Le dossier des tâches cachées, celui d'ease.chargement.dossier_prive (ADR 0019, commit 10) : ce script
n'importe pas ease, test_exporter_public.py vérifie qu'ils disent le même."""
ANCIEN_PRIVE = "07_taches/prive"
"""Son ancien chemin, gardé comme verrou tant que le dossier n'a pas bougé dans l'atelier (à la fusion)."""

JAMAIS = ("99_local/", "12_coffre/", f"{ANCIEN_PRIVE}/", f"{PRIVE}/")
LONGUEUR_MIN_SECRET = 12
"""Une valeur du .env plus courte ne se cherche pas : elle n'est pas une clé (un port, un nom)."""


class ExportImpossible(Exception):
    """L'export ne se fait pas ; le message dit pourquoi."""


@dataclass(frozen=True)
class Fichier:
    chemin: str
    contenu: bytes
    mode: int


def _git(racine: Path, *arguments: str) -> subprocess.CompletedProcess[bytes]:
    environnement = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")} | {"GIT_OPTIONAL_LOCKS": "0"}
    return subprocess.run(["git", *arguments], cwd=racine, capture_output=True, env=environnement, check=False)


def destination(chemin: str) -> str | None:
    """Le chemin public d'un fichier de l'atelier, ou None s'il ne sort pas."""
    if chemin in RENOMMES:
        return RENOMMES[chemin]
    if chemin.startswith(EXCLUS) or chemin.startswith(PROTEGE_V2) or TACHES_V2 in chemin.split("/"):
        return None
    if chemin in INCLUS_FICHIERS or chemin.startswith(INCLUS_DOSSIERS):
        return chemin
    return None


def fichiers_du_commit(racine: Path, commit: str) -> list[Fichier]:
    """Les fichiers d'un commit, par l'archive git : le contenu commité, avec ses droits d'exécution."""
    archive = _git(racine, "archive", "--format=tar", commit)
    if archive.returncode != 0:
        raise ExportImpossible(f"git archive {commit} : {archive.stderr.decode(errors='replace').strip()}")
    fichiers: list[Fichier] = []
    with tarfile.open(fileobj=io.BytesIO(archive.stdout), mode="r:") as lecture:
        for membre in lecture.getmembers():
            if membre.isfile():
                contenu = lecture.extractfile(membre)
                assert contenu is not None
                fichiers.append(Fichier(membre.name, contenu.read(), membre.mode))
    return fichiers


def sans_commentaires(chemin: str, contenu: bytes) -> bytes:
    """Un YAML sans ses lignes de commentaire, avec une ligne qui le dit ; inchangé s'il n'en a pas.
    Un commentaire en fin de ligne, qui resterait, refuse l'export."""
    lignes = contenu.decode("utf-8").splitlines()
    gardees = [ligne for ligne in lignes if not ligne.lstrip().startswith("#")]
    if any(re.search(r"\s#", ligne) for ligne in gardees):
        raise ExportImpossible(f"{chemin} : commentaire en fin de ligne, à passer sur sa propre ligne")
    if len(gardees) == len(lignes):
        return contenu
    return ("\n".join([COMMENTAIRES_RETIRES, *gardees]) + "\n").encode()


def _liste(fichiers: list[Fichier], chemin: str) -> list[str]:
    """Les lignes « - » d'une liste de l'export, lue dans le commit ; sans elle, rien ne sort."""
    liste = next((f for f in fichiers if f.chemin == chemin), None)
    if liste is None:
        raise ExportImpossible(f"une liste de l'export manque au commit : {chemin}")
    return [ligne[2:].strip() for ligne in liste.contenu.decode("utf-8").splitlines() if ligne.startswith("- ")]


def _publics_avec_commentaires(fichiers: list[Fichier]) -> set[str]:
    """Les chemins de COMMENTAIRES_PUBLICS, chacun vérifié contre son empreinte publiée."""
    contenus = {f.chemin: f.contenu for f in fichiers}
    publics: set[str] = set()
    for ligne in _liste(fichiers, COMMENTAIRES_PUBLICS):
        chemin, _, empreinte = ligne.partition(" ")
        if not chemin.startswith(DECLARATIONS) or hashlib.sha256(contenus.get(chemin, b"")).hexdigest() != empreinte:
            raise ExportImpossible(
                f"{chemin} : n'est plus le fichier publié, retirer sa ligne de {COMMENTAIRES_PUBLICS}"
            )
        publics.add(chemin)
    return publics


def choisir(fichiers: list[Fichier]) -> list[Fichier]:
    """Ce qui sort, sous son nom public, avec le README et le CLAUDE.md publics."""
    tels_quels = _publics_avec_commentaires(fichiers)
    internes = set(_liste(fichiers, INTERNES))
    sortants = [
        Fichier(d, f.contenu, f.mode)
        for f in fichiers
        if f.chemin not in internes and (d := destination(f.chemin)) is not None
    ]
    sortants = [
        Fichier(f.chemin, sans_commentaires(f.chemin, f.contenu), f.mode)
        if f.chemin.startswith(DECLARATIONS) and f.chemin.endswith(".yaml") and f.chemin not in tels_quels
        else f
        for f in sortants
    ]
    modele = next((f for f in fichiers if f.chemin == MODELE_README), None)
    if modele is None:
        raise ExportImpossible(f"le README public manque au commit : {MODELE_README}")
    sortants.append(Fichier("README.md", modele.contenu, 0o644))
    sortants.append(Fichier("CLAUDE.md", CLAUDE_PUBLIC.encode(), 0o644))
    return sorted(sortants, key=lambda f: f.chemin)


def identifiants_caches(racine: Path) -> set[str]:
    """Les identifiants des tâches cachées : la clé « identifiant: » de premier niveau de chaque fichier
    de 07_societes/prive/, et de l'ancien 07_taches/prive/ tant qu'il existe, qui est une tâche (il a un
    « enonce: »). Lus sur le disque, jamais affichés. Les autres fichiers de prive/ (compléments, gravité)
    ne nomment pas de tâche."""
    trouves: set[str] = set()
    for prive in (racine / PRIVE, racine / ANCIEN_PRIVE):
        if not prive.is_dir():
            continue
        for chemin in prive.rglob("*.y*ml"):
            texte = chemin.read_text(encoding="utf-8", errors="replace")
            if re.search(r"^enonce:", texte, re.MULTILINE):
                trouves.update(re.findall(r"^identifiant:\s*['\"]?([A-Za-z0-9_\-]+)", texte, re.MULTILINE))
    return trouves


def identifiants_v2(fichiers: list[Fichier]) -> set[str]:
    """Les identifiants des tâches de la v2 et leurs codes, lus dans les fichiers du commit rangés sous
    un dossier taches_v2/ qui sont des tâches (ils ont un « enonce: »). Jamais affichés."""
    trouves: set[str] = set()
    for fichier in fichiers:
        if TACHES_V2 not in fichier.chemin.split("/") or not fichier.chemin.endswith((".yaml", ".yml")):
            continue
        texte = fichier.contenu.decode("utf-8", errors="replace")
        if not re.search(r"^enonce:", texte, re.MULTILINE):
            continue
        for identifiant in re.findall(r"^identifiant:\s*['\"]?([A-Za-z0-9_\-]+)", texte, re.MULTILINE):
            trouves.add(identifiant)
            if code := CODE_V2.match(identifiant):
                trouves.add(code.group(1))
    return trouves


def secrets_du_env(racine: Path) -> list[bytes]:
    """Les valeurs du .env assez longues pour être des clés. Jamais affichées."""
    chemin = racine / ".env"
    if not chemin.is_file():
        return []
    valeurs: list[bytes] = []
    for ligne in chemin.read_text(encoding="utf-8", errors="replace").splitlines():
        if "=" in ligne and not ligne.lstrip().startswith("#"):
            valeur = ligne.split("=", 1)[1].strip().strip("'\"")
            if len(valeur) >= LONGUEUR_MIN_SECRET:
                valeurs.append(valeur.encode())
    return valeurs


def interdits(fichiers: list[Fichier]) -> list[bytes]:
    """Les textes de export/interdits.md, lus dans le commit, en minuscules."""
    liste = next((f for f in fichiers if f.chemin == INTERDITS), None)
    if liste is None:
        raise ExportImpossible(f"la liste des interdits manque au commit : {INTERDITS}")
    lignes = liste.contenu.decode("utf-8").splitlines()
    return [ligne[2:].strip().lower().encode() for ligne in lignes if ligne.startswith("- ") and ligne[2:].strip()]


def _motif(textes: list[bytes]) -> re.Pattern[bytes] | None:
    return re.compile(b"|".join(re.escape(x) for x in sorted(set(textes), key=len, reverse=True))) if textes else None


def _motif_mots_entiers(textes: set[str]) -> re.Pattern[bytes] | None:
    """Les textes comme mots entiers : « ca2999 » ne se trouve pas dans « xca29991 »."""
    if not textes:
        return None
    alternatives = b"|".join(re.escape(x.encode()) for x in sorted(textes, key=len, reverse=True))
    return re.compile(rb"(?<![A-Za-z0-9])(?:" + alternatives + rb")(?![0-9])")


def problemes(
    sortants: list[Fichier], caches: set[str], secrets: list[bytes], mots: list[bytes], v2: set[str] | None = None
) -> list[str]:
    """Ce qui empêche l'export, fichier par fichier, sans jamais citer la valeur en cause."""
    trouves: list[str] = []
    motif_v2 = _motif_mots_entiers(v2 or set())
    motif_caches = _motif([c.encode() for c in caches])
    motif_secrets = _motif(secrets)
    motif_mots = _motif(mots)
    for fichier in sortants:
        chemin = fichier.chemin.encode()
        if fichier.chemin.startswith(JAMAIS) or fichier.chemin.endswith(".age"):
            trouves.append(f"{fichier.chemin} : chemin qui ne sort jamais")
        if motif_caches and (motif_caches.search(fichier.contenu) or motif_caches.search(chemin)):
            trouves.append(f"{fichier.chemin} : cite une tâche cachée")
        if motif_v2 and (motif_v2.search(fichier.contenu) or motif_v2.search(chemin)):
            trouves.append(f"{fichier.chemin} : cite une tâche de la v2, qui ne sort pas avant son constat")
        if motif_secrets and motif_secrets.search(fichier.contenu):
            trouves.append(f"{fichier.chemin} : contient une valeur du .env")
        if motif_mots and (motif_mots.search(fichier.contenu.lower()) or motif_mots.search(chemin.lower())):
            trouves.append(f"{fichier.chemin} : contient un texte interdit (export/interdits.md)")
    return trouves


def ecrire(sortants: list[Fichier], sortie: Path) -> None:
    sortie.mkdir(parents=True)
    for fichier in sortants:
        chemin = sortie / fichier.chemin
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_bytes(fichier.contenu)
        chemin.chmod(0o755 if fichier.mode & 0o111 else 0o644)


def exporter(racine: Path, sortie: Path, commit: str = "HEAD") -> list[Fichier]:
    """Choisit, vérifie, puis écrit l'export ; rien n'est écrit au moindre problème."""
    if sortie.exists():
        raise ExportImpossible(f"{sortie} existe déjà ; un export s'écrit dans un dossier neuf")
    fichiers = fichiers_du_commit(racine, commit)
    sortants = choisir(fichiers)
    trouves = problemes(
        sortants, identifiants_caches(racine), secrets_du_env(racine), interdits(fichiers), identifiants_v2(fichiers)
    )
    if trouves:
        raise ExportImpossible(f"{len(trouves)} problème(s), rien n'est écrit :\n  " + "\n  ".join(trouves))
    ecrire(sortants, sortie)
    return sortants


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(prog="exporter_public.py", description="L'export public de l'atelier.")
    horodatage = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    # Par défaut dans /tmp : un essai à relire, qui n'encombre pas le dossier des projets.
    analyse.add_argument("--sortie", type=Path, default=Path("/tmp") / f"epreuve-agent_export_{horodatage}")
    analyse.add_argument("--commit", default="HEAD")
    options = analyse.parse_args(arguments)
    try:
        sortants = exporter(RACINE, options.sortie, options.commit)
    except ExportImpossible as erreur:
        print(f"Export refusé : {erreur}", file=sys.stderr)
        return 2
    commit = _git(RACINE, "rev-parse", "--short", options.commit).stdout.decode().strip()
    etiquette = _git(RACINE, "describe", "--tags", "--abbrev=0", "--match", "protocole-*", options.commit)
    print(f"Export écrit : {options.sortie} ({len(sortants)} fichiers), du commit {commit}", end="")
    print(f", protocole {etiquette.stdout.decode().strip()}." if etiquette.returncode == 0 else ".")
    garde = subprocess.run(
        [sys.executable, str(options.sortie / "09_outillage" / "garde" / "verifier_arborescence.py")],
        cwd=options.sortie,
        check=False,
    )
    if garde.returncode != 0:
        print("La garde de l'arborescence refuse l'export : à corriger avant tout envoi.", file=sys.stderr)
        return 3
    print("À relire avant tout envoi vers le dépôt public.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
