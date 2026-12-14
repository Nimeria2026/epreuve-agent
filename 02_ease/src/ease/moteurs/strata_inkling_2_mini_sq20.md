# Fiche du moteur : Strata 0.2.21, Inkling-2-Mini (SQ-20)

Fiche officielle du serveur de modèle du candidat `agent_seul_inkling_2_mini_strata`. Relevée le
2026-11-24 sur le poste de mesure, par `strata --version`, `strata components engines`, `strata
models inspect`, le plan de `strata launch` et le journal du moteur. Le préréglage tel que Strata le
garde est à côté, sans sa clé : `strata_inkling_2_mini_sq20.json`. C'est la première fiche de ce
modèle : ses runs ne s'assemblent avec ceux d'aucun autre.

## Le modèle et le moteur

- Modèle : Inkling-2-Mini, quantifié par Strata en SQ-20 : 19 346 685 952 octets (18,0 Gio) dans
  `~/Modeles/strata/models/inkling-2-mini/Inkling-2-Mini-SQ-20.strata`, avec son lecteur d'images
  (636 526 592 octets, éteint ici) et ses 26 178 678 octets de jetons ; le paquet que Strata en
  tire : `~/Modeles/strata/packs/inkling-2-mini-sq-20/tokenizer`. Architecture `inkling2_loop`,
  lecture des images comprise (configuration d'installation de Strata). Le plan de Strata le donne
  à 20 Go.
- Strata 0.2.21, Control 0.1.67 ; moteur `strata-inkling` 0.1.67 (build `eada4591cef1+cuda13.0`,
  CUDA 13, pilote NVIDIA 580.65 au minimum). L'application est passée de 0.2.10 à 0.2.20 puis à
  0.2.21 le 2026-11-24, par `strata update` ; le Control 0.1.66 et le moteur inkling 0.1.66 restent
  installés (`strata components engines`, `strata components rollback`), et l'installation 0.2.10
  entière est dans `~/Modeles/strata/sauvegardes/strata_0.2.10_avant_0220_20261124_0937.tar.gz`.
  La mise à jour de 0.2.21 a arrêté le modèle et l'a relancé avec les mêmes choix.
- Machine : AMD Ryzen 9 7950X3D (16 cœurs, 32 fils), 62 Gio de mémoire vive, NVIDIA GeForce RTX
  3090 (24 Gio), pilote 595.99.02, noyau 7.0.0-34, Ubuntu 24.04.5.

## Le préréglage « inkling-0220 »

Écrit par Strata au premier lancement, depuis les choix que redit
`09_outillage/scripts/servir_strata_inkling.sh` :

| Choix | Valeur |
|---|---|
| Contexte | 131 072 jetons |
| Images | coupées (le lecteur d'images existe, il n'est pas chargé) |
| Prédiction des jetons | DSpark Block-8, écrit dans le modèle : il ne se choisit pas |
| Requêtes en parallèle | une seule |
| Réglage | aucun, `tune` à `skip` |
| Cache de la conversation | celui de Strata, `kv` non fixé |
| Poids des experts | 15,68 Go sur la carte, 0 en mémoire vive (partage de la configuration d'installation) |
| Accès | cet ordinateur seul, port 30003, clé d'API (celle de STRATA_API_KEY dans le .env) |
| Nom servi | `inkling-2-mini-sq-20` (`/v1/models`, contexte annoncé de 131 072 jetons) |

Ce que le moteur exécute alors, relevé dans son journal le 2026-11-24 :

```
strata-inkling --serve --native ~/Modeles/strata/models/inkling-2-mini/Inkling-2-Mini-SQ-20.strata \
  --max-context 131072 --vram-experts-gb 15.68 --ram-experts-gb 0.00 --draft dspark
```

Et comment il place le modèle, d'après le même journal :

- sur la carte : les couches et la tête (3,67 Go) et les 3 072 experts (15,68 Go) ; 4 310 Mio libres
  après le chargement, 1 117 Mio une fois le cache des jetons et DSpark en place ;
- pour le cache des jetons : 60 672 jetons sur la carte et 70 400 en mémoire vive (2 200 Mio), la
  carte n'ayant pas de quoi tenir les 131 072 ;
- DSpark Block-8 occupe 78 Mio, et le lot de lecture est de 512 jetons, choisi par le moteur sur la
  mémoire libre.

## Ce que donnent les premiers appels, le 2026-11-24

Deux appels sous 0.2.21, aucune répétition : de quoi vérifier le format, pas de quoi conclure une
vitesse.

| Appel | Sortie | Débit |
|---|---|---|
| Paragraphe demandé, 26 jetons lus | 389 jetons, arrêt normal | 51,4 jetons/s |
| Lecture d'un document par un outil | `tool_calls` bien formés, arguments en JSON, contenu vide | sans objet |

- Le raisonnement ne revenait pas dans ces deux premières réponses : `raisonnement_renvoye` est donc nul
  dans la configuration de base. Corrigé le 2026-11-24 par trois appels directs sous 0.2.21 : le serveur
  renvoie un `reasoning_content` (208 caractères sur une multiplication, 150 sur une réponse qui appelle
  un outil). La variante `agent_seul_inkling_2_mini_strata_raisonnement` le renvoie au tour suivant.
- Sans `temperature`, le serveur décode au plus probable : trois graines (1, 2, 3) rendent le même texte.
  Avec `temperature` 1.0, trois graines rendent trois textes différents, et la même graine rend le même
  texte. Sans graine, un appel répété rend le même texte, même à `temperature` 1.0 ou 1.5 (appels directs du
  2026-11-24). La configuration de base décode donc au plus probable, et ses cinq répétitions sont
  identiques ; la variante `_graines`, qui envoie une graine sans température, l'est aussi (50 résultats,
  10 tâches sur 10, mêmes scores et mêmes étapes). Seule `_reglages_graines`, qui porte les deux, donne
  des répétitions distinctes.
- L'appel d'outil revient au format attendu par l'agent (`finish_reason: tool_calls`), comme Strata
  le fait pour Flash-Next.
- Le premier relevé, sous 0.2.20, donnait 50,8 jetons/s sur le même paragraphe : l'écart ne veut
  rien dire sur un appel.

## Lancer, vérifier, arrêter

```
make strata-inkling                             # vérifie, montre le plan, lance avec le moniteur
strata launch --status                          # ce qui tourne
strata launch --stop --preset inkling-0220      # l'arrêter
```

`make strata-inkling` passe par `09_outillage/scripts/servir_strata_inkling.sh`. Avant, la garde
refuse un Strata d'une autre version que 0.2.21, ou un préréglage de lancement qui diffère de
`strata_inkling_2_mini_sq20.json` sur ses choix (`09_outillage/scripts/verifier_strata.py
inkling-0220`), puis une carte qui n'a pas 23 000 Mio libres, moins de 16 000 Mio de mémoire vive
disponibles, ou un port 30003 déjà pris.

## Ce que les runs en gardent

- La fiche de chaque run note la machine (« Strata 0.2.21 (moteur inkling 0.1.67), DSpark Block-8,
  un créneau, contexte de 131 072 jetons ») et l'empreinte des consignes, qui compte la configuration
  de l'agent et `strata_inkling_2_mini_sq20.json`. Un préréglage nouveau change donc cette
  empreinte : ses runs ne s'assemblent pas avec les anciens.
- L'électricité relevée est celle de la carte seule.

## Limites

- Un run à la fois, et Strata seul. Le 2026-10-25, deux choses en parallèle ont manqué la mémoire et
  reçu des refus HTTP 503.
- Un seul créneau, donc un seul appel servi à la fois ; le banc n'envoie de toute façon qu'une
  requête à la fois.
- Le modèle est quantifié par Strata en SQ-20, pas servi dans sa précision d'origine : un écart avec
  une autre route peut venir de la quantification.
- La garde ne contrôle ni les fichiers du modèle ni le moteur au-delà de la version de
  l'application (0.2.21) : les tailles ci-dessus permettent de les revérifier. Une mise à jour du
  Control ou du moteur demande une fiche nouvelle, pas une retouche de celle-ci.
