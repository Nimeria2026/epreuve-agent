# ADR 0013 : les instantanés d'OpenRouter dans le protocole

Date : 2026-10-29
Statut : accepté

## Problème rencontré

Le protocole, partie 6, dit que le jour d'une publication les scores publiés de τ²-bench se gardent
dans le dépôt, en instantané daté d'OpenRouter (JSON, sous licence CC BY 4.0), plutôt qu'en relevé à
la main. La sortie du 28/10 ne l'a pas fait (remarque 47 de sa relecture R10 ; JOURNAL, entrées 365
et 367). Le 2026-10-29, `make instantane-tau2 DATE=2026-10-28` garde le classement exporté ce jour-là
par OpenRouter dans `00_docs/protocole/tau2_openrouter/2026-10-28.json` ; la garde le refuse :
`.json` n'est pas permis dans `00_docs/` (JOURNAL, entrée 369).

## Décision

`.json` devient permis dans la zone `00_docs`. Il n'y est attendu que sous
`00_docs/protocole/tau2_openrouter/`, un fichier par jour, gardé tel qu'OpenRouter le sert : c'est une
source datée du protocole, que l'export public emporte avec lui (`00_docs/protocole/`), hors de
l'empreinte des témoins (`00_docs/` en est déjà exclu). Les données d'une publication y lisent les
scores publiés et en écrivent le jour, le chemin et l'empreinte (`instantane_tau2`).

## Alternatives écartées

- Dans chaque publication de `08_publications/` : celle du 28/10 est figée et ne peut plus le
  recevoir, et un instantané sert aussi les données de travail, avant toute publication.
- Dans `11_bancs_publics/` : c'est le paquet Python qui sert τ²-bench à EASE ; ses entrées de premier
  niveau sont du code et ses tests.
- Dans `99_local/` : rien n'y sort, et le protocole promet l'instantané dans le dépôt.
- Le convertir en `.csv`, permis dans `00_docs/` : ce ne serait plus le fichier servi par OpenRouter,
  dont l'empreinte se vérifie.

## Conséquences

`arborescence.toml` passe en version 13 (ADR 0013) : `.json` s'ajoute aux extensions de `00_docs`.
EASE : `ease.instantane_tau2`, `make instantane-tau2`. Le protocole, partie 6, n'est pas réécrit : il
décrit déjà ce qui se fait désormais.
