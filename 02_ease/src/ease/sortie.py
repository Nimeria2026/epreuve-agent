"""Le jour de la sortie en une commande (chantier B du cadrage du 2026-10-28, alléger les garde-fous,
B1 ; JOURNAL, entrée 369).

    make sortie DATE=AAAA-MM-JJ RELUS=AAAA-MM-JJ [SUJETS=constat]

Avant elle : les données de travail relues (R10), 99_local/publication/<RELUS>_<sujet>/, écrites par
make publication sur un instantané de τ²-bench gardé et commité ; l'entrée du journal public datée du
jour, commitée ; le code commité, dans main, avec son étiquette du protocole.

Elle écrit le constat, puis le premier post, chacun sur le même instantané que les données relues
(ou le seul constat, avec SUJETS=constat : le premier post n'est pas refait en novembre, JOURNAL,
entrée 384),
les témoins passés une fois ou repris sur la même empreinte du code ; elle refuse, avant d'écrire une
publication, au moindre chiffre ou texte différent de ce qui a été relu (ce que vérifiait
verifier_sortie.py le 28/10). Elle ne commite, n'exporte ni ne pousse rien : la suite s'affiche à la
fin (commit, make preparer-public, npm run sortie).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

from ease.chargement import racine_depot
from ease.publier import (
    PublicationImpossible,
    Temoins,
    _calculer,  # pyright: ignore[reportPrivateUsage]
    dossier_principal,
    publier,
    temoins_de_la_publication,
)
from ease.textes_publies import textes_controles

SUJETS_DE_LA_SORTIE = ("constat", "premier_post")
FICHIERS_RELUS = ("donnees.json", "textes.json")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


class SortieImpossible(Exception):
    """La sortie ne se fait pas ; le message dit pourquoi, et rien n'est écrit dans 08_publications."""


def premiere_difference(a: object, b: object, chemin: str = "") -> str | None:
    """Le premier endroit où deux contenus JSON diffèrent, écrit comme un chemin (socle.parts.x[2])."""
    if isinstance(a, dict) and isinstance(b, dict):
        da, db = cast(dict[str, object], a), cast(dict[str, object], b)
        for cle in sorted(set(da) | set(db)):
            sous = f"{chemin}.{cle}" if chemin else cle
            if cle not in da or cle not in db:
                return sous
            if (trouve := premiere_difference(da[cle], db[cle], sous)) is not None:
                return trouve
        return None
    if isinstance(a, list) and isinstance(b, list):
        la, lb = cast(list[object], a), cast(list[object], b)
        if len(la) != len(lb):
            return f"{chemin} ({len(la)} éléments relus, {len(lb)} publiés)"
        for i, (x, y) in enumerate(zip(la, lb, strict=True)):
            if (trouve := premiere_difference(x, y, f"{chemin}[{i}]")) is not None:
                return trouve
        return None
    return None if a == b else (chemin or "(racine)")


def _sans_date_de_calcul(contenu: object) -> object:
    return (
        {k: v for k, v in cast(dict[str, object], contenu).items() if k != "produit_le"}
        if isinstance(contenu, dict)
        else contenu
    )


def comparer_aux_relus(sujet: str, relus: Path, donnees: dict[str, Any], textes: dict[str, Any] | None) -> list[str]:
    """Ce qui diffère entre une publication calculée et les données de travail relues, sans la date de
    calcul (produit_le) ; vide si tout est identique."""
    ecarts: list[str] = []
    for nom, publie in (("donnees.json", donnees), ("textes.json", textes)):
        chemin = relus / nom
        if not chemin.is_file():
            ecarts.append(f"{sujet}, {nom} relu introuvable ({chemin})")
            continue
        lu = _sans_date_de_calcul(json.loads(chemin.read_text(encoding="utf-8")))
        calcule = _sans_date_de_calcul(json.loads(json.dumps(publie, ensure_ascii=False)))
        if (ou := premiere_difference(lu, calcule)) is not None:
            ecarts.append(f"{sujet}, {nom} : {ou}")
    return ecarts


def entree_du_journal_public(atelier: Path, date: str) -> bool:
    """L'entrée du journal public datée du jour de la sortie, écrite et relue avant elle."""
    chemin = atelier / "JOURNAL_PUBLIC.md"
    return (
        chemin.is_file()
        and re.search(rf"^## \d+\. {re.escape(date)}\b", chemin.read_text(encoding="utf-8"), re.M) is not None
    )


def instantane_des_relus(atelier: Path, relus: Path) -> str:
    """Le jour de l'instantané de τ²-bench sur lequel les données relues ont été calculées, vérifié
    inchangé depuis."""
    donnees = cast(dict[str, Any], json.loads((relus / "donnees.json").read_text(encoding="utf-8")))
    provenance = cast(dict[str, str] | None, donnees.get("instantane_tau2"))
    if provenance is None:
        raise SortieImpossible(f"{relus.name} : données relues sans instantané de τ²-bench ; refaire make publication")
    chemin = atelier / provenance["fichier"]
    if not chemin.is_file():
        raise SortieImpossible(f"l'instantané des données relues manque : {provenance['fichier']}")
    if f"sha256:{hashlib.sha256(chemin.read_bytes()).hexdigest()}" != provenance["empreinte"]:
        raise SortieImpossible(f"l'instantané {provenance['fichier']} a changé depuis la relecture")
    return provenance["date"]


