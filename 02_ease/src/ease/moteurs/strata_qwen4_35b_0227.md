# Fiche du moteur : Strata 0.2.27, Qwen4-35B-A3B (UD-IQ4_XS)

Fiche officielle du serveur de modèle du candidat `agent_seul_qwen4_35b_strata_0227`. Relevée le
2026-12-05 sur le poste de mesure, par `strata --version`, `strata components engines`, le journal du
moteur et des appels directs. Le préréglage de lancement tel que Strata le garde est à côté, sans sa
clé (il n'en a pas) : `strata_qwen4_35b_0227.json`. Ses runs ne s'assemblent pas avec ceux de
`agent_seul_qwen4_35b_local`, sous llama.cpp.

## Le modèle et le moteur

- Modèle : les deux fichiers `UD-IQ4_XS` d'Unsloth de la fiche `llamacpp_qwen4_35b.md`
  (20 516 282 464 et 11 520 258 240 octets). Leurs empreintes sha256, calculées le 2026-12-05,
  sont celles du catalogue de Strata (`strata_control/qwen4_family.py`, Control 0.1.74.4) :
  `513d029c…120c` et `419b9385…b4b4`.
- Dossier `~/Modeles/strata/models/qwen4-ud-iq4_xs/` : des liens physiques vers les deux fichiers, le
  second sous le nom `Qwen4-35B-A3B-UD-Q4_K_XL-00002-of-00002.gguf`, plus ce que Strata en a préparé
  (vue du tronc, profil des experts, couche MTP) ; paquet dans
  `~/Modeles/strata/packs/qwen4-35b-a3b-ud-iq4_xs/`.
- Strata 0.2.27, Control 0.1.74.4 ; moteur Qwen4 0.1.74 (`shape:q4_lite`, CUDA 13.0). Prise en charge
  de Qwen4 ajoutée par la 0.2.26 : https://github.com/Niko1221/Strata/releases/tag/v0.2.26, et
  https://github.com/Niko1221/Strata/releases/tag/v0.2.27, lues le 2026-12-05.
- Machine : AMD Ryzen 9 7950X3D, 61 Gio de mémoire vive, NVIDIA GeForce RTX 3090 (24 Gio), pilote
  595.99.02, noyau 7.0.0-34, Ubuntu 24.04.

## Le préréglage `qwen4-iq4xs`

| Choix | Valeur |
|---|---|
| Contexte | 131 072 jetons |
| Images | coupées |
| Cache des clés et valeurs | int8 |
| Prédiction des jetons | MTP, `--spec 3 --spec-min-p 0.5` (le défaut de Strata) |
| Loop | coupé |
| Requêtes en parallèle | une seule |
| Réglage | aucun, `tune` à `skip` |
| Accès | cet ordinateur seul, port 30004, sans clé |
| Nom servi | `qwen4-35b-a3b-ud-iq4_xs` |

D'après le journal du moteur au premier lancement : les 10 240 experts sont sur la carte (16,25 Gio),
2 337 Mio y restent libres ; la table Engram (10,7 Gio) est mise en mémoire vive, choix que Strata
fait selon la mémoire disponible (`--ple-io ram`) ; 32 768 des 131 072 cellules du cache par couche
sont sur la carte, le reste en mémoire vive.

## Les essais du 2026-12-05

Dans `99_local/brouillons/2026-12-05_qwen4_strata/`. Aucune tâche de la PME.

### Strata et llama.cpp

Mêmes poids, mêmes requêtes (`comparer.py`), trois séries par moteur, médianes. llama.cpp avec la
commande de sa fiche (cache q8_0, MTP à 1 jeton).

| Mesure | llama.cpp | Strata |
|---|---|---|
| Lecture d'environ 56 800 jetons | 16,8 s | 15,1 s |
| Lecture d'environ 127 600 jetons | 39,8 s | 36,9 s |
| Écriture d'un texte, jetons par seconde | 140 | 199 |
| Écriture de code, jetons par seconde | 146 | 221 |
| Écriture après 127 600 jetons lus, jetons par seconde | 101 | 219 |
| Énergie de la carte par jeton écrit, texte et code | 1,68 et 1,62 J | 1,25 et 1,12 J |
| Mémoire de la carte, au plus | 23 628 Mio | 21 904 Mio |
| Mémoire vive disponible après la série | 45 à 49 Gio | 29 à 30 Gio |
| Code secret retrouvé, 56 800 puis 127 600 jetons | 3 sur 3, 2 sur 3 | 3 sur 3, 2 sur 3 |
| Deux appels d'outils puis leur somme | 3 sur 3 | 3 sur 3 |

### Effort, répétitions, raisonnement (`sondes.py`)

- À température 0, une requête sans effort et une à `high` rendent le même texte ; `low`, `xhigh` et
  `off` en rendent d'autres.
- À température 1.0 sans graine, 5 appels d'une même question donnent 5 textes ; à graine égale, 1 ;
  avec les graines 1 à 5, 5.
- Un `reasoning_content` renvoyé avec le tour de l'assistant entre dans le prompt (400 jetons pour 400
  mots ajoutés, comme sous llama.cpp).

## Lancer, vérifier, arrêter

```
make strata-qwen4                            # vérifie, montre le plan, lance avec le moniteur
strata launch --status                       # ce qui tourne
strata launch --stop --preset qwen4-iq4xs    # l'arrêter
```

La garde (`09_outillage/scripts/verifier_strata.py qwen4-0227`) refuse un Strata d'une autre version
que 0.2.27, un préréglage de lancement dont les choix diffèrent de la copie du dépôt, ou un moteur
Qwen4 autre que 0.1.74 ; le script refuse une carte sans 23 000 Mio libres, moins de 40 000 Mio de
mémoire vive disponibles ou un port 30004 pris.

## Limites

- Un run à la fois sur la carte.
- La garde ne contrôle pas les fichiers du modèle.
- Le seuil de mémoire vive est prudent : Strata choisit selon la mémoire disponible où lire la table
  Engram, et le point de bascule n'a pas été cherché.
- Les deux moteurs diffèrent par le cache (int8, q8_0), la prédiction des jetons (3 et 1) et la place
  de la table Engram : un écart de réussite entre leurs runs ne se rattache pas à un seul de ces choix.
- L'électricité relevée est celle de la carte seule ; Strata prend plus de mémoire vive, qui n'y est
  pas.
