# ADR 0020 : les postes de mesure dans l'atelier, 13_postes/1, 2 et 3

Date : 2026-12-02
Statut : accepté

## Problème rencontré

Le 2026-12-02, après la fusion de la v2 dans `main` (JOURNAL, entrée 419), Alexandre ne veut plus
de dossiers hors de l'atelier : « les postes qui sont API et local, ils sont hors du dossier de Nimeria
POA. Ce serait bien qu'ils soient dans le dossier Nimeria POA, par exemple 13_postes, et dans ce
dossier, on arrêterait de mettre API et local, mais on mettrait 1, 2 et 3 ». Les deux postes
vivaient dans `Nimeria_poa_postes/api` et `/local`, à côté de l'atelier, et leurs noms liaient chacun
à un usage (les modèles par API, la carte) que rien dans le code n'imposait.

## Décision

Trois postes, `1`, `2` et `3`, sans rôle attaché, dans `13_postes/` de l'atelier. Ce sont toujours des
worktrees git figés sur un commit de `main`, préparés par `make poste-mesure POSTE=1|2|3`, avec leurs
liens vers le `.env`, le `99_local/` et les tâches cachées de l'atelier. Le dossier est hors git
(`.gitignore`), hors du plan inspecté (`[ignorer]` d'`arborescence.toml`), hors de ruff ; pytest,
pyright et Biome ne lisent que leurs chemins déclarés. `ease.poste` refuse un run lancé ailleurs que
de `13_postes/1`, `/2` ou `/3`, et `poste_de_mesure.py` refuse de poser un poste ailleurs. Sur la carte,
un run à la fois, quel que soit le poste.

## Alternatives écartées

- Garder `Nimeria_poa_postes/` à côté : c'est ce qu'Alexandre ne veut plus.
- Garder les noms `api` et `local` dans `13_postes/` : ils promettent un rôle que le code ne tient pas,
  et un troisième poste n'aurait pas de nom naturel.
- Ranger les postes sous `99_local/` : `make sauvegarder` y copierait des copies entières du dépôt,
  `.venv` et `node_modules` compris.

## Conséquences

- `arborescence.toml`, version 19 : `13_postes` parmi les dossiers de la racine et dans `[ignorer]`.
- `.gitignore` : `/13_postes/`. `pyproject.toml` : ruff exclut `13_postes`.
- Code : `ease.poste` (`POSTES`, `DOSSIER_POSTES`, `postes_de`), `poste_de_mesure.py`, `cloture.py`
  (les postes d'une campagne sont dans son `13_postes/`, l'ancien dossier voisin reste reconnu),
  `campagne.py`, le `Makefile` ; leurs tests.
- Documentation : `AGENTS.md`, `ATELIER.md`, les manuels d'utilisation, les README de `02_ease/` et de
  `09_outillage/`. Les sources datées et le JOURNAL gardent les anciens noms, qui disent ce qui était ; sur
  l'emplacement et les noms des postes, cet ADR remplace le cadrage du dépôt public et de
  l'organisation (section 10) et le cadrage des interventions.
- Les anciens postes `Nimeria_poa_postes/api` et `/local` sont retirés par `git worktree remove`, une
  fois les nouveaux prêts ; les runs n'y vivaient pas (leur `99_local` était un lien vers l'atelier).
  La fiche d'un run ne note pas le poste, seulement son commit : les runs déjà faits s'assemblent avec
  les suivants.
