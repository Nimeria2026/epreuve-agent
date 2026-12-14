# Fiche du moteur : Strata 0.2.23, Inkling-2-Mini (SQ-20 v2)

Fiche officielle du serveur de modèle du candidat `agent_seul_inkling_2_mini_strata_0223_reglages_graines`.
Relevée le 2026-11-28 sur le poste de mesure, par `strata --version`, `strata components engines`, le
plan de `strata launch` et le journal du moteur. Le préréglage tel que Strata le garde est à côté,
sans sa clé : `strata_inkling_2_mini_sq20_0223.json`. Première fiche sous cette version : ses runs
ne s'assemblent ni avec ceux de la fiche de Strata 0.2.21 (`strata_inkling_2_mini_sq20.md`), ni avec
ceux d'aucun autre moteur.

## Le modèle et le moteur

- Modèle : Inkling-2-Mini, quantifié par Strata en SQ-20, version v2 du fichier :
  19 374 768 128 octets (18,0 Gio) dans
  `~/Modeles/strata/models/inkling-2-mini/Inkling-2-Mini-SQv2-20.strata`, avec son lecteur d'images
  v2 (636 551 168 octets, éteint ici) et ses 26 178 678 octets de jetons, inchangés depuis le
  2026-11-24 ; le paquet que Strata en tire : `~/Modeles/strata/packs/inkling-2-mini-sq-20/tokenizer`.
  Architecture `inkling2_loop`, lecture des images comprise (configuration d'installation de Strata).
  Le plan de Strata le donne à 21 Go. Le fichier de la fiche de 0.2.21
  (`Inkling-2-Mini-SQ-20.strata`, 19 346 685 952 octets) a été remplacé par cette version v2 le
  2026-11-28 ; il n'est plus sur le disque.
- Strata 0.2.23, Control 0.1.70 ; moteur `strata-inkling` 0.1.71, forme `inkling2` (build
  `8db8753d5585+cuda13.0`, CUDA 13.0, architectures 75, 80, 86, 89 et 120). L'application est passée
  de 0.2.21 à 0.2.23 le 2026-11-28 par `strata update` ; le moteur inkling 0.1.71 est le seul installé
  pour la forme `inkling2` (`strata components engines`), et la configuration d'avant la mise à jour
  est gardée dans `~/Modeles/strata/sauvegardes/strata_config_avant_0223_20261128_1508`.
- Machine : AMD Ryzen 9 7950X3D (16 cœurs, 32 fils), 62 Gio de mémoire vive, NVIDIA GeForce RTX
  3090 (24 Gio), pilote 595.99.02, noyau 7.0.0-34, Ubuntu 24.04.5.

## Le préréglage « inkling-0223 »

Écrit par Strata au premier lancement, le 2026-11-28, depuis les mêmes choix que le préréglage
`inkling-0220` de la fiche de 0.2.21, redits par `09_outillage/scripts/servir_strata_inkling.sh` :

| Choix | Valeur |
|---|---|
| Contexte | 131 072 jetons |
| Images | coupées (le lecteur d'images v2 existe, il n'est pas chargé) |
| Prédiction des jetons | DFlash 2, un fichier posé à côté du modèle : `dflash2.safetensors`, 551 600 700 octets ; il ne se choisit pas par `--drafting` |
| Requêtes en parallèle | une seule |
| Réglage | aucun, `tune` à `skip` |
| Cache de la conversation | celui de Strata, `kv` non fixé |
| Poids des experts | 14,66 Go sur la carte, 0 en mémoire vive |
| Accès | cet ordinateur seul, port 30003, clé d'API (celle de STRATA_API_KEY dans le .env) |
| Nom servi | `inkling-2-mini-sq-20` (`/v1/models`, contexte annoncé de 131 072 jetons) |

Ce que le moteur exécute alors, relevé dans son journal le 2026-11-28 :

```
strata-inkling --serve --native ~/Modeles/strata/models/inkling-2-mini/Inkling-2-Mini-SQv2-20.strata \
  --max-context 131072 --vram-experts-gb 14.66 --draft dflash2 --draft-beam 1 --draft-adapt
```

Et comment il place le modèle, d'après le même journal :

- sur la carte : les couches et la tête (3,67 Go) et les 3 072 experts (14,66 Go, contre 15,68 Go
  pour le fichier de 0.2.21) ; 3 286 Mio libres après le chargement ;
- pour le cache des jetons : 24 576 jetons sur la carte et 106 496 en mémoire vive (3 328 Mio), la
  carte n'ayant pas de quoi tenir les 131 072 ; le lot de lecture reste de 512 jetons ;
- DFlash 2 occupe 331 Mio de poids et 15 Mio de travail, 427 Mio de carte en tout, ses codebooks en
  mémoire vive, poids de blocs en Q8 et SF4 ; il reste 889 Mio libres.

Le lanceur de Strata mesure une fois par installation si le drafter apporte assez. Relevé du
2026-11-28 : 1,38 fois plus vite avec DFlash 2 (1,82 fois sur du code, 1,05 fois en conversation),
pour un seuil de 1,10 ; sans drafter, la même sonde donne 72 jetons par seconde.

## Ce que donnent les premiers appels, le 2026-11-28

Des appels directs sous 0.2.23, peu nombreux : de quoi vérifier le format, pas de quoi conclure une
vitesse.

| Appel | Sortie | Débit |
|---|---|---|
| Paragraphe demandé, 420 jetons rendus, arrêté par la longueur | texte normal | 70,8 jetons/s |
| Lecture d'un document par un outil | `tool_calls` bien formés, arguments en JSON | sans objet |

- Le raisonnement revient dans la réponse : `reasoning_content` de 872 caractères sur le paragraphe,
  235 sur l'appel d'outil. La configuration du candidat ne le renvoie pas au tour suivant, comme
  celle de la variante `agent_seul_inkling_2_mini_strata_raisonnement` le fait.
- Le décodage a changé. Sous 0.2.21, sans température, le serveur décodait au plus probable : le
  même texte à chaque appel. Sous 0.2.23, mesuré le 2026-11-28 par des appels répétés : sans
  température ni graine, quatre appels identiques rendent trois textes distincts ; à température 0,
  deux appels rendent le même texte. La graine, seule ou avec une température, ne reproduit plus un
  tirage : la graine 1 rend deux fois le même texte mais la graine 4 en rend deux différents, et à
  température 1.0, trois appels à la même graine rendent trois textes. Les répétitions d'un run
  varieront donc, graine ou pas, et la graine n'assure plus la reproductibilité qu'elle avait sous
  0.2.21.
- L'appel d'outil revient au format attendu par l'agent (`finish_reason: tool_calls`).

## Lancer, vérifier, arrêter

```
make strata-inkling-0223                       # vérifie, montre le plan, lance avec le moniteur
strata launch --status                          # ce qui tourne
strata launch --stop --preset inkling-0223      # l'arrêter
```

`make strata-inkling-0223` passe par `09_outillage/scripts/servir_strata_inkling.sh`. Avant, la garde
refuse un Strata d'une autre version que 0.2.23, ou un préréglage de lancement qui diffère de
`strata_inkling_2_mini_sq20_0223.json` sur ses choix (`09_outillage/scripts/verifier_strata.py
inkling-0223`), puis une carte qui n'a pas 23 000 Mio libres, moins de 16 000 Mio de mémoire vive
disponibles, ou un port 30003 déjà pris. `make strata-inkling`, celui du préréglage `inkling-0220` et
de la fiche de 0.2.21, refuse depuis le passage en 0.2.23.

## Ce que les runs en gardent

- La fiche de chaque run note la machine (« Strata 0.2.23 (moteur inkling2 0.1.71), DFlash 2, un
  créneau, contexte de 131 072 jetons ») et l'empreinte des consignes, qui compte la configuration
  de l'agent et `strata_inkling_2_mini_sq20_0223.json`. Les runs du préréglage `inkling-0220`, qui
  comptent `strata_inkling_2_mini_sq20.json`, ne s'assemblent donc pas avec ceux-ci, et la fiche de
  chaque run des candidats d'Inkling déjà mesurés ne change pas.
- L'électricité relevée est celle de la carte seule.

## Limites

- Un run à la fois, et Strata seul. Le 2026-10-25, deux choses en parallèle ont manqué la mémoire et
  reçu des refus HTTP 503.
- Un seul créneau, donc un seul appel servi à la fois ; le banc n'envoie de toute façon qu'une
  requête à la fois.
- Le modèle est quantifié par Strata en SQ-20, v2 du fichier : un écart avec une autre route peut
  venir de la quantification, et un écart avec la fiche de 0.2.21 peut venir du fichier comme du
  moteur.
- La garde ne contrôle ni les fichiers du modèle ni le moteur au-delà de la version de
  l'application (0.2.23) : les tailles ci-dessus permettent de les revérifier. Une mise à jour du
  Control ou du moteur demande une fiche nouvelle, pas une retouche de celle-ci.
