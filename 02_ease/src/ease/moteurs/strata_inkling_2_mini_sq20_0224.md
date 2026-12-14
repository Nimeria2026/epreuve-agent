# Fiche du moteur : Strata 0.2.24, Inkling-2-Mini (SQ-20 v2, cache FP8)

Fiche officielle du serveur de modèle du candidat `agent_seul_inkling_2_mini_strata_0224`. Relevée le
2026-12-02 sur le poste de mesure, par `strata --version`, `strata components engines`, le plan de
`strata launch`, le journal du moteur et des appels directs. Le préréglage tel que Strata le garde est
à côté, sans sa clé : `strata_inkling_2_mini_sq20_0224.json`. Ses runs ne s'assemblent ni avec ceux
des fiches de 0.2.21 et de 0.2.23, ni avec ceux d'aucun autre moteur.

## Le modèle et le moteur

- Modèle : Inkling-2-Mini (Thinking Machines, sorti le 2026-11-20), quantifié par Strata en SQ-20,
  version v2 du fichier : `~/Modeles/strata/models/inkling-2-mini/Inkling-2-Mini-SQv2-20.strata`,
  19 374 768 128 octets ; drafter DFlash 2, `dflash2.safetensors`, 551 600 700 octets ; jetons,
  26 178 678 octets ; lecteur d'images v2, 636 551 168 octets, éteint. Mêmes tailles que sous 0.2.23.
- Strata 0.2.24, Control 0.1.72 ; moteur `inkling2` 0.1.72 (CUDA 13.0), le seul installé : le 0.1.71
  est supprimé le 2026-12-02, comme la sauvegarde de l'installation en 0.2.23.
- Note de version : https://github.com/Niko1221/Strata/releases/tag/v0.2.24, lue le 2026-12-02. Sur une
  carte NVIDIA, le cache des clés et valeurs d'Inkling passe en FP8 par défaut, ce qui change les
  textes ; `--kv fp16` rend ceux de 0.2.23. La note ne donne aucune mesure de qualité du FP8. Alexandre
  choisit le FP8 le 2026-12-02.
- Machine : AMD Ryzen 9 7950X3D, 62 Gio de mémoire vive, NVIDIA GeForce RTX 3090 (24 Gio), pilote
  595.99.02, noyau 7.0.0-34, Ubuntu 24.04.

## Le préréglage `inkling-0224`

| Choix | Valeur |
|---|---|
| Contexte | 131 072 jetons |
| Images | coupées |
| Cache des clés et valeurs | FP8, écrit par `--kv fp8` |
| Prédiction des jetons | DFlash 2, le fichier posé à côté du modèle |
| Requêtes en parallèle | une seule |
| Réglage | aucun, `tune` à `skip` |
| Accès | cet ordinateur seul, port 30003, clé d'API (celle de STRATA_API_KEY dans le .env) |
| Nom servi | `inkling-2-mini-sq-20` |

Ce que le moteur exécute, d'après son journal :

```
strata-inkling --serve --native ~/Modeles/strata/models/inkling-2-mini/Inkling-2-Mini-SQv2-20.strata \
  --max-context 131072 --vram-experts-gb 14.66 --kv fp8 --draft dflash2 --draft-beam 1 --draft-adapt
```

- Sur la carte : le tronc (3,67 Go) et les 3 072 experts, aucun en mémoire vive ; lot de lecture de
  512 jetons ; DFlash 2 prend 434 Mio ; 1 450 Mio libres après le chargement.
- Cache des jetons : 86 016 sur la carte et 45 056 en mémoire vive (726 Mio), contre 24 576 et
  106 496 sous 0.2.23.
- Sonde du lanceur sur le drafter : 1,43 fois le débit sans drafter (code 2,03, conversation 1,01),
  pour un seuil de 1,10.

## Les appels du 2026-12-02

83 appels directs, par les scripts `appels.py`, `appels2.py` et `appels3.py` de
`99_local/brouillons/2026-12-02_inkling_0224/`, réponses dans `appels.jsonl`. Deux réponses sont dites
identiques quand le raisonnement, le texte et les appels d'outils le sont.

