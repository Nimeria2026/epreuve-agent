# Négovelle

Les données de Négovelle, troisième PME fictive du banc (ADR 0006) : un grossiste qui vend des
fournitures aux professionnels, à Vaumoreau-sur-Indre, commune inventée de l'Indre, au lundi
6 juillet 2026. Son cadrage est
`00_docs/sources/2026-10-17_cadrage_negoce_de_gros.md`.

Contenu :

- `etats/v1/`, l'état de départ des tâches du socle : `entreprise/` écrit à la main, dont
  `societe.yaml`, qui déclare la société aux services ; `dossiers/`, `messagerie/`, `facturation/`
  et `ventes/` produits par `09_outillage/scripts/generer_negovelle_v1.py` (`make donnees`), d'après
  `etats/v1/inventaire.yaml` ;
- `complements/`, un dossier par tâche, courte ou de la tranche longue, avec ses courriels non lus,
  leurs pièces, et les pièces que la tâche ajoute ou remplace dans l'état (une commande, un bon de
  livraison, une ligne de relevé). Tous sont produits par
  `09_outillage/scripts/generer_complements_negovelle.py`, qui lit `etats/v1/` pour les chiffrer ;
  `--verifier` dit si un complément écrit diffère de ce qu'il produit ;
- `etats/v2/`, v1 et les sections 18 à 24 du manuel (lot 4 de la v2, ADR 0015), l'état des tâches de la v2 ;
  `dossiers/`, `messagerie/`, `facturation/` et `ventes/` en sont produits par
  `09_outillage/scripts/generer_donnees_negovelle_v2.py`.

Les compléments des tâches cachées de Négovelle iront dans
`07_societes/prive/complements/negovelle/`.

Ses jeux de tâches, à côté de ses données :

- `taches_v1/`, figé : `socle/` (jeu `negovelle`) et `dure/` (jeu `negovelle_dure`) ; leurs gestes
  sont dans `02_ease/src/ease/solutions_negovelle.py` et `solutions_negovelle_dure.py` ;
- `taches_v2/courtes/` et `taches_v2/longues/` : les jeux `v2_negovelle` et `v2_negovelle_longues`,
  leurs gestes dans leur `temoins.yaml` ;
- `reserve_longues/` : la tranche longue d'avant la v2, jeu `negovelle_dure_v2`, en réserve ; ses
  gestes sont dans `solutions_negovelle_dure_v2.py`.

Les règles communes des tâches sont dans `07_societes/README.md`.
