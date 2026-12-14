# Calorelle

Les données initiales de Calorelle, la PME fictive du banc depuis l'étape 2, une entreprise de
chauffage et de plomberie (conception : `00_docs/sources/2026-10-05_conception_pme_fictive.md`) : son état de départ (`etats/`),
rechargé avant chaque exécution d'une tâche. Versionné : une tâche indique la version d'état
qu'elle attend. Ces états étaient dans `05_pme/donnees_initiales/` jusqu'au 2026-10-15 (ADR 0006), puis dans
le dossier des sociétés de `05_pme/` jusqu'à l'ADR 0019.

Contenu : `etats/v1/`, l'état des treize tâches des étapes 2 à 4 jusqu'au 2026-10-08, gardé pour
relire leurs runs ; `etats/v2/`, v1 et les ajouts de l'étape 5 (techniciens, planning, échéancier,
règles du manuel), l'état de tout le banc depuis l'entrée 90 du JOURNAL ; `etats/v3/`, v2 et la
tranche 5 (tarif et devis dans la facturation, règles des devis, des frais et de l'arrivée d'un
salarié, zone d'intervention), où passeront les 45 tâches (entrée 91) ; `etats/v4/`, v3, la section 9 et les sections 11 à 14 du manuel (lot 2 de la v2, ADR 0015), état des tâches de la v2 ; et `complements/`, un dossier par tâche qui en a
besoin (t06 à t13, puis celles de l'étape 5) posé sur l'état de sa tâche au départ de chacune de ses exécutions, et d'elles seules : ses
fichiers s'ajoutent, ou remplacent ceux de même chemin. Un état ne change donc pas pour les
tâches sans complément. Un run ne mélange jamais deux états. Les
compléments sont écrits par `09_outillage/scripts/generer_complements.py` (`make complements`).
Un complément ne contient que `entreprise/`, `dossiers/`, `messagerie/`, `facturation/` et un
`README.md` qui décrit le piège. Les dossiers partagés et la messagerie de v1 sont produits par
`09_outillage/scripts/generer_donnees_v1.py`, ceux de v2 et son planning par
`09_outillage/scripts/generer_donnees_v2.py`, qui part de v1, ceux de v3 et sa facturation par
`09_outillage/scripts/generer_donnees_v3.py`, qui part de v2, ceux de v4 par `09_outillage/scripts/generer_donnees_v4.py`, qui part de v3 (`make donnees`) ; le dossier
`entreprise/` de chaque état est écrit à la main. Sous `etats/` et `complements/`, les noms de fichiers sont libres (ADR 0003) :
une boîte porte le nom de son adresse, une pièce jointe garde le nom de son expéditeur.

Ses jeux de tâches, à côté de ses données :

- `taches_v1/`, figé : `socle/` (jeu `public`, t01 à t63, avec le `gravite.yaml` dont tous les jeux
  lisent les catégories), `dure/` (jeu `dure`) et `documents/` (jeu `documents`) ; leurs gestes sont
  dans `02_ease/src/ease/solutions_calorelle.py`, `solutions_calorelle_dure.py` et
  `solutions_documents.py` ;
- `taches_v2/courtes/` et `taches_v2/longues/` : les jeux `v2_calorelle` et `v2_calorelle_longues`,
  leurs gestes dans leur `temoins.yaml` ;
- `reserve_longues/` : la tranche longue d'avant la v2, jeu `dure_v2`, en réserve ; ses gestes sont
  dans `solutions_calorelle_dure.py`.

Les règles communes des tâches sont dans `07_societes/README.md`.
