"""make preparer-public : le commit du dépôt public et ses étiquettes, prêts à pousser, sans rien
pousser (chantier B du cadrage du 2026-10-28, alléger les garde-fous ; JOURNAL, entrée 369). Essayé
sur un dépôt public jetable, et un export simulé : celui d'exporter_public.py a ses propres tests."""

from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest
from ease.chargement import racine_depot


def _module() -> ModuleType:
    chemin = racine_depot() / "09_outillage" / "scripts" / "preparer_public.py"
    spec = importlib.util.spec_from_file_location("preparer_public", chemin)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["preparer_public"] = module
    spec.loader.exec_module(module)
    return module


PREPARER = _module()
DATE = "2026-11-03"


@pytest.fixture(autouse=True)
def _identite(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """L'identité git du commit public est celle du poste ; ici, celle d'un poste jetable."""
    maison = tmp_path / "maison"
    maison.mkdir()
    (maison / ".gitconfig").write_text("[user]\n\temail = essai@exemple.fr\n\tname = Essai\n", encoding="utf-8")
    monkeypatch.setenv("HOME", str(maison))


def _git(dossier: Path, *arguments: str) -> str:
    environnement = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    commande = ["git", "-c", "user.email=essai@exemple.fr", "-c", "user.name=Essai", *arguments]
    return subprocess.run(
        commande, cwd=dossier, check=True, capture_output=True, text=True, env=environnement
    ).stdout.strip()


def _ecrire(dossier: Path, fichiers: dict[str, str]) -> None:
    for chemin, contenu in fichiers.items():
        (dossier / chemin).parent.mkdir(parents=True, exist_ok=True)
        (dossier / chemin).write_text(contenu, encoding="utf-8")


def _depots(tmp_path: Path, etiquettes_publiques: tuple[str, ...] = ("protocole-v1",)) -> tuple[Path, Path]:
    """Un dépôt public avec l'export du 26/10, et un atelier dont le dernier commit porte la sortie."""
    distant = tmp_path / "public.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(distant))
    precedent = tmp_path / "precedent"
    precedent.mkdir()
    _git(precedent, "init", "-q", "-b", "main")
    _ecrire(precedent, {"README.md": "ancien\n", "retire.txt": "ne sort plus\n"})
    _git(precedent, "add", "-A")
    _git(precedent, "commit", "-q", "-m", "Export du 26/10")
    for etiquette in etiquettes_publiques:
        _git(precedent, "tag", etiquette)
    _git(precedent, "push", "-q", str(distant), "main", *etiquettes_publiques)
    atelier = tmp_path / "atelier"
    atelier.mkdir()
    _git(atelier, "init", "-q", "-b", "main")
    _ecrire(atelier, {".gitignore": "99_local/\n", "code.py": "x = 1\n"})
    _git(atelier, "add", "-A")
    _git(atelier, "commit", "-q", "-m", "départ")
    _git(atelier, "tag", "protocole-v1")
    _ecrire(atelier, {f"08_publications/{DATE}_{s}/manifeste.json": "{}\n" for s in ("constat", "premier_post")})
    _git(atelier, "add", "-A")
    _git(atelier, "commit", "-q", "-m", f"Publication du {DATE}")
    return atelier, distant


def _exporter(racine: Path, sortie: Path) -> None:
    _ecrire(sortie, {"README.md": "nouveau\n", f"08_publications/{DATE}_constat/manifeste.json": "{}\n"})


def test_le_commit_public_suit_le_precedent_et_porte_l_etiquette_de_la_sortie(tmp_path: Path) -> None:
    atelier, distant = _depots(tmp_path)
    r = PREPARER.preparer(DATE, atelier, distant=str(distant), exporter_commit=_exporter)
    sortie = r["sortie"]
    assert sortie == atelier / "99_local" / "export" / f"epreuve-agent_{DATE}"
    assert _git(sortie, "rev-parse", "HEAD~1") == _git(distant, "rev-parse", "main")
    assert _git(sortie, "diff", "--name-status", "HEAD~1", "HEAD").splitlines() == [
        f"A\t08_publications/{DATE}_constat/manifeste.json",
        "M\tREADME.md",
        "D\tretire.txt",
    ]
    # Le protocole est déjà étiqueté sur le dépôt public : seule l'étiquette de la sortie se pose.
    assert r["etiquettes"] == [f"publication-{DATE}"]
    assert _git(sortie, "rev-parse", f"publication-{DATE}") == _git(sortie, "rev-parse", "HEAD")
    assert "protocole v1 : publications du 2026-11-03" in r["message"]
    # Rien n'est poussé.
    assert _git(distant, "tag", "--list") == "protocole-v1"


def test_l_etiquette_du_protocole_se_pose_si_le_depot_public_ne_l_a_pas(tmp_path: Path) -> None:
    atelier, distant = _depots(tmp_path, etiquettes_publiques=())
    r = PREPARER.preparer(DATE, atelier, distant=str(distant), exporter_commit=_exporter)
    assert r["etiquettes"] == [f"publication-{DATE}", "protocole-v1"]


def test_ce_qui_n_est_pas_pret_est_refuse(tmp_path: Path) -> None:
    atelier, distant = _depots(tmp_path, etiquettes_publiques=("protocole-v1", f"publication-{DATE}"))
    with pytest.raises(PREPARER.PreparationImpossible, match=re.escape(f"déjà l'étiquette publication-{DATE}")):
        PREPARER.preparer(DATE, atelier, sortie=tmp_path / "a", distant=str(distant), exporter_commit=_exporter)
    with pytest.raises(
        PREPARER.PreparationImpossible, match=re.escape("2026-11-04_constat/manifeste.json n'est pas dans le commit")
    ):
        PREPARER.preparer("2026-11-04", atelier, distant=str(distant), exporter_commit=_exporter)
    (atelier / "code.py").write_text("x = 2\n", encoding="utf-8")
    with pytest.raises(PREPARER.PreparationImpossible, match="modifications non commitées"):
        PREPARER.preparer(DATE, atelier, distant=str(distant), exporter_commit=_exporter)
    _git(atelier, "checkout", "-q", "--", "code.py")
    (tmp_path / "b").mkdir()
    with pytest.raises(PREPARER.PreparationImpossible, match="existe déjà"):
        PREPARER.preparer(DATE, atelier, sortie=tmp_path / "b", distant=str(distant), exporter_commit=_exporter)
