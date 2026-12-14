# Fiche du moteur : Strata 0.2.29, Qwen4-35B-A3B (UD-IQ4_XS), projeteur DFlash2

Fiche officielle du serveur de modèle du candidat `agent_seul_qwen4_35b_strata_0229_dflash2`. Relevée
le 2026-12-08 sur le poste de mesure, par `strata --version`, le journal du moteur et des appels
directs. Le préréglage de lancement tel que Strata le garde est à côté :
`strata_qwen4_35b_0229_dflash2.json`. Ses runs ne s'assemblent ni avec ceux de
`agent_seul_qwen4_35b_strata_0229`, ni avec ceux des candidats d'avant : le projeteur change ce que le
modèle écrit (ci-dessous).

## Le modèle et le moteur

- Modèle, couche MTP, moteur et machine : ceux de la fiche `strata_qwen4_35b_0229.md`, à ceci près
  que la couche MTP n'est pas chargée : DFlash2 la remplace («  which is not loaded beside it  »), même
  si le préréglage garde `mtp: on`.
- Projeteur DFlash2 : `RadixArk/Qwen4-35B-A3B-Dflash2` (Apache-2.0), téléchargé par
  `strata drafting fetch --config …/strata-qwen4-35b-a3b-ud-iq4_xs.json` (0,79 Go), rangé compressé
  dans `~/Modeles/strata/dflash2/qwen4-35b-a3b-dflash2.q4_0-selq4.pack` (222 655 488 octets,
  empreinte sha256 `5998c272…`), avec son sélecteur de vocabulaire (`draft_vocab.bin`, 425 196 octets).
  Options du moteur : `--spec 6 --draft-conf 0.35 --draft-tap block-input --draft-fallback none`.
- La carte RTX 3090 (capacité de calcul 8.6) a droit à DFlash2 (RTX 20 et plus).

## Le préréglage `qwen4-iq4xs-0229-dflash2`

| Choix | Valeur |
|---|---|
| Contexte | 131 072 jetons |
| Images | coupées |
| Cache des clés et valeurs | int8 |
| Prédiction des jetons | DFlash2, 6 jetons par fenêtre, confiance 0,35 |
| Loop | coupé |
| Requêtes en parallèle | une seule |
| Réglage | aucun, `tune` à `skip` |
| Accès | cet ordinateur seul, port 30007, sans clé |
| Nom servi | `qwen4-35b-a3b-ud-iq4_xs` |

D'après le journal du moteur : le projeteur occupe 327 Mio de la carte (poids Q4_0) et sa tête de
projets 99,5 Mio (62 102 jetons), contre 928 Mio pour la couche MTP ; 2 345 Mio restent libres après
l'écriture du cache d'experts, autant que sous MTP, mais la consommation totale de la carte reste
environ 800 Mio plus basse (21 576 Mio au plus, contre 22 375).

## Les essais du 2026-12-08

Dans `99_local/brouillons/2026-12-08_qwen4_strata_0229/`. Aucune tâche de la PME. Mêmes requêtes que
la fiche 0229 (`comparer.py`, graines 31 à 33, médianes).

### MTP et DFlash2, le même jour

| Mesure | MTP (0229) | DFlash2 |
|---|---|---|
| Lecture d'environ 56 800 jetons | 12,4 s | 12,4 s |
| Lecture d'environ 127 600 jetons | 30,8 s | 30,8 s |
| Écriture d'un texte, jetons par seconde | 204 | 216 |
| Écriture de code, jetons par seconde | 222 | 259 |
| Écriture après 127 600 jetons lus, jetons par seconde | 243 | 338 |
| Énergie de la carte par jeton écrit, texte et code | 1,22 et 1,12 J | 1,15 et 0,96 J |
| Mémoire de la carte, au plus | 22 375 Mio | 21 576 Mio |
| Code secret retrouvé, 56 800 puis 127 600 jetons | 3 sur 3, 3 sur 3 | 3 sur 3, 3 sur 3 |
| Deux appels d'outils puis leur somme | 3 sur 3 | 3 sur 3 |

Rapportés à la fiche 0.2.27 : code 221 → 259 jetons par seconde, écriture après contexte plein
219 → 338, lecture 36,9 → 30,8 s. Le projeteur accepte environ 54 % de ses fenêtres sur l'écriture
d'un texte (2 020 sur 3 764).

### Ce que DFlash2 change dans les sorties (`identite.py`)

Cinq requêtes à température 0, plafond de 1 500 jetons :

- sous MTP, deux exécutions complètes rendent le même texte au jeton près, raisonnement compris
  (5 réponses sur 5) ;
- sous DFlash2, les cinq réponses diffèrent de celles de MTP, raisonnements compris, pour des
  tailles qui s'écartent (854 contre 920, 2 220 contre 2 485, 251 contre 849 caractères).

DFlash2 n'est donc pas le même modèle servi plus vite : sa prédiction acceptée à 0,35 de confiance
n'est pas une vérification exacte des logits, et ce que le modèle écrit change. Un run de qualité
(le banc) reste seul juge du prix de cette vitesse.

## Lancer, vérifier, arrêter

```
make strata-qwen4-0229-dflash2                            # vérifie, montre le plan, lance avec le moniteur
strata launch --status                                   # ce qui tourne
strata launch --stop --preset qwen4-iq4xs-0229-dflash2   # l'arrêter
```

La garde (`09_outillage/scripts/verifier_strata.py qwen4-dflash2-0229`) refuse un Strata d'une autre
version que 0.2.29, un préréglage dont les choix diffèrent de la copie du dépôt, un moteur Qwen4
autre que 0.1.77, ou un pack DFlash2 absent ou modifié ; le script refuse une carte sans 23 000 Mio
libres, moins de 40 000 Mio de mémoire vive disponibles ou un port 30007 pris.

## Limites

- Un run à la fois sur la carte.
- La garde contrôle le pack DFlash2 par sa taille et son empreinte, pas les fichiers du modèle ni
  ceux de la couche MTP.
- Le texte libre peut ralentir sous DFlash2 face à MTP sur d'autres cartes (l'annonce de Strata) ;
  ici il accélère aussi, mais de peu.
- Les mesures de ce jour n'ont fait lire ni écrire de tâche de la PME : rien ne dit encore ce que
  la divergence des sorties coûte en réussite. C'est la question du banc, pas des essais.
