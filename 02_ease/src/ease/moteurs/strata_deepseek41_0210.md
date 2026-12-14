# Fiche du moteur : Strata, DeepSeek V4.1 Flash 1017 (IST-DAS 2,25 bits)

Fiche officielle du serveur de modèle du candidat `agent_seul_deepseek_flash_strata_0210`. Copie de
`strata_deepseek41.md`, où changent la version de Strata (0.2.10, build 0.1.56) et celle du moteur DeepSeek (0.1.56). Elle ne remplace
pas la fiche d'origine, qui reste celle des runs faits sous Strata 0.2.8 : deux fiches, deux machines,
deux ensembles de runs qui ne s'assemblent pas. Ce candidat est un essai de la v2, jamais assemblé avec
les runs d'octobre. Tout ce qui suit et qui date du 2026-10-30 ou du 2026-11-03 a été relevé sous
Strata 0.2.8 ; ce qui n'a pas été mesuré sous 0.2.10 est marqué `?` et à relever au premier
lancement. Le préréglage tel que Strata le garde est à côté, sans sa clé :
`strata_deepseek41_0210.json` (le même que `strata_deepseek41.json`, qui ne porte pas de version de
Strata).

## Le modèle et le moteur

- Modèle : DeepSeek-V4.1-Flash-1017, quantifié par ISTA-DASLab en GSQ-RCO, jeu IST-DAS 2,25 bits
  (IQ2_XS), le plus gros des trois jeux du dépôt (2,00 et 1,75 bits pour les autres) : 155 Go de
  modèle en quatre fichiers (`DeepSeek-V4.1-Flash-1017-GSQ-RCO-IQ2_XS-0000N-of-00004.gguf`, de
  36 771 591 232 à 39 535 776 992 octets), la table n-gramme commune (`DeepSeek-V4.1-Flash-Engram-
  IQ4_NL.gguf`, 110 595 290 816 octets) et le petit modèle DSpark (7 976 914 240 octets), en tout
  274 Go, dans `~/Modeles/strata/models/` ; le paquet que Strata en tire :
  `~/Modeles/strata/packs/deepseek-v4.1-flash-ist-das-2.25bpw`. Le plan de Strata du 2026-10-30 le
  donne à environ 7,3 % au-dessus de la perplexité du modèle d'origine, 2 à 3 % sur le code et le
  travail d'agent ; la sortie de ce plan n'a pas été gardée.
- Strata 0.2.10 (build 0.1.56), moteur DeepSeek 0.1.56, CUDA 13. Le moteur passe de 0.1.54 (fiche
  d'origine) à 0.1.56 : `strata update --check` du 2026-11-05 annonçait une mise à jour du moteur DeepSeek de 0.1.54 vers 0.1.56 (445 Mo), et les notes de la version 0.2.10 de Strata (GitHub, Niko1221/Strata,
  releases) disent DeepSeek 0.1.55 puis 0.1.56, lecture du prompt 1,2 à 1,7 fois plus rapide sur
  d'autres machines, génération inchangée (chiffres d'autres machines, non mesurés ici). Le moteur
  0.1.56 est à installer par Alexandre (`strata update --no-control`) avant le premier lancement, et à
  confirmer par `strata components engines` ; son installation et son démarrage de test
  sous 0.2.10 : `?`, à relever au premier lancement. L'installation 0.2.4.2 entière est copiée dans
  `~/Modeles/strata/sauvegardes/strata_0.2.4.2_2026-10-30/`.
- Machine : AMD Ryzen 9 7950X3D (16 cœurs, 32 fils), 62 Gio de mémoire vive (les fiches du 26 octobre
  en notent 60, pour la même machine), NVIDIA GeForce RTX 3090 (24 Gio), disque NVMe FIKWOT FN970 de
  2 To, Ubuntu 24.04.

## Le préréglage « deepseek41 »

Créé le 2026-10-30 par `strata launch --family deepseek41 --model ist-das-2.25bpw --context 128k
--vision off --access local --port 30002 --tune quick --save-preset deepseek41`.

| Choix | Valeur |
|---|---|
| Contexte | 131 072 jetons |
| Images | coupées |
| Qualité | pleine, six experts par mot : le choix de Strata sur ce poste, que le préréglage ne fixe pas |
| Requêtes en parallèle | une seule, selon le plan de Strata |
| Réglage | aucun (`tune` à `skip` depuis le 2026-11-03) ; `strata presets list` ne connaît que flash-next |
| Drafter | DSpark automatique (`--dspark auto`), laissé à Strata |
| Accès | cet ordinateur seul, port 30002, clé d'API (celle de STRATA_API_KEY dans le .env) |
| Nom servi | `deepseek-v4.1-flash` (`/v1/models`) |

Ce que le moteur exécute alors, relevé dans son journal le 2026-10-30 :

```
strata-dsv41 --serve --pack ~/Modeles/strata/packs/deepseek-v4.1-flash-ist-das-2.25bpw \
  --max-context 131072 --eos 1 --vision off --dspark auto --dspark-conf 0.65
```