def sortir(
    date: str,
    relus: str,
    racine: Path,
    atelier: Path,
    temoins: Callable[[str], Temoins] | None = None,
    calculer: Callable[[str, str], dict[str, Any]] | None = None,
    textes: Callable[[str, dict[str, Any]], dict[str, Any]] | None = None,
    sujets: tuple[str, ...] = SUJETS_DE_LA_SORTIE,
) -> list[Path]:
    """Écrit les publications du jour, chacune identique à ce qui a été relu ; rend leurs dossiers.
    calculer reçoit le sujet et le jour de l'instantané relu ; le mois vient de date."""
    inconnus = sorted(set(sujets) - set(SUJETS_DE_LA_SORTIE))
    if inconnus or not sujets:
        raise SortieImpossible(f"sujets de la sortie : {', '.join(SUJETS_DE_LA_SORTIE)}, pas {', '.join(inconnus)}")
    for valeur, nom in ((date, "DATE"), (relus, "RELUS")):
        if not DATE.fullmatch(valeur):
            raise SortieImpossible(f"{nom} illisible : {valeur} (AAAA-MM-JJ)")
    dossiers_relus = {
        s: atelier / "99_local" / "publication" / f"{relus}_{s}" for s in SUJETS_DE_LA_SORTIE if s in sujets
    }
    for sujet, dossier in dossiers_relus.items():
        if not all((dossier / f).is_file() for f in FICHIERS_RELUS):
            raise SortieImpossible(f"données relues introuvables pour {sujet} : {dossier}")
    if not entree_du_journal_public(atelier, date):
        raise SortieImpossible(
            f"JOURNAL_PUBLIC.md n'a pas d'entrée datée du {date} : l'écrire, la faire relire, la commiter"
        )
    instantanes = {instantane_des_relus(atelier, dossier) for dossier in dossiers_relus.values()}
    if len(instantanes) > 1:
        raise SortieImpossible("le constat et le premier post relus ne sont pas sur le même instantané de τ²-bench")
    instantane = instantanes.pop()

    def passer_par_defaut(sujet: str) -> Temoins:
        return temoins_de_la_publication(sujet, racine)

    def calculer_par_defaut(sujet: str, jour_instantane: str) -> dict[str, Any]:
        return _calculer(sujet, racine, jour_instantane, date)

    passer = temoins or passer_par_defaut
    calcul = calculer or calculer_par_defaut
    ecrire = textes or textes_controles
    ecrits: list[Path] = []
    for sujet in dossiers_relus:
        relus_du_sujet = dossiers_relus[sujet]
        try:
            ecrits.append(
                publier(
                    sujet,
                    date,
                    racine,
                    atelier,
                    lambda sujet=sujet: calcul(sujet, instantane),
                    lambda sujet=sujet: passer(sujet),
                    lambda donnees, sujet=sujet: ecrire(sujet, donnees),
                    lambda donnees, textes, sujet=sujet, relus=relus_du_sujet: comparer_aux_relus(
                        sujet, relus, donnees, textes
                    ),
                    tolere=tuple(f"08_publications/{d.name}/" for d in ecrits),
                )
            )
        except PublicationImpossible as erreur:
            deja = f" ; déjà écrit : {', '.join(d.name for d in ecrits)}" if ecrits else ""
            raise SortieImpossible(f"{sujet} : {erreur}{deja}") from erreur
    return ecrits


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(prog="python -m ease.sortie", description="Le jour de la sortie en une commande.")
    analyse.add_argument("--date", required=True, help="AAAA-MM-JJ, le jour de la sortie")
    analyse.add_argument("--relus", required=True, help="AAAA-MM-JJ, le jour des données de travail relues")
    analyse.add_argument(
        "--sujets", default=",".join(SUJETS_DE_LA_SORTIE), help="constat,premier_post (les deux par défaut)"
    )
    options = analyse.parse_args(arguments)
    racine = racine_depot()
    try:
        atelier = dossier_principal(racine)
        dossiers = sortir(options.date, options.relus, racine, atelier, sujets=tuple(options.sujets.split(",")))
    except (SortieImpossible, PublicationImpossible) as erreur:
        print(f"Sortie refusée : {erreur}", file=sys.stderr)
        return 1
    print(f"Sortie du {options.date} écrite, identique à ce qui a été relu :")
    for dossier in dossiers:
        runs = len(json.loads((dossier / "manifeste.json").read_text(encoding="utf-8"))["runs"])
        print(f"  {dossier.relative_to(atelier)} ({runs} runs)")
    chemins = " ".join(str(d.relative_to(atelier)) for d in dossiers)
    print("La suite, une commande après l'autre :")
    print(f'  cd {atelier} && git add {chemins} && git commit -m "Publication du {options.date}"')
    print(f"  cd {atelier} && make preparer-public DATE={options.date}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
