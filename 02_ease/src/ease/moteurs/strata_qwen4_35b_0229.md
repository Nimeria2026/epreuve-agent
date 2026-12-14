# Fiche du moteur : Strata 0.2.29, Qwen4-35B-A3B (UD-IQ4_XS)

Fiche officielle du serveur de modèle du candidat `agent_seul_qwen4_35b_strata_0229`. Relevée le
2026-12-08 sur le poste de mesure, par `strata --version`, `strata components engines`, le journal du
moteur et des appels directs. Le préréglage de lancement tel que Strata le garde est à côté, sans sa
clé (il n'en a pas) : `strata_qwen4_35b_0229.json`. Ses runs ne s'assemblent ni avec ceux de
`agent_seul_qwen4_35b_strata_0227`, ni avec ceux de `agent_seul_qwen4_35b_local`.

## Le modèle et le moteur

- Modèle : les deux fichiers `UD-IQ4_XS` d'Unsloth de la fiche `llamacpp_qwen4_35b.md`
  (20 516 282 464 et 11 520 258 240 octets, empreintes inchangées depuis le 2026-12-04). Dossier
  `~/Modeles/strata/models/qwen4-ud-iq4_xs/` : liens physiques vers ces fichiers, la vue du tronc et
  le profil des experts préparés par Strata ; paquet dans
  `~/Modeles/strata/packs/qwen4-35b-a3b-ud-iq4_xs/`.
- Couche MTP : les fichiers de `~/Modeles/strata/models/qwen4-ud-iq4_xs/mtp-rt/` (923 Mio) ont été
  refaits le 2026-12-08 à partir de la révision `e45bb952` de Qwen (fichier MTP mis à jour le
  2026-12-07, «  Update MTP weights (1207)  »). Strata ne refait pas cette couche de lui-même quand
  les fichiers du modèle viennent de la personne (`own_gguf_dir`) : la marque
  `mtp-rt/.strata-prepared.json` du dossier d'alors (fabriqué par le setup 0.1.74, avant les marques)
  a été écrite à la main, puis `strata drafting refresh --config …/strata-qwen4-35b-a3b-ud-iq4_xs.json`
  a fait la reconstruction. Le journal du moteur dit «  the draft layer is now Qwen's new version  ».
- Strata 0.2.29, Control 0.1.77 ; moteur Qwen4 0.1.77 (`shape:q4_lite`, CUDA 13.0) :
  https://github.com/Niko1221/Strata/releases/tag/v0.2.29, lue le 2026-12-08. La mise à jour s'est
  faite par `strata update` ; le lien `~/.local/bin/strata` pointait vers un Control disparu et a été
  refait vers 0.1.77.
- Machine : AMD Ryzen 9 7950X3D, 61 Gio de mémoire vive, NVIDIA GeForce RTX 3090 (24 Gio), pilote
  595.99.02, noyau 7.0.0-34-generic, Ubuntu 24.04.

## Le préréglage `qwen4-iq4xs-0229`

| Choix | Valeur |
|---|---|
| Contexte | 131 072 jetons |
| Images | coupées |
| Cache des clés et valeurs | int8 |
| Prédiction des jetons | MTP, `--spec 3 --spec-min-p 0.5` (le défaut de Strata), couche du 2026-12-07 |
| Loop | coupé |
| Requêtes en parallèle | une seule |
| Réglage | aucun, `tune` à `skip` |
| Accès | cet ordinateur seul, port 30006, sans clé |
| Nom servi | `qwen4-35b-a3b-ud-iq4_xs` |

D'après le journal du moteur : la couche MTP occupe 928 Mio de la carte (experts 816, dense 66) ;
les 10 240 experts y sont, 2 345 Mio y restent libres après l'écriture du cache ; la table Engram
(10,7 Gio) va en mémoire vive ; 32 768 des 131 072 cellules du cache par couche sont sur la carte,
le reste en mémoire vive épinglée.

## Les essais du 2026-12-08

Dans `99_local/brouillons/2026-12-08_qwen4_strata_0229/`. Aucune tâche de la PME. Mêmes requêtes que
la fiche 0227 (`comparer.py`, graines 31 à 33, médianes), après reconstruction de la couche MTP.

### Strata 0.2.27 et Strata 0.2.29

| Mesure | Strata 0.2.27 (sa fiche) | Strata 0.2.29 |
|---|---|---|
| Lecture d'environ 56 800 jetons | 15,1 s | 12,4 s |
| Lecture d'environ 127 600 jetons | 36,9 s | 30,8 s |
| Écriture d'un texte, jetons par seconde | 199 | 204 |
| Écriture de code, jetons par seconde | 221 | 222 |
| Écriture après 127 600 jetons lus, jetons par seconde | 219 | 243 |
| Énergie de la carte par jeton écrit, texte et code | 1,25 et 1,12 J | 1,22 et 1,12 J |
| Mémoire de la carte, au plus | 21 904 Mio | 22 375 Mio |
| Mémoire vive disponible après la série | 29 à 30 Gio | 28,5 à 30,1 Gio |
| Code secret retrouvé, 56 800 puis 127 600 jetons | 3 sur 3, 2 sur 3 | 3 sur 3, 3 sur 3 |
| Deux appels d'outils puis leur somme | 3 sur 3 | 3 sur 3 |

Le gain de lecture (+20 %) vient des noyaux du moteur 0.1.77, pas de la couche MTP : le même jour,
l'ancienne couche sur le même moteur lisait déjà à 4 100-4 600 jetons par seconde. La nouvelle couche
MTP seule, moteur 0.1.77 des deux côtés : texte 193,1 → 203,8, code 216,4 → 221,6, écriture après
contexte plein 219,8 → 243,3 jetons par seconde, énergie par jeton 1,29 → 1,22 et 1,15 → 1,12 J.
Strata annonce des sorties identiques octet par octet entre les deux couches ; non revérifié ici,
la couche ancienne n'existe plus.

### Effort, répétitions, raisonnement (`sondes_0229.py`)

- À température 0, une requête sans effort rend le même texte qu'à `high` et qu'à `medium` ;
  `low`, `xhigh` et `off` en rendent d'autres. Sur cette même question, une série a vu l'appel sans
  effort différer de l'appel à `high` : à température 0, deux appels identiques peuvent différer
  quand deux jetons sont proches.
- À température 1.0 sans graine, 5 appels d'une même question donnent 5 textes ; à graine égale, 1 ;
  avec les graines 1 à 5, 5.
- Un `reasoning_content` renvoyé avec le tour de l'assistant entre dans le prompt (400 jetons pour
  400 mots ajoutés, comme sous 0.2.27 et llama.cpp).

