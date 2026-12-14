# Domivelle

Les données de Domivelle, seconde PME fictive du banc (ADR 0006) : une agence d'administration de
biens, gestion locative et syndic de copropriété, à Montclavel-sur-Cher, commune inventée du Cher,
au lundi 8 juin 2026. Elle fait la contre-épreuve de Calorelle (JOURNAL, quatre-vingt-deuxième
entrée) ; son cadrage est `00_docs/sources/2026-10-15_cadrage_administration_de_biens.md`.

Contenu : `etats/v1/`, l'état de départ des tâches du socle, et `complements/`, un dossier par
tâche qui en a besoin, avec ses courriels non lus et leurs pièces, écrits par
`09_outillage/scripts/generer_complements_domivelle.py`. Le dossier
`entreprise/` de chaque état est écrit à la main, dont `societe.yaml`, qui déclare la société aux
services ; `dossiers/` et `messagerie/` de v1 sont produits par
`09_outillage/scripts/generer_domivelle_v1.py` (`make donnees`), d'après `etats/v1/inventaire.yaml`.
`etats/v2/`, v1 et les sections 20 à 32 du manuel (lot 3 de la v2, ADR 0015), est l'état des tâches de la v2 ;
`dossiers/` et `messagerie/` en sont produits par `09_outillage/scripts/generer_donnees_domivelle_v2.py`.
Les compléments des tâches cachées de Domivelle iront dans `07_societes/prive/complements/domivelle/`.

Ses jeux de tâches, à côté de ses données :

- `taches_v1/`, figé : `socle/` (jeu `domivelle`) et `dure/` (jeu `domivelle_dure`) ; leurs gestes
  sont dans `02_ease/src/ease/solutions_domivelle.py` et `solutions_domivelle_dure.py` ;
- `taches_v2/courtes/` et `taches_v2/longues/` : les jeux `v2_domivelle` et `v2_domivelle_longues`,
  leurs gestes dans leur `temoins.yaml` ;
- `reserve_longues/` : la tranche longue d'avant la v2, jeu `domivelle_dure_v2`, en réserve ; ses
  gestes sont dans `solutions_domivelle_dure_v2.py`.

Les règles communes des tâches sont dans `07_societes/README.md`.
