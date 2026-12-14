"""L'export public (09_outillage/scripts/exporter_public.py, ADR 0010) : seul ce qui est commité et
prévu sort ; une tâche cachée, une clé ou un texte interdit arrêtent tout, sans être cités."""

from __future__ import annotations

import hashlib
import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest
import yaml
from ease.chargement import dossier_prive, racine_depot


def _module() -> ModuleType:
    chemin = racine_depot() / "09_outillage" / "scripts" / "exporter_public.py"
    spec = importlib.util.spec_from_file_location("exporter_public", chemin)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["exporter_public"] = module  # ses dataclasses relisent leur module
    spec.loader.exec_module(module)
    return module


EXPORT = _module()
CACHEE = "zz01_tache_cachee_fictive"
CLE = "valeur-de-cle-fictive-0123456789"


def _git(dossier: Path, *arguments: str) -> None:
    environnement = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    subprocess.run(["git", *arguments], cwd=dossier, check=True, capture_output=True, env=environnement)


def _ecrire(racine: Path, chemin: str, texte: str) -> Path:
    fichier = racine / chemin
    fichier.parent.mkdir(parents=True, exist_ok=True)
    fichier.write_text(texte, encoding="utf-8")
    return fichier


def _atelier(racine: Path) -> Path:
    """Un atelier miniature : ce qui sort, ce qui reste, une tâche cachée et un .env hors git."""
    racine.mkdir()
    _git(racine, "init", "-q", "-b", "main")
    _git(racine, "config", "user.email", "essai@exemple.fr")
    _git(racine, "config", "user.name", "Essai")
    fichiers = {
        ".gitignore": ".env\n99_local/\n07_societes/prive/\n07_taches/prive/\n",
        "AGENTS.md": "# Pour toute IA\n",
        "JOURNAL_PUBLIC.md": "# Journal public\n",
        "JOURNAL.md": "# Journal de l'atelier\n",
        "BRIEF.md": "# Brief\n",
        "ATELIER.md": "# Atelier\n",
        "CLAUDE.md": "@AGENTS.md\n@ATELIER.md\n",
        "README.md": "# Atelier privé\n",
        "LICENSE": "Apache License\n",
        "02_ease/a.py": "x = 1\n",
        "07_societes/calorelle/taches_v1/socle/t01_fictive.yaml": "identifiant: t01_fictive\n",
        "07_societes/calorelle/taches_v2/courtes/ca2901_fictive.yaml": "identifiant: ca2901_fictive\nenonce: v2\n",
        "07_societes/domivelle/taches_v2/longues/do2901_fictive.yaml": "identifiant: do2901_fictive\nenonce: v2\n",
        "00_docs/protocole/README.md": "# Protocole v1\n",
        "00_docs/protocole/v2/regles.md": "# Règles de la v2\n",
        "00_docs/protocole/codes_des_taches_v2.csv": "code\n",
        "00_docs/protocole/versions_des_pieces.md": "# Versions des pièces\n",
        "07_societes/commun/etalon/v2/criteres.yaml": "criteres: []\n",
        "00_docs/sources/note.md": "note de travail\n",
        "12_coffre/00001.age": "chiffré\n",
        "09_outillage/scripts/export/readme_public.md": "# Épreuve d'agent, en public\n",
        "09_outillage/scripts/export/interdits.md": "- motinterdit\n",
        "09_outillage/scripts/export/commentaires_publics.md": "# aucun\n",
        "09_outillage/scripts/export/internes.md": "# aucun\n",
    }
    for chemin, texte in fichiers.items():
        _ecrire(racine, chemin, texte)
    _ecrire(racine, "09_outillage/scripts/lancer.sh", "#!/usr/bin/env bash\n").chmod(0o755)
    _ecrire(racine, f"07_societes/prive/{CACHEE}.yaml", f"identifiant: {CACHEE}\nenonce: secret\n")
    _ecrire(racine, ".env", f"CLE_API={CLE}\nPORT=30100\n")
    _git(racine, "add", ".")
    _git(racine, "commit", "-q", "-m", "atelier")
    return racine