## Lancer, vérifier, arrêter

```
make strata-qwen4-0229                            # vérifie, montre le plan, lance avec le moniteur
strata launch --status                            # ce qui tourne
strata launch --stop --preset qwen4-iq4xs-0229    # l'arrêter
```

La garde (`09_outillage/scripts/verifier_strata.py qwen4-0229`) refuse un Strata d'une autre version
que 0.2.29, un préréglage de lancement dont les choix diffèrent de la copie du dépôt, ou un moteur
Qwen4 autre que 0.1.77 ; le script refuse une carte sans 23 000 Mio libres, moins de 40 000 Mio de
mémoire vive disponibles ou un port 30006 pris.

## Limites

- Un run à la fois sur la carte.
- La garde ne contrôle ni les fichiers du modèle ni ceux de la couche MTP : une couche MTP modifiée
  changerait les vitesses sans se voir.
- Le seuil de mémoire vive est prudent : Strata choisit selon la mémoire disponible où lire la table
  Engram, et le point de bascule n'a pas été cherché.
- L'électricité relevée est celle de la carte seule ; Strata prend plus de mémoire vive, qui n'y est
  pas.
- Ce moteur et celui de la fiche 0227 diffèrent par la version (0.1.74, 0.1.77), la couche MTP
  (ancienne, nouvelle) et le port : un écart de réussite entre leurs runs ne se rattache pas à un
  seul de ces choix.
