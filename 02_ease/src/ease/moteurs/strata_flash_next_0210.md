# Fiche du moteur : Strata 0.2.10, Qwen3.8-Flash-Next (IQ3_S)

Fiche du serveur de modèle des candidats `agent_seul_qwen_flash_next_strata_0210` et de ses
reproductions. Elle ne remplace pas `strata_flash_next.md`, qui reste celle des runs publiés faits
sous Strata 0.2.4.2 : deux fiches, deux machines, deux ensembles de runs qui ne s'assemblent pas.
Relevée le 2026-11-03 sur le poste de mesure, par `strata --version`, `strata update --check`, le
préréglage de lancement et le journal du moteur. Le préréglage tel que Strata le garde est à côté,
sans sa clé, `strata_flash_next_0210.json`.

## Le modèle et le moteur

- Modèle : Qwen3.8-Flash-Next, quantifié en IQ3_S (GSQ-RCO), 84 Go en deux fichiers, dans
  `~/Modeles/strata/models/IQ3_S/`, paquet `~/Modeles/strata/packs/iq3_s`.
- Strata 0.2.10, Control 0.1.56, moteur Qwen 0.1.56, CUDA 13, installés le 2026-11-03 par
  `strata update` depuis 0.2.8. Les moteurs 0.1.48 et 0.1.54 restent installés, et l'installation
  0.2.4.2 entière est dans `~/Modeles/strata/sauvegardes/strata_0.2.4.2_2026-10-30/`.
- Machine : AMD Ryzen 9 7950X3D (16 cœurs, 32 fils), 62 Gio de mémoire vive, NVIDIA GeForce RTX
  3090 (24 Gio), pilote 595.99.02, noyau 7.0.0-34, Ubuntu 24.04. Overclocking de la carte remis à
  zéro avant les mesures du jour.

## Le préréglage flash-next-0210

Copié du préréglage `flash-next` le 2026-11-03, mêmes choix sauf deux, qui viennent du constat de la
journée.

| Choix | Valeur |
|---|---|
| Contexte | 131 072 jetons |
| Cache de la conversation | int8 |
| Images | coupées |
| Prédiction des jetons | Auto, qui charge DFlash2 ici (0,7 Go) au lieu de la couche MTP (5,2 Go) |
| Requêtes en parallèle | une seule, la condition pour que DFlash2 soit choisi |
| Réglage | aucun, `tune` à `skip` |
| Cache de conversation | celui de Strata ; `--kv-grow` a été essayé et retiré, voir plus bas |
| Fenêtres de prompt | celles de Strata ; `--prefill 32768` a été essayé et retiré |
| Accès | cet ordinateur seul, port 30001, clé d'API (celle de STRATA_API_KEY dans le .env) |

Ce que le moteur exécute alors, relevé dans son journal le 2026-11-03 :

```
strata --serve --pack ~/Modeles/strata/packs/iq3_s \
  --native ~/Modeles/strata/models/IQ3_S/Qwen3.8-Flash-Next-GSQ-RCO-IQ3_S-00001-of-00002.gguf \
  --ple-gguf ~/Modeles/strata/models/IQ3_S/Qwen3.8-Flash-Next-GSQ-RCO-IQ3_S-00002-of-00002.gguf \
  --expert-profile ~/.local/share/strata/terminal/0.1.49.2/data/expert-profile.bin \
  --expert-cache auto --prefill auto --spec 4 --spec-min-p 0.5 --mtp ~/Modeles/strata/mtp/rt \
  --max-context 131072 --kv int8 --batch 3
```

Le moteur 0.1.56 ajoute une ligne au démarrage, absente de 0.1.48, `R4 hit path ON, resident
experts are computed on the GPU`, avec 4 754 experts résidents décidés sur la carte.

## Le balayage des réglages, le 2026-11-03

Trois réglages essayés un par un, même requête pour chacun, sur le préréglage de balayage
`flash-next-sweep` et non sur celui de mesure.

| Réglage | Décodage, 300 jetons | Lecture de 71 jetons | Experts résidents |
|---|---|---|---|
| sans | 89,0 jetons/s | 129,0 jetons/s | 4 754 |
| `--kv-grow` | 95,5 jetons/s | 145,9 jetons/s | 8 619 |

Le cache de conversation alloué à la demande rend la mémoire au cache des experts, qui passe de
4 754 à 8 619 entrées et le décodage de 89,0 à 95,5 jetons par seconde.

Sur un prompt de 44 000 jetons, lu à froid, un prompt neuf par essai pour que le cache de
conversation ne serve pas la mesure :

| Fenêtres | Lecture de 44 000 jetons |
|---|---|
| automatique | 18 248 ms, 2 398 jetons/s |
| 16 384 | 17 626 ms, 2 495 jetons/s |
| 32 768 | 17 281 ms, 2 545 jetons/s |

