# ADR 0014 : la garde à chaque écriture d'OpenCode

Date : 2026-10-29
Statut : accepté

## Problème rencontré

Sous Claude Code, la garde de l'arborescence refuse une écriture hors du plan au moment même où elle
se fait (`.claude/settings.json`, crochet PreToolUse). Sous OpenCode, qui reprend l'atelier à partir
de novembre 2026 (JOURNAL, entrées 306 et 347), elle ne passe qu'au commit : un fichier mal placé
n'est refusé qu'une fois le travail fait, et c'est à Alexandre de le déplacer. Le PLAN le notait
depuis le 2026-10-27 ; le greffon qui le corrige doit vivre dans `.opencode/plugins/`, le seul
dossier où OpenCode découvre les greffons d'un projet, et le plan du dépôt n'a pas de `.opencode/`
(JOURNAL, entrée 371).

## Décision

Un dossier `.opencode/` à la racine, comme `.claude/` : réglages d'OpenCode propres à l'atelier.
Son greffon `plugins/garde.ts` s'accroche à l'évaluation des permissions d'OpenCode et refuse, avec
le motif de la garde, l'écriture d'un chemin hors du plan ; il lance la garde existante sans en
recopier les règles. OpenCode peut y écrire un `package.json` et son verrou pour les dépendances des
greffons : ils sont prévus ; `node_modules/` est déjà ignoré.

## Alternatives écartées

- Déclarer un greffon rangé ailleurs, dans `09_outillage/`, par la configuration : la forme exacte
  de cette déclaration n'est pas documentée pour la version 2, alors que la découverte dans
  `.opencode/plugins/` l'est.
- Une permission `edit` refusée par motifs dans `opencode.json` : elle recopierait le plan, et les
  deux finiraient par diverger.
- Rien, la garde au commit : c'est le problème.

## Conséquences

`arborescence.toml` passe en version 14 (ADR 0014) : `.opencode` s'ajoute aux dossiers de la racine,
avec sa zone (`plugins/`, `package.json`, les verrous ; extensions `.ts` et `.json`). Le greffon ne
sort pas dans le dépôt public, qui procède par liste de ce qui sort.
