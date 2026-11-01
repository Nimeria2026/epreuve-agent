"""make sortie : le jour de la sortie en une commande, les deux publications identiques à ce qui a été
relu (chantier B du cadrage du 2026-10-28, alléger les garde-fous ; JOURNAL, entrée 369)."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import ease.publier
import pytest
from ease.donnees_publication import provenance_instantane
from ease.publier import Temoins
from ease.sortie import SortieImpossible, comparer_aux_relus, premiere_difference, sortir
from test_publier import PUBLIQUE, _depot, _git, _run  # pyright: ignore[reportPrivateUsage]

RUN = "2026-10-21_120000_ref_a"
INSTANTANE = "00_docs/protocole/tau2_openrouter/2026-11-01.json"


def _atelier(tmp_path: Path, journal: str = "## 4. 2026-11-03 : le constat de novembre\n") -> Path:
    atelier = _depot(tmp_path / "atelier")
    (atelier / "JOURNAL_PUBLIC.md").write_text(f"# Journal public\n\n{journal}", encoding="utf-8")
    instantane = atelier / INSTANTANE
    instantane.parent.mkdir(parents=True)
    instantane.write_text('{"snapshot_date": "2026-11-01"}\n', encoding="utf-8")
    _git(atelier, "add", "JOURNAL_PUBLIC.md", INSTANTANE)
    _git(atelier, "commit", "-q", "-m", "journal public et instantané")
    _run(atelier / "99_local" / "runs", RUN, [(PUBLIQUE.identifiant, 1)], "ref_a")
    return atelier


def _donnees(atelier: Path, sujet: str) -> dict[str, Any]:
    provenance = provenance_instantane(atelier / INSTANTANE) | {"fichier": INSTANTANE}
    return {"sujet": sujet, "socle": {"runs": {"ref_a": [RUN]}}, "instantane_tau2": provenance}


def _textes(sujet: str, donnees: dict[str, Any]) -> dict[str, Any]:
    return {"titre": f"Le {sujet}, sur {len(donnees['socle']['runs'])} référence"}


def _relire(atelier: Path, jour: str = "2026-11-01", **change: dict[str, Any]) -> None:
    """Les données de travail relues, telles que make publication les a écrites, à une autre heure."""
    for sujet in ("constat", "premier_post"):
        dossier = atelier / "99_local" / "publication" / f"{jour}_{sujet}"
        dossier.mkdir(parents=True)
        donnees = _donnees(atelier, sujet) | {"produit_le": "2026-11-01"}
        (dossier / "donnees.json").write_text(json.dumps(donnees), encoding="utf-8")
        (dossier / "textes.json").write_text(json.dumps(change.get(sujet, _textes(sujet, donnees))), encoding="utf-8")


def _sortir(atelier: Path, date: str = "2026-11-03") -> list[Path]:
    return sortir(
        date,
        "2026-11-01",
        atelier,
        atelier,
        temoins=lambda _: Temoins([], {"terrains": ["jouet"], "empreinte": None, "repris": True}),
        calculer=lambda sujet, jour: _donnees(atelier, sujet) | {"produit_le": "2026-11-03", "jour": jour},
        textes=_textes,
    )


def _video(_: dict[str, Any]) -> dict[str, str]:
    return {"video": "essai"}


@pytest.fixture(autouse=True)
def _sans_video(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ease.publier, "donnees_video", _video)


def _rien(_: Path) -> None:
    return None


def test_une_donnee_qui_differe_arrete_la_sortie_avant_d_ecrire(tmp_path: Path) -> None:
    atelier = _atelier(tmp_path)
    _relire(atelier)
    # Le calcul reçoit le jour de l'instantané des données relues, pas celui de la sortie.
    with pytest.raises(SortieImpossible, match=r"constat, donnees\.json : jour"):
        _sortir(atelier)
    assert not (atelier / "08_publications").exists()


def test_la_sortie_identique_aux_relus(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    atelier = _atelier(tmp_path)
    _relire(atelier)
    jours: list[str] = []

    def calculer(sujet: str, jour: str) -> dict[str, Any]:
        jours.append(jour)
        return _donnees(atelier, sujet) | {"produit_le": "2026-11-03"}

    dossiers = sortir(
        "2026-11-03",
        "2026-11-01",
        atelier,
        atelier,
        temoins=lambda _: Temoins([], {"terrains": ["jouet"], "empreinte": None, "repris": True}),
        calculer=calculer,
        textes=_textes,
    )
    assert [d.name for d in dossiers] == ["2026-11-03_constat", "2026-11-03_premier_post"]
    assert jours == ["2026-11-01", "2026-11-01"]
    for dossier in dossiers:
        assert (dossier / "manifeste.json").is_file()
        assert json.loads((dossier / "textes.json").read_text(encoding="utf-8"))["titre"].startswith("Le ")


def test_un_texte_qui_differe_de_ce_qui_a_ete_relu_arrete_tout_avant_d_ecrire(tmp_path: Path) -> None:
    atelier = _atelier(tmp_path)
    _relire(atelier, premier_post={"titre": "Un autre titre, relu avant une correction"})
    with pytest.raises(
        SortieImpossible, match=r"premier_post : .*premier_post, textes\.json : titre ; déjà écrit : 2026-11-03_constat"
    ):
        sortir(
            "2026-11-03",
            "2026-11-01",
            atelier,
            atelier,
            temoins=lambda _: Temoins([], {"terrains": ["jouet"], "empreinte": None, "repris": True}),
            calculer=lambda sujet, _: _donnees(atelier, sujet),
            textes=_textes,
        )
    assert not (atelier / "08_publications" / "2026-11-03_premier_post").exists()


@pytest.mark.parametrize(
    ("preparer", "motif"),
    [
        (_rien, "données relues introuvables pour constat"),
        (_relire, "n'a pas d'entrée datée du 2026-11-04"),
    ],
)
def test_ce_qui_manque_avant_la_sortie_se_dit(tmp_path: Path, preparer: Callable[[Path], None], motif: str) -> None:
    atelier = _atelier(tmp_path)
    preparer(atelier)
    with pytest.raises(SortieImpossible, match=motif):
        _sortir(atelier, "2026-11-04")


def test_un_instantane_change_depuis_la_relecture_est_refuse(tmp_path: Path) -> None:
    atelier = _atelier(tmp_path)
    _relire(atelier)
    (atelier / INSTANTANE).write_text('{"snapshot_date": "2026-11-01", "retouche": true}\n', encoding="utf-8")
    with pytest.raises(SortieImpossible, match="a changé depuis la relecture"):
        _sortir(atelier)


def test_la_premiere_difference_se_nomme_par_son_chemin(tmp_path: Path) -> None:
    assert premiere_difference({"a": {"b": [1, 2]}}, {"a": {"b": [1, 3]}}) == "a.b[1]"
    assert premiere_difference({"a": 1}, {"a": 1, "c": 2}) == "c"
    assert premiere_difference([1], [1, 2]) == " (1 éléments relus, 2 publiés)"
    assert premiere_difference({"x": [1]}, {"x": [1]}) is None
    (tmp_path / "donnees.json").write_text(json.dumps({"produit_le": "hier", "n": 1}), encoding="utf-8")
    (tmp_path / "textes.json").write_text(json.dumps({"t": "a"}), encoding="utf-8")
    assert comparer_aux_relus("constat", tmp_path, {"produit_le": "aujourd'hui", "n": 1}, {"t": "a"}) == []
    assert comparer_aux_relus("constat", tmp_path, {"n": 2}, {"t": "a"}) == ["constat, donnees.json : n"]


def test_le_constat_sort_seul_quand_le_premier_post_n_est_pas_refait(tmp_path: Path) -> None:
    # JOURNAL, entrée 384 : le constat de novembre sort sans premier post ; ses données relues suffisent.
    atelier = _atelier(tmp_path)
    _relire(atelier)
    for fichier in (atelier / "99_local" / "publication" / "2026-11-01_premier_post").iterdir():
        fichier.unlink()
    dossiers = sortir(
        "2026-11-03",
        "2026-11-01",
        atelier,
        atelier,
        temoins=lambda _: Temoins([], {"terrains": ["jouet"], "empreinte": None, "repris": True}),
        calculer=lambda sujet, _: _donnees(atelier, sujet) | {"produit_le": "2026-11-03"},
        textes=_textes,
        sujets=("constat",),
    )
    assert [d.name for d in dossiers] == ["2026-11-03_constat"]
    with pytest.raises(SortieImpossible, match="sujets de la sortie"):
        sortir("2026-11-03", "2026-11-01", atelier, atelier, sujets=("video",))