def test_seul_ce_qui_est_prevu_et_commite_sort(tmp_path: Path) -> None:
    racine = _atelier(tmp_path / "atelier")
    _ecrire(racine, "02_ease/a.py", "x = 2  # pas commité\n")
    sortie = tmp_path / "export"
    EXPORT.exporter(racine, sortie)
    sortis = sorted(p.relative_to(sortie).as_posix() for p in sortie.rglob("*") if p.is_file())
    assert sortis == [
        ".gitignore",
        "00_docs/protocole/README.md",
        "02_ease/a.py",
        "07_societes/calorelle/taches_v1/socle/t01_fictive.yaml",
        "09_outillage/scripts/lancer.sh",
        "AGENTS.md",
        "CLAUDE.md",
        "JOURNAL.md",
        "LICENSE",
        "README.md",
    ]
    assert (sortie / "02_ease/a.py").read_text(encoding="utf-8") == "x = 1\n"
    assert (sortie / "JOURNAL.md").read_text(encoding="utf-8") == "# Journal public\n"
    assert (sortie / "README.md").read_text(encoding="utf-8") == "# Épreuve d'agent, en public\n"
    claude = (sortie / "CLAUDE.md").read_text(encoding="utf-8")
    assert "@AGENTS.md" in claude and "ATELIER" not in claude
    assert os.access(sortie / "09_outillage/scripts/lancer.sh", os.X_OK)
    with pytest.raises(EXPORT.ExportImpossible, match="existe déjà"):
        EXPORT.exporter(racine, sortie)


@pytest.mark.parametrize(
    ("texte", "nature"),
    [
        (f"voir {CACHEE}\n", "cite une tâche cachée"),
        (f"cle = '{CLE}'\n", "contient une valeur du .env"),
        ("un MotInterdit ici\n", "contient un texte interdit"),
        ("voir ca2901_fictive\n", "cite une tâche de la v2"),
        ("la tâche ca2901 corrigée\n", "cite une tâche de la v2"),
        ("# do2901 : en v3\n", "cite une tâche de la v2"),
    ],
)
def test_une_tache_cachee_une_cle_ou_un_interdit_arretent_tout_sans_etre_cites(
    tmp_path: Path, texte: str, nature: str
) -> None:
    racine = _atelier(tmp_path / "atelier")
    _ecrire(racine, "02_ease/fuite.py", texte)
    _git(racine, "add", "02_ease/fuite.py")
    _git(racine, "commit", "-q", "-m", "fuite")
    sortie = tmp_path / "export"
    with pytest.raises(EXPORT.ExportImpossible) as erreur:
        EXPORT.exporter(racine, sortie)
    message = str(erreur.value)
    assert f"02_ease/fuite.py : {nature}" in message
    assert CACHEE not in message and CLE not in message
    assert not sortie.exists()


def test_le_dossier_prive_est_celui_d_ease_et_l_ancien_reste_un_verrou(tmp_path: Path) -> None:
    """ADR 0019, commit 10 : le chemin des cachées est celui d'ease.chargement.dossier_prive ; l'ancien,
    07_taches/prive/, ne sort pas et ses tâches se cherchent encore, tant que le dossier n'a pas bougé."""
    assert racine_depot() / EXPORT.PRIVE == dossier_prive()
    assert {f"{EXPORT.PRIVE}/", "07_taches/prive/"} <= set(EXPORT.JAMAIS)
    ancienne = "zz02_ancienne_cachee_fictive"
    _ecrire(tmp_path, f"07_taches/prive/{ancienne}.yaml", f"identifiant: {ancienne}\nenonce: secret\n")
    _ecrire(tmp_path, f"07_societes/prive/{CACHEE}.yaml", f"identifiant: {CACHEE}\nenonce: secret\n")
    _ecrire(tmp_path, "07_societes/prive/gravite.yaml", "graves:\n  zz03_pas_une_tache: [c1]\n")
    assert EXPORT.identifiants_caches(tmp_path) == {CACHEE, ancienne}