Le 2026-11-03, un lancement sans ces deux choix a laissé Strata régler le modèle tout seul. Le réglage
a imposé `--dspark on --dspark-block 3 --cpu-threads 16` et la carte n'a plus gardé que 914 experts
(12,77 Go) au lieu des 1 407 de la fiche du 30 octobre : la génération est tombée de 9 à 13,5 jetons
par seconde vers 4,7 à 7,5. Le préréglage porte donc désormais `tune` à `skip` et `--dspark auto`
dans `extra`, et `make strata-deepseek` les redit, avec un flux de mise à jour fermé : un lancement
sans lui avait commencé à télécharger un moteur `engine-dsv41` 0.1.56, qui aurait remplacé le 0.1.54
des runs de référence sans le dire. Avec ces choix, la carte garde 1 360 experts (13,62 Go) et
3 536 places en mémoire vive, au plus près du placement du 30 octobre.

Et comment il place le modèle, d'après le même journal :

- sur la carte : les couches et la tête (5,86 Go), 1 407 des 15 360 experts (14,07 Go) ; 546 Mio
  restent libres ;
- en mémoire vive : une réserve de 38,4 Go pour les experts les plus sollicités (3 376 places),
  dimensionnée par Strata sur les 50,4 Go libres après les poids de la carte (51,6 Go avant) ;
- sur le disque : le reste des 13 953 experts calculés par le processeur, lus en place dans les
  fichiers du modèle ;
- DSpark n'est pas chargé : les experts sont bien plus gros que la carte, et sa vérification ne
  gagnerait rien.

## Ce que donnent les premiers appels, le 2026-10-30 (sous Strata 0.2.8)

Aucun appel n'a encore été mesuré sous 0.2.10 : vitesse de génération, vitesse de lecture, nombre
d'experts gardés sur la carte, mémoire vive réservée et mémoire de la carte occupée valent `?`, à
relever au premier lancement. Les chiffres ci-dessous sont ceux de 0.2.8 et ne se reportent pas.

- Un appel avec un outil revient au format attendu par l'agent (`tool_calls`, `finish_reason:
  tool_calls`) ; le raisonnement, dans `reasoning_content`, comme l'API officielle.
- Sans effort de raisonnement demandé, cet appel est revenu sans raisonnement ; avec
  `reasoning_effort: high`, avec. L'API officielle raisonne par défaut avec l'effort high : la
  configuration du candidat le demande donc (`configurations/deepseek_flash_strata.yaml`).
- Génération : 9 à 10 jetons par seconde sur les réponses courtes, 13,5 à 13,9 sur les longues.
  Lecture d'une consigne neuve : lente, 9 à 23 jetons par seconde sur ces petits essais ; le cache
  de conversation reprend ce qui a déjà été lu (1 042 jetons sur 1 059 au tour suivant).

## Lancer, vérifier, arrêter

```
make strata-deepseek-0210                     # vérifie, montre le plan, lance avec le moniteur
strata launch --status                        # ce qui tourne
strata launch --stop --preset deepseek41      # l'arrêter
```

`make strata-deepseek-0210` (`09_outillage/scripts/servir_strata_deepseek.sh`, avec
`POA_STRATA_VERIF=deepseek41-0210`) lance le même préréglage `deepseek41` en redisant ses choix
(contexte, images, accès, port, `--tune skip`, `--dspark auto`, flux de mise à jour fermé). Avant, il
refuse :

- un Strata d'une autre version que 0.2.10, ou un préréglage de lancement qui diffère de
  `strata_deepseek41_0210.json` par ses choix (`09_outillage/scripts/verifier_strata.py
  deepseek41-0210`) ;
- une carte qui n'a pas 23 000 Mio libres, moins de 50 000 Mio de mémoire vive disponibles, ou un
  port 30002 déjà pris.

## Ce que les runs en gardent

- La fiche de chaque run note la machine (Strata 0.2.10, moteur 0.1.56, contexte de 131 072
  jetons) et l'empreinte des consignes, qui compte la configuration de l'agent et
  `strata_deepseek41_0210.json`. Un préréglage nouveau change donc cette empreinte : ses runs ne
  s'assemblent pas avec les anciens.
- Depuis le 2026-11-03, le préréglage porte `tune` à `skip` et `--dspark auto` dans `extra` : la
  ligne de commande du moteur reste celle du 30 octobre, mais le fichier de référence a changé,
  donc les runs de ce jour ne s'assemblent pas avec ceux d'octobre et se comparent à la main.
- L'électricité relevée est celle de la carte seule ; la mémoire vive, le processeur et le disque,
  qui portent la plus grande part du modèle, n'y sont pas.

## Limites

- Un run à la fois, et Strata seul : aucun run par API à côté, et ni Flash-Next ni Qwen 27B
  chargés. La mémoire vive libre au lancement dimensionne la réserve des experts : moins de mémoire
  ne change pas le modèle servi, seulement la vitesse, donc la marge sous les délais
  (3 600 s par appel, 7 200 s par exécution).
- La lecture des consignes neuves est lente ; le cache de conversation la limite d'un tour à
  l'autre, pas entre deux essais.
- La garde ne contrôle ni les fichiers du modèle ni le moteur au-delà de la version de Strata :
  les tailles ci-dessus permettent de les revérifier.
- Ce candidat mesure le modèle compressé à 2,25 bits, pas celui de l'API : un écart entre les deux
  peut venir de la compression.
- Les poids sont ceux de la version 1017, celle que l'API sert sous ce nom. Mesurer en local garde
  les tâches cachées sur le poste pour la suite ; cela ne change rien au fait que la version mesurée
  a pu les voir par l'API (limites du constat de novembre).