Les deux gagnants sont donc dans le préréglage. `--spec` et `--draft-conf`, en revanche, ne se
règlent pas par `--set` : la commande les ignore et Strata garde ses choix, 6 brouillons et une
confiance de 0,5.

Retirés depuis, sur un échec du même jour. Avec les deux réglages ensemble, t55 à cinq répétitions
donne 1 réussite sur 5, score 0,52, et treize étapes en moyenne au lieu de trente-trois : la
première répétition se déroule normalement, 47 étapes, et les quatre suivantes s'arrêtent au bout de
quatre ou cinq étapes. Le journal du moteur montre pourquoi, quatre fois de suite, `conversation
cache: skip parking (snapshot, plus grand que le budget disponible)`. Le cache de conversation, réduit par
`--kv-grow`, ne garde plus l'historique d'un tour à l'autre, et le modèle croit la tâche finie. Les
deux réglages sont donc sortis du préréglage, et la piste se tranchera par un essai à deux
répétitions, une variable à la fois.

## Ce que donnent les trois configurations, le 2026-11-03

Même appel, même texte, `max_tokens` de 300, une requête par configuration, relevés du journal du
moteur. Aucune répétition, donc aucun intervalle.

| Configuration | Lecture de 71 jetons | 300 jetons | Total | Décodage |
|---|---|---|---|---|
| 0.2.4.2, 3 créneaux, MTP | 733 ms, 96,9 jetons/s | 3 938 ms | 4,68 s | 76,2 jetons/s |
| 0.2.10, 3 créneaux, MTP | 769 ms, 92,3 jetons/s | 4 202 ms | 4,99 s | 71,4 jetons/s |
| 0.2.10, 1 créneau, DFlash2 | 550 ms, 129,0 jetons/s | 3 370 ms | 3,94 s | 89,0 jetons/s |

La version seule n'apporte rien ici, la deuxième ligne est même un peu plus lente que la première,
ce qui tient au bruit d'une requête unique. Le gain vient du drafter et du créneau unique, 16,8 % en
décodage, 33 % en lecture de prompt et 15,8 % de temps total en moins.

## Lancer, vérifier, arrêter

```
make strata-0210                                # vérifie, montre le plan, lance avec le moniteur
strata launch --status                          # ce qui tourne
strata launch --stop --preset flash-next-0210   # l'arrêter
```

`make strata-0210` passe par `09_outillage/scripts/servir_strata.sh`, avec `POA_STRATA_PRESET` à
`flash-next-0210`. Avant, la garde refuse un Strata d'une autre version que 0.2.10, ou un préréglage
de lancement qui diffère de `strata_flash_next_0210.json` sur ses choix
(`09_outillage/scripts/verifier_strata.py flash-next-0210`), puis la carte, la mémoire vive et le
port.

## Ce que les runs en gardent

- La fiche de chaque run note la machine, `Strata 0.2.10 (moteur 0.1.56), DFlash2, un créneau,
  contexte de 131 072 jetons`, et l'empreinte des consignes, qui compte la configuration de l'agent
  et `strata_flash_next_0210.json`.
- L'électricité relevée est celle de la carte seule.

## Une configuration de travail, pas une configuration figée

Ce couple préréglage et déclaration est écrit pour mesurer, pas pour figer un résultat. Strata sort
des versions toutes les semaines ou presque, et 0.2.9 comme 0.2.10 ont déjà déplacé les vitesses de
prompt. La fiche et la déclaration se mettent donc à jour avec chaque version retenue, et une
nouvelle version du moteur demande une nouvelle entrée, pas une retouche de celle-ci. Rien ici
n'entre dans le constat v1, qui reste celui de `strata_flash_next.md` sous 0.2.4.2.

## Limites

- Un run à la fois, et Strata seul. Le 2026-10-25, deux choses en parallèle ont manqué la mémoire et
  reçu des refus HTTP 503.
- Un seul créneau, donc un seul appel servi à la fois. DFlash2 le demande, et le banc n'envoie de
  toute façon qu'une requête à la fois.
- Le moteur à partage toutes cartes de 0.2.10, qui est sa grosse nouveauté, demande exactement deux
  cartes NVIDIA de capacité 8.6 ou 12.0. Avec une seule 3090, il ne s'applique pas.
- Les correctifs d'appels d'outils de 0.2.8 et 0.2.10, dont le passage de 92,9 à 98,3 % d'appels lus
  correctement, n'ont pas été mesurés ici. Seul un run de tâches le dira.
- Les trois mesures ci-dessus portent sur une requête chacune. Un écart de quelques pour cent ne
  veut rien dire à cette résolution.
