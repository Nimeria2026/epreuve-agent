# Fiche du moteur : llama.cpp, Qwen4-35B-A3B (UD-IQ4_XS)

Fiche officielle du serveur de modèle de `agent_seul_qwen4_35b_local`. Relevée le 2026-12-04, jour
de la sortie du modèle, sur le poste de mesure. Ce que `make qwen4` compare avant de lancer est à
côté : `llamacpp_qwen4_35b.json`.

## Le modèle

- Qwen4-35B-A3B (`Qwen/Qwen4-35B-A3B`), mélange d'experts : 35 milliards de paramètres dont 3
  activés, plus une table n-gramme de 20 milliards et une tête MTP, d'après la carte de l'éditeur.
- Quantification `UD-IQ4_XS` d'Unsloth : `unsloth/Qwen4-35B-A3B-GGUF`, révision
  `85a51187d937d87d799be9a10fa30732ee31432c`, dans `~/modeles/Qwen4-35B-A3B-GGUF`. Deux fichiers :
  les poids (20 516 282 464 octets) et la table n-gramme (11 520 258 240 octets). Empreintes
  SHA-256 vérifiées après la copie.
- La vision n'est pas servie (aucun fichier `mmproj`).

## L'environnement et la machine

- llama.cpp, commit `c3e91d61a262592ee475a3f8fd4c48253a0e4432` du 2026-12-04, compilé dans
  `~/llama.cpp-qwen4` avec CUDA 13.0 (`cmake -B build -DGGML_CUDA=ON -DCMAKE_BUILD_TYPE=Release`,
  cibles `llama-server` et `llama-cli`).
- AMD Ryzen 9 7950X3D, 61 Gio de mémoire vive, NVIDIA GeForce RTX 3090 de 24 576 Mio, pilote
  595.99.02, puissance limitée à 250 W.

## La commande

Écrite dans `09_outillage/scripts/servir_qwen4.sh`, et nulle part ailleurs. `make qwen4` la vérifie
puis la lance au premier plan ; Ctrl-C l'arrête. Elle refuse un llama.cpp ou un modèle différents de
la fiche (code 6), une carte qui n'a pas 23 400 Mio libres (code 4), un port 30110 pris (code 5).

## Les essais qui ont fixé les réglages

Serveur seul, température 0, sans tâche de la PME ; une répétition par réglage. Lecture d'un contexte
de 56 732 jetons ; écriture de deux réponses de 1 500 jetons au plus (un texte, un programme).
Brouillons : `99_local/brouillons/2026-12-04_qwen4_35b/` (`reglages.py`, `reglages.jsonl`).

| Contexte | Cache | Lots (-ub) | MTP | Lecture (jetons/s) | Texte | Code | Carte (Mio) |
|---|---|---|---|---|---|---|---|
| 102 400 | f16 | 512 | non | 3 267 | 119,2 | 119,1 | 22 211 |
| 102 400 | q8_0 | 512 | non | 3 196 | 118,2 | 118,2 | 21 265 |
| 102 400 | f16 | 1 024 | non | 3 695 | 119,0 | 118,6 | 22 485 |
| 102 400 | q8_0 | 512 | 3 | 2 913 | 128,2 | 138,5 | 22 437 |
| 102 400 | q8_0 | 512 | 1 | 2 913 | 145,2 | 154,9 | 22 456 |
| 102 400 | q8_0 | 512 | 2 | 2 906 | 142,5 | 164,4 | 22 458 |
| 131 072 | q8_0 | 1 024 | non | 3 663 | 117,8 | 117,7 | 22 107 |
| 196 608 | q8_0 | 512 | non | 3 155 | 117,4 | 116,5 | 22 955 |
| 131 072 | q8_0 | 1 024 | 1 | 3 332 | 145,1 | 154,8 | 23 676 |
| 131 072 | q8_0 | 1 024 | 2 | 3 330 | 141,1 | 164,2 | 23 678 |

Le MTP s'est ensuite comparé aux réglages d'échantillonnage du candidat (température 1,0, graine 7,
réponses de 4 000 jetons au plus), contexte de 131 072 jetons, cache q8_0, lots de 1 024, deux
passages par réglage (`reglages_t1.py`, `reglages_t1.jsonl`) :

| MTP | Lecture (jetons/s) | Texte | Code | Carte (Mio) |
|---|---|---|---|---|
| non | 3 631 puis 3 604 | 115,5 puis 115,3 | 115,5 puis 115,3 | 22 103 à 22 122 |
| 1 | 3 323 puis 3 309 | 140,0 puis 139,8 | 149,4 puis 149,0 | 23 708 à 23 709 |
| 2 | 3 312 puis 3 318 | 134,7 puis 134,7 | 152,5 puis 152,4 | 23 684 à 23 686 |

Retenu : 131 072 jetons, cache q8_0, lots de 1 024, MTP à 1 jeton, à égalité de vitesse avec 2
jetons pour moins de jetons proposés puis rejetés. La mémoire de la carte compte environ 370 à
440 Mio pris par le bureau. Dans les essais à température 0, l'information cachée dans le long
contexte a été retrouvée, un appel d'outil a été rendu, et un `reasoning_content` ajouté à
l'historique a été relu (400 jetons de plus). Contexte presque plein, au réglage retenu, par `make qwen4` (`contexte_plein.py`) : 127 589 et
127 624 jetons lus à 3 193 et 3 176 jetons/s, puis environ 3 450 écrits à 101 et 99 jetons/s jusqu'à
remplir le contexte, 23 712 Mio au plus. L'une des deux réponses a rendu l'information cachée ;
l'autre n'avait pas fini son raisonnement quand le contexte s'est rempli.

## Limites

- Ces essais ne mesurent que la vitesse et la mémoire : l'effet du cache en q8_0, de la
  quantification et de l'effort de raisonnement sur la réussite n'est pas mesuré.
- llama.cpp prend en charge le modèle depuis le jour de sa sortie ; un défaut de cette première
  prise en charge n'est pas exclu.
- Aucun préréglage exporté : les réglages sont dans la commande, le relevé n'est pas compté dans
  l'empreinte du candidat.
- L'électricité relevée est celle de la carte seule.