def test_un_code_qui_ressemble_a_une_tache_de_la_v2_sans_l_etre_ne_bloque_pas(tmp_path: Path) -> None:
    """La v2 ne sort pas (décision d'Alexandre du 2026-12-02) ; le verrou lit des mots entiers, pris dans
    les tâches de la v2 du commit, et laisse passer un nombre qui contient un code sans être lui."""
    racine = _atelier(tmp_path / "atelier")
    _ecrire(racine, "02_ease/b.py", "x = 'xca29011'  # ca2902 n'est pas une tâche du commit\n")
    _git(racine, "add", "02_ease/b.py")
    _git(racine, "commit", "-q", "-m", "voisin")
    sortie = tmp_path / "export"
    EXPORT.exporter(racine, sortie)
    assert not (sortie / "00_docs/protocole/v2").exists() and not list(sortie.rglob("taches_v2"))


def _choisir(publics: str, internes: str, **fichiers: bytes) -> dict[str, bytes]:
    base = [
        EXPORT.Fichier(EXPORT.MODELE_README, b"# Public\n", 0o644),
        EXPORT.Fichier(EXPORT.COMMENTAIRES_PUBLICS, publics.encode(), 0o644),
        EXPORT.Fichier(EXPORT.INTERNES, internes.encode(), 0o644),
    ]
    declarations = [EXPORT.Fichier(f"02_ease/src/ease/candidats/{n}.yaml", c, 0o644) for n, c in fichiers.items()]
    return {f.chemin.rsplit("/", 1)[-1]: f.contenu for f in EXPORT.choisir(base + declarations)}


def test_les_declarations_nouvelles_sortent_sans_leurs_commentaires() -> None:
    contenu = "# forfait fictif\nfiche:\n  # accès fictif\n  nom: Fictif\n".encode()
    deja = f"- 02_ease/src/ease/candidats/deja.yaml {hashlib.sha256(contenu).hexdigest()}\n"
    sortis = _choisir(deja, "- 02_ease/src/ease/candidats/interne.yaml\n", deja=contenu, neuve=contenu, interne=contenu)
    assert sortis["deja.yaml"] == contenu and "interne.yaml" not in sortis
    assert sortis["neuve.yaml"].decode().splitlines() == [EXPORT.COMMENTAIRES_RETIRES, "fiche:", "  nom: Fictif"]
    with pytest.raises(EXPORT.ExportImpossible, match="n'est plus le fichier publié"):
        _choisir(deja, "", deja=contenu + b"# neuf\n")
    with pytest.raises(EXPORT.ExportImpossible, match="en fin de ligne"):
        _choisir("", "", neuve=b"tarif: 1 # forfait fictif\n")
    with pytest.raises(EXPORT.ExportImpossible, match="manque au commit"):
        EXPORT.choisir([EXPORT.Fichier(EXPORT.MODELE_README, b"# Public\n", 0o644)])


def test_le_retrait_des_commentaires_ne_change_aucune_declaration_de_l_atelier() -> None:
    chemins = [c for d in EXPORT.DECLARATIONS for c in sorted((EXPORT.RACINE / d).glob("*.yaml"))]
    assert chemins
    for chemin in chemins:
        contenu = chemin.read_bytes()
        publie = (EXPORT.RACINE / EXPORT.COMMENTAIRES_PUBLICS).is_file()
        if publie and chemin.relative_to(EXPORT.RACINE).as_posix() in (
            EXPORT.RACINE / EXPORT.COMMENTAIRES_PUBLICS
        ).read_text(encoding="utf-8"):
            continue  # sort tel quel
        assert yaml.safe_load(EXPORT.sans_commentaires(chemin.name, contenu)) == yaml.safe_load(contenu), chemin.name
