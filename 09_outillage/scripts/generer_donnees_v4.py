"""Génère l'état initial v4 de la PME fictive Calorelle : v3 et les ajouts au manuel du lot 2 de la v2.

v4 part de la génération de v3 (generer_donnees_v3.py) et ne change que le manuel et ce qui en
dérive (ADR 0015, point 3 ; 00_docs/sources/2026-10-31_plan_ecriture_v2.md, lot 2) :
- dans commun/, le manuel, l'annuaire et la fiche de l'entreprise recalculés depuis v4/entreprise/,
  dont le manuel porte en plus la section 9 (réclamations, remboursements et gestes commerciaux,
  qui fait passer le planning en 10) et les sections 11 à 14 (une demande qui se lit de deux façons, la
  relance des factures de clients, le recrutement, le changement de syndic ; texte validé par
  Alexandre le 2026-11-05, 99_local/brouillons/manuel_calorelle/ajouts.md).
Le reste est celui de v3, à l'octet près : messagerie, planning, facturation, devis et leurs PDF.
Les données que les nouvelles sections supposent (suivi et factures de clients, candidatures et
fiches de poste, procès-verbaux de syndic) sont celles de chaque tâche : elles viennent de leur
complément. Le dossier entreprise/ reste écrit à la main. Rejouable à l'octet près. Tout est fictif.

Usage, depuis la racine du dépôt :
    uv run python 09_outillage/scripts/generer_donnees_v4.py              # régénère
    uv run python 09_outillage/scripts/generer_donnees_v4.py --verifier   # contrôle sans écrire

Codes de sortie : 0 à jour ou régénéré, 1 données périmées.
"""

from __future__ import annotations

import argparse
import filecmp
import shutil
import sys
import tempfile
from pathlib import Path

import generer_donnees_v1 as v1
import generer_donnees_v3 as v3
from ease.chargement import dossier_etat

RACINE = v1.RACINE
V4 = dossier_etat("v4", "calorelle", RACINE)
GENERES = v3.GENERES


def commun(etat: v1.Etat) -> None:
    """Le manuel, l'annuaire et la fiche de l'entreprise de v4, à la place de ceux de v3."""
    for chemin in (
        "dossiers/commun/manuel_procedures.md",
        "dossiers/commun/annuaire.md",
        "dossiers/commun/fiche_entreprise.md",
    ):
        if chemin not in etat.fichiers:
            raise ValueError(f"fichier absent de v3 : {chemin}")
        del etat.fichiers[chemin]
    v1.commun(etat, V4 / "entreprise")
    etat.ecrire("dossiers/commun/fiche_entreprise.md", (V4 / "entreprise" / "fiche_entreprise.md").read_bytes())


def construire() -> v1.Etat:
    """v3 en mémoire, puis les ajouts de v4."""
    etat = v3.construire()
    commun(etat)
    return etat


def ecarts(etat: v1.Etat) -> list[str]:
    """Différences entre les données présentes dans v4 et une génération fraîche."""
    with tempfile.TemporaryDirectory() as dossier:
        frais = Path(dossier)
        v1.ecrire(etat, frais)
        messages: list[str] = []
        for partie in GENERES:
            attendus = {p.relative_to(frais) for p in (frais / partie).rglob("*") if p.is_file()}
            presents: set[Path] = set()
            if (V4 / partie).exists():
                presents = {p.relative_to(V4) for p in (V4 / partie).rglob("*") if p.is_file()}
            messages += [f"absent : {p}" for p in sorted(attendus - presents)]
            messages += [f"en trop : {p}" for p in sorted(presents - attendus)]
            messages += [
                f"différent : {p}"
                for p in sorted(attendus & presents)
                if not filecmp.cmp(frais / p, V4 / p, shallow=False)
            ]
        return messages


def main() -> int:
    analyse = argparse.ArgumentParser(description=(__doc__ or "Génère les données v4.").splitlines()[0])
    analyse.add_argument("--verifier", action="store_true", help="contrôle sans rien écrire")
    args = analyse.parse_args()
    etat = construire()
    if args.verifier:
        messages = ecarts(etat)
        if messages:
            print(f"Données v4 à régénérer ({len(messages)} écart(s)) :", file=sys.stderr)
            for message in messages[:20]:
                print(f"  {message}", file=sys.stderr)
            return 1
        print(f"Données v4 à jour ({len(etat.fichiers)} fichiers).")
        return 0
    for partie in GENERES:
        shutil.rmtree(V4 / partie, ignore_errors=True)
    v1.ecrire(etat, V4)
    print(f"Données v4 générées : {len(etat.fichiers)} fichiers dans {V4.relative_to(RACINE)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