### Répétitions

| Réglages | Appels | Textes distincts |
|---|---|---|
| aucun | 5 | 3 (les trois derniers identiques) |
| température 0 | 5 | 1 |
| Unsloth, sans graine | 5 | 1, le même que les trois derniers sans réglage |
| Unsloth, graine 1 | 5 | 1 |
| Unsloth, graine 4 | 5 | 2, en alternance |
| Unsloth, effort high, sans graine, autres requêtes intercalées, deux questions | 4 et 4 | 2 (le premier seul) et 1 |
| Unsloth, effort high, graines 1 à 5, deux tours | 5 et 5 | 5 par tour ; d'un tour à l'autre, seule la graine 3 redonne son texte |
| température 0, effort high, autres requêtes intercalées | 3 | 1 |

- Sans graine, à température 1.0, les répétitions sortent presque toujours identiques. La graine par
  répétition les fait différer : la configuration la garde.
- Un tirage ne se reproduit pas à coup sûr à graine égale. Les runs ne sont pas reproductibles à
  l'identique.
- À température 0, le premier appel d'une question diffère parfois des suivants (relevé sur la
  troisième question, aux efforts non nommé, medium et high). La cause n'est pas vérifiée.

### Effort de raisonnement

- L'éditeur donne `high`, soit 0,9, par défaut (https://huggingface.co/blog/inkling2mini, 2026-11-20 ;
  gabarit `chat_template.jinja` du modèle). Unsloth n'en dit rien.
- Strata applique `low` à une requête qui n'en nomme aucun (`serve/inkling_dialect.py`, Control
  0.1.72, `STRATA_INKLING_EFFORT` absent du préréglage). À température 0, les appels sans effort et à
  `low` rendent le même texte (547 caractères de raisonnement) ; `medium` en rend 1 203, `high` 1 509
  puis, au premier appel, 2 140.
- `none` rend un raisonnement vide.
- La configuration envoie `reasoning_effort: high`.

### Raisonnement renvoyé

- Le raisonnement revient dans `reasoning_content`.
- Renvoyé avec le tour de l'assistant, il entre dans le prompt : même échange avec un appel d'outil,
  169 jetons sans lui, 222 avec, 462 avec un raisonnement allongé à la main. Le gabarit officiel
  reprend le raisonnement des tours précédents. La configuration le renvoie.
- Les appels d'outils reviennent en `tool_calls` bien formés.

## Lancer, vérifier, arrêter

```
make strata-inkling-0224                       # vérifie, montre le plan, lance avec le moniteur
strata launch --status                         # ce qui tourne
strata launch --stop --preset inkling-0224     # l'arrêter
```

La garde (`09_outillage/scripts/verifier_strata.py inkling-0224`) refuse un Strata d'une autre version
que 0.2.24 ou un préréglage de lancement dont les choix diffèrent de la copie du dépôt ; le script
refuse une carte sans 23 000 Mio libres, moins de 16 000 Mio de mémoire vive disponibles ou un port
30003 pris. Le préréglage a été écrit au premier lancement du 2026-12-02, par `strata launch
--save-preset inkling-0224`, avec `--api-key-env STRATA_API_KEY`.

Avec une clé, `/v1/models` répond 401 sans elle ; la sonde du banc, qui n'en envoie pas, vise
`/health`.

## Le moteur 0.1.73

Strata a installé et pris de lui-même un moteur `inkling2` 0.1.73 le 2026-12-04. Il reste installé
(Alexandre, le même jour) ; les runs de cette fiche sont ceux du 0.1.72, et la garde refuse tant que
Strata ne reprend pas celui-ci.

## Limites

- Un run à la fois sur la carte.
- La quantification SQ-20 et le cache FP8 peuvent expliquer un écart avec une autre route.
- La garde refuse un moteur d'une autre version que 0.1.72 (depuis le 2026-12-04) ; elle ne contrôle
  pas les fichiers du modèle. Une mise à jour de Strata ou de son moteur demande une fiche nouvelle.
- L'électricité relevée est celle de la carte seule.
