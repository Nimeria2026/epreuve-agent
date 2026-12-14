"""Le poste de mesure (09_outillage/scripts/poste_de_mesure.py ; JOURNAL, entrée 108) : une copie
du dépôt figée sur un commit, ses liens vers le dossier de travail, et ses refus."""

from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path
from types import ModuleType

import pytest
from ease.chargement import dossier_prive, racine_depot

SCRIPT = racine_depot() / "09_outillage" / "scripts" / "poste_de_mesure.py"


def _module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("poste_de_mesure", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


POSTE = _module()


def _git(*arguments: str, dans: Path) -> str:
    environnement = POSTE.environnement_git() | {
        "GIT_AUTHOR_NAME": "essai",
        "GIT_AUTHOR_EMAIL": "essai@example",
        "GIT_COMMITTER_NAME": "essai",
        "GIT_COMMITTER_EMAIL": "essai@example",
    }
    sortie = subprocess.run(["git", *arguments], cwd=dans, env=environnement, capture_output=True, text=True)
    sortie.check_returncode()
    return sortie.stdout.strip()


@pytest.fixture
def depot(tmp_path: Path) -> Path:
    """Un petit dépôt : un fichier suivi, le .gitignore du projet, un .env, 99_local et prive."""
    principal = tmp_path / "Depot"
    principal.mkdir()
    _git("init", "--quiet", "--initial-branch=main", dans=principal)
    (principal / "arborescence.toml").write_text("version = 1\n", encoding="utf-8")
    (principal / ".gitignore").write_text((racine_depot() / ".gitignore").read_text(encoding="utf-8"), encoding="utf-8")
    _git("add", ".", dans=principal)
    _git("commit", "--quiet", "-m", "premier", dans=principal)
    (principal / ".env").write_text("CLE=fictive\n", encoding="utf-8")
    (principal / "99_local" / "runs").mkdir(parents=True)
    (principal / "07_societes" / "prive").mkdir(parents=True)
    return principal


def test_la_copie_se_cree_au_commit_avec_ses_liens_et_reste_propre(depot: Path) -> None:
    copie = depot / "13_postes" / "1"
    premier = _git("rev-parse", "HEAD", dans=depot)
    assert POSTE.preparer(depot, copie, "HEAD", installer=False) == premier
    assert _git("rev-parse", "HEAD", dans=copie) == premier
    for lien in (".env", "99_local", "07_societes/prive"):
        assert (copie / lien).is_symlink() and (copie / lien).resolve() == (depot / lien).resolve()
    assert _git("status", "--porcelain", dans=copie) == ""
    assert POSTE.dossier_principal(copie) == depot.resolve()


def test_un_chemin_non_normalise_vers_13_postes_est_accepte(depot: Path) -> None:
    # Un chemin qui passe par « .. » mais finit dans 13_postes/ (ADR 0020).
    premier = _git("rev-parse", "HEAD", dans=depot)
    detour = depot / "13_postes" / ".." / "13_postes" / "2"
    assert POSTE.preparer(depot, detour, "HEAD", installer=False) == premier
    assert _git("rev-parse", "HEAD", dans=depot / "13_postes" / "2") == premier
    # Le dossier de travail reste propre : 13_postes/ est ignoré par le .gitignore du projet.
    assert _git("status", "--porcelain", dans=depot) == ""


def test_la_copie_change_de_commit_sans_toucher_au_dossier_de_travail(depot: Path) -> None:
    copie = depot / "13_postes" / "1"
    premier = POSTE.preparer(depot, copie, "HEAD", installer=False)
    (depot / "nouveau.txt").write_text("suite\n", encoding="utf-8")
    _git("add", "nouveau.txt", dans=depot)
    _git("commit", "--quiet", "-m", "second", dans=depot)
    (depot / "brouillon.txt").write_text("en cours\n", encoding="utf-8")  # le travail continue
    second = POSTE.preparer(depot, copie, "HEAD", installer=False)
    assert second != premier and (copie / "nouveau.txt").is_file() and not (copie / "brouillon.txt").exists()
    assert POSTE.preparer(depot, copie, premier, installer=False) == premier
    assert not (copie / "nouveau.txt").exists()


def test_une_copie_modifiee_ou_un_run_en_cours_empechent_de_la_deplacer(
    depot: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    copie = depot / "13_postes" / "1"
    POSTE.preparer(depot, copie, "HEAD", installer=False)
    (copie / "arborescence.toml").write_text("version = 2\n", encoding="utf-8")
    with pytest.raises(POSTE.PosteImpossible, match="a des modifications"):
        POSTE.preparer(depot, copie, "HEAD", installer=False)
    _git("checkout", "--", "arborescence.toml", dans=copie)

    def un_run(dossier: Path) -> list[int]:
        return [4242]

    monkeypatch.setattr(POSTE, "runs_en_cours", un_run)
    with pytest.raises(POSTE.PosteImpossible, match=r"un run tourne .*4242"):
        POSTE.preparer(depot, copie, "HEAD", installer=False)
    for ailleurs in (depot / "mesure", depot.parent / "Depot_postes" / "1", depot / "13_postes" / "toto"):
        with pytest.raises(POSTE.PosteImpossible, match="se range dans"):
            POSTE.preparer(depot, ailleurs, "HEAD", installer=False)


def test_un_run_se_reconnait_a_sa_commande_et_a_son_dossier(tmp_path: Path) -> None:
    proc, copie = tmp_path / "proc", tmp_path / "copie"
    copie.mkdir()
    for numero, commande, dossier in [
        ("11", b"python\0-m\0ease.mesure\0agent_seul_deepseek_flash\0", copie),
        ("12", b"python\0-m\0ease.temoins\0", copie),
        ("13", b"python\0-m\0ease.mesure\0agent_seul_qwen_local\0", tmp_path),
    ]:
        (proc / numero).mkdir(parents=True)
        (proc / numero / "cmdline").write_bytes(commande)
        (proc / numero / "cwd").symlink_to(dossier)
    assert POSTE.runs_en_cours(copie, proc) == [11]


def test_un_run_ne_part_que_d_un_des_trois_postes_propre_et_dans_main(depot: Path) -> None:
    # ADR 0020 : trois postes, 1, 2 et 3, dans 13_postes/ de l'atelier.
    from ease.poste import DOSSIER_POSTES, POSTES, postes_de, refus_hors_poste

    assert POSTES == POSTE.POSTES == ("1", "2", "3") and DOSSIER_POSTES == POSTE.DOSSIER_POSTES
    assert postes_de(depot) == depot / "13_postes"
    api = postes_de(depot) / "1"
    POSTE.preparer(depot, api, "HEAD", installer=False)
    assert refus_hors_poste(api) is None
    refus = refus_hors_poste(depot)
    assert refus is not None and "n'est pas un poste" in refus
    nuit = postes_de(depot) / "nuit"
    nuit.mkdir()
    refus = refus_hors_poste(nuit)
    assert refus is not None and "n'est pas un poste" in refus
    (api / "arborescence.toml").write_text("version = 2\n", encoding="utf-8")
    refus = refus_hors_poste(api)
    assert refus is not None and "a des modifications" in refus
    _git("checkout", "--", "arborescence.toml", dans=api)
    _git("checkout", "--quiet", "-b", "essai", dans=depot)
    (depot / "essai.txt").write_text("hors de main\n", encoding="utf-8")
    _git("add", "essai.txt", dans=depot)
    _git("commit", "--quiet", "-m", "essai", dans=depot)
    POSTE.preparer(depot, api, "essai", installer=False)
    refus = refus_hors_poste(api)
    assert refus is not None and "n'est pas dans main" in refus


def test_l_image_du_banc_tient_lieu_de_poste(depot: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # L'image : l'archive d'un commit, sans dépôt git, son commit dans POA_COMMIT_IMAGE (entrée 304).
    from ease.poste import refus_hors_poste

    image = tmp_path / "image"
    image.mkdir()
    monkeypatch.delenv("POA_COMMIT_IMAGE", raising=False)
    refus = refus_hors_poste(image)
    assert refus is not None and "pas dans un dépôt git" in refus
    monkeypatch.setenv("POA_COMMIT_IMAGE", "0" * 40)
    assert refus_hors_poste(image) is None
    # La variable seule n'ouvre pas l'atelier : il a son dépôt git.
    refus = refus_hors_poste(depot)
    assert refus is not None and "n'est pas un poste" in refus


def test_un_jeu_de_la_v2_est_un_essai_tant_que_le_protocole_v2_n_est_pas_etiquete(depot: Path) -> None:
    # Depuis la fusion de la v2 dans main (décision d'Alexandre, 2026-12-02) : tout run part d'un commit
    # de main ; un jeu de la v2 y est un essai jusqu'à l'étiquette protocole-v2, un jeu de la v1 jamais.
    from ease.poste import ETIQUETTE_V2, est_essai_v2, postes_de, refus_hors_poste

    api = postes_de(depot) / "1"
    POSTE.preparer(depot, api, "main", installer=False)
    assert refus_hors_poste(api) is None
    assert est_essai_v2(api, "v2_calorelle") and est_essai_v2(api, "dure_v2")
    for jeu in ("public", "dure", None):
        assert not est_essai_v2(api, jeu)
    # L'étiquette posée sur un commit de main : les runs de la v2 qui en partent comptent.
    _git("tag", ETIQUETTE_V2, "main", dans=depot)
    POSTE.preparer(depot, api, "main", installer=False)
    assert not est_essai_v2(api, "v2_calorelle")
    # Un commit hors de main est refusé, jeu de la v2 compris : la dérogation de v2/preparation est close.
    _git("checkout", "--quiet", "-b", "v2/preparation", dans=depot)
    (depot / "v2.txt").write_text("hors de main\n", encoding="utf-8")
    _git("add", "v2.txt", dans=depot)
    _git("commit", "--quiet", "-m", "v2", dans=depot)
    POSTE.preparer(depot, api, "HEAD", installer=False)
    refus = refus_hors_poste(api)
    assert refus is not None and "n'est pas dans main" in refus


def test_l_image_sans_depot_marque_ses_runs_de_la_v2_comme_essais(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from ease.poste import est_essai_v2

    monkeypatch.setenv("POA_COMMIT_IMAGE", "0" * 40)
    assert est_essai_v2(tmp_path, "v2_calorelle") and not est_essai_v2(tmp_path, "public")


def test_le_nom_du_jeu_d_un_essai_v2_porte_la_marque_et_lui_seul() -> None:
    from ease.poste import (
        ANCIENNE_MARQUE_ESSAI_V2,
        MARQUE_ESSAI_V2,
        est_nom_d_essai_v2,
        nom_jeu_du_run,
        sans_marque_d_essai,
    )

    marque = nom_jeu_du_run("v2_calorelle", "v4", True)
    assert marque == f"{MARQUE_ESSAI_V2}v2_calorelle_v4" and est_nom_d_essai_v2(marque)
    officiel = nom_jeu_du_run("v2_calorelle", "v4", False)
    assert officiel == "v2_calorelle_v4" and not est_nom_d_essai_v2(officiel)
    assert not est_nom_d_essai_v2("pme_v3")
    # Les essais d'avant la fusion, partis de v2/preparation, restent reconnus et se lisent sans marque.
    ancien = f"{ANCIENNE_MARQUE_ESSAI_V2}v2_calorelle_v4"
    assert est_nom_d_essai_v2(ancien)
    assert (
        sans_marque_d_essai(ancien) == sans_marque_d_essai(marque) == sans_marque_d_essai(officiel) == "v2_calorelle_v4"
    )


def test_le_dossier_prive_est_celui_d_ease_et_l_ancien_ne_suit_pas(depot: Path) -> None:
    """ADR 0019, commit 10 : le lien vise le chemin d'ease.chargement.dossier_prive ; un dossier resté à
    l'ancien chemin ne suit pas dans la copie (le .gitignore copié du projet le tient encore hors de git)."""
    assert racine_depot() / POSTE.PRIVE == dossier_prive()
    assert {f"/{POSTE.PRIVE}", "/07_taches/prive"} <= set(POSTE.EXCLUS)
    (depot / "07_taches" / "prive").mkdir(parents=True)
    (depot / "07_taches" / "prive" / "c01_ancienne.yaml").write_text("secret\n", encoding="utf-8")
    copie = depot / "13_postes" / "1"
    POSTE.preparer(depot, copie, "HEAD", installer=False)
    assert not (copie / "07_taches").exists()
    assert _git("status", "--porcelain", dans=depot) == ""
