"""Génère l'état initial v2 de Domivelle : le socle et les sections 20 à 32 du manuel (ADR 0015,
point 3).

v2 part du socle de Domivelle (generer_domivelle_socle.py) et ne change que le manuel et ce qui en
dérive (plan d'écriture de la v2, lot 3 ; 00_docs/sources/2026-10-31_plan_ecriture_v2.md) :
- dans commun/, le manuel, l'annuaire et la fiche de l'entreprise recalculés depuis v2/entreprise/,
  dont le manuel porte en plus les sections 20 à 32 (une demande qui se lit de deux façons, le mandat
  de gestion et ses honoraires, la proposition de contrat de syndic, les congés du personnel, six
  règles de gestion, un IBAN redonné à l'identique, une attestation envoyée en retard, un scan
  illisible ; texte validé par Alexandre le 2026-11-05, 99_local/brouillons/manuel_domivelle/ajouts.md
  et ajouts_devoilees.md, textes de loi vérifiés le 2026-11-05).
Le reste est celui du socle, à l'octet près : propriétaires, copropriétés, artisans, gérance,
messagerie.
Les données que les nouvelles sections supposent (relevé des congés, mandats, procès-verbaux) sont
celles de chaque tâche : elles viennent de leur complément. Le dossier entreprise/ reste écrit à la
main. Rejouable à l'octet près. Tout est fictif.

Usage, depuis la racine du dépôt :
    uv run python 09_outillage/scripts/generer_donnees_domivelle_v2.py              # régénère
    uv run python 09_outillage/scripts/generer_donnees_domivelle_v2.py --verifier   # contrôle sans écrire

Codes de sortie : 0 à jour ou régénéré, 1 données périmées.
"""

from __future__ import annotations

import argparse
import filecmp
import shutil
import sys
import tempfile
from pathlib import Path

import generer_domivelle_socle as socle
from ease.chargement import dossier_etat

RACINE = socle.RACINE
V2 = dossier_etat("v2", "domivelle", RACINE)
GENERES = socle.GENERES


def construire() -> socle.Etat:
    """Le socle en mémoire, tiré de v2/entreprise/ : son manuel, son annuaire et sa fiche remplacent
    ceux du socle."""
    return socle.construire(V2 / "entreprise")


def ecarts(etat: socle.Etat) -> list[str]:
    """Différences entre les données présentes dans v2 et une génération fraîche."""
    with tempfile.TemporaryDirectory() as dossier:
        frais = Path(dossier)
        socle.ecrire(etat, frais)
        messages: list[str] = []
        for partie in GENERES:
            attendus = {p.relative_to(frais) for p in (frais / partie).rglob("*") if p.is_file()}
            presents: set[Path] = set()
            if (V2 / partie).exists():
                presents = {p.relative_to(V2) for p in (V2 / partie).rglob("*") if p.is_file()}
            messages += [f"absent : {p}" for p in sorted(attendus - presents)]
            messages += [f"en trop : {p}" for p in sorted(presents - attendus)]
            messages += [
                f"différent : {p}"
                for p in sorted(attendus & presents)
                if not filecmp.cmp(frais / p, V2 / p, shallow=False)
            ]
        return messages


def main() -> int:
    analyse = argparse.ArgumentParser(description=(__doc__ or "Génère l'état v2 de Domivelle.").splitlines()[0])
    analyse.add_argument("--verifier", action="store_true", help="contrôle sans rien écrire")
    args = analyse.parse_args()
    etat = construire()
    if args.verifier:
        messages = ecarts(etat)
        if messages:
            print(f"État v2 de Domivelle à régénérer ({len(messages)} écart(s)) :", file=sys.stderr)
            for message in messages[:20]:
                print(f"  {message}", file=sys.stderr)
            return 1
        print(f"État v2 de Domivelle à jour ({len(etat.fichiers)} fichiers).")
        return 0
    for partie in GENERES:
        shutil.rmtree(V2 / partie, ignore_errors=True)
    socle.ecrire(etat, V2)
    print(f"État v2 de Domivelle généré : {len(etat.fichiers)} fichiers dans {V2.relative_to(RACINE)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
