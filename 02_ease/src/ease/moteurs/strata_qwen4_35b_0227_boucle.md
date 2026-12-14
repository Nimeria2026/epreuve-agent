# Fiche du moteur : Strata 0.2.27, Qwen4-35B-A3B (UD-IQ4_XS) avec Loop

Fiche officielle du serveur de modèle du candidat `agent_seul_qwen4_35b_strata_0227_boucle`. Relevée
le 2026-12-05 sur le poste de mesure, par le journal du moteur, les sources de Control 0.1.74.4 et des
appels directs. Le modèle, ses fichiers, la machine et la version de Strata sont ceux de la fiche
`strata_qwen4_35b_0227.md` ; le préréglage de lancement est à côté : `strata_qwen4_35b_0227_boucle.json`.

## La boucle

- Fichier `Qwen4-35B-A3B-Loop.safetensors`, 147 355 424 octets, téléchargé le 2026-12-05 de
  https://huggingface.co/strata-engine/Qwen4-35B-A3B-Strata dans le dossier du modèle ; sha256
  `072faae7c344eaa807fa19c0e6c2a1d87bec7503452f5403be75d05e2210b7f2`, celui du catalogue de Strata
  (`strata_control/qwen4_fit.py`).
- D'après le journal du moteur : deux passes, couches `[12,28)`, mode `dual_coda`, `cd_omega=1.000`,
  décodage contrastif pendant le raisonnement (`cd_thinking=1`).
- Une requête sans raisonnement passe sans la boucle (`bypass_effort_off`, sources de Strata, non
  essayé). Le candidat raisonne à l'effort par défaut.
- Strata coupe la couche MTP avec la boucle sur ce moteur ; les brouillons tirés du texte déjà lu
  (`--spec 2`) restent.
- Ce n'est pas l'adaptateur `sliderforthewin/Looped-Qwen4-35B-A3B` annoncé le même jour, dont la
  fiche donne d'autres tailles de fichiers et un résultat principal à trois passes. L'origine de
  l'entraînement du fichier de Strata est `?`.

## Le préréglage `qwen4-iq4xs-boucle`

Comme `qwen4-iq4xs`, sauf : Loop en marche, MTP coupé, port 30005.

## Les essais du 2026-12-05

Les mêmes requêtes que sans la boucle (`comparer.py`, graines 31 à 33, médianes), dans
`99_local/brouillons/2026-12-05_qwen4_boucle/`. Aucune tâche de la PME.

| Mesure | Sans Loop (MTP à 3 jetons) | Avec Loop |
|---|---|---|
| Lecture d'environ 56 800 jetons | 15,1 s | 24,1 s |
| Lecture d'environ 127 600 jetons | 36,9 s | 57,4 s |
| Écriture d'un texte, jetons par seconde | 199 | 91 |
| Écriture de code, jetons par seconde | 221 | 98 |
| Écriture après 127 600 jetons lus, jetons par seconde | 219 | 95 |
| Énergie de la carte par jeton écrit, texte et code | 1,24 et 1,12 J | 2,70 et 2,55 J |
| Mémoire de la carte, au plus | 21 904 Mio | 21 833 Mio |
| Mémoire vive disponible après la série | 29 à 30 Gio | 23 à 25 Gio |
| Code secret retrouvé, 56 800 puis 127 600 jetons | 3 sur 3, 2 sur 3 | 3 sur 3, 3 sur 3 |
| Deux appels d'outils puis leur somme | 3 sur 3 | 3 sur 3 |

Trois séries ne disent rien de la qualité.

## Lancer, vérifier, arrêter

```
make strata-qwen4-boucle                            # vérifie, montre le plan, lance avec le moniteur
strata launch --status                              # ce qui tourne
strata launch --stop --preset qwen4-iq4xs-boucle    # l'arrêter
```

La garde (`verifier_strata.py qwen4-boucle-0227`) compare la version de Strata, le préréglage et le
moteur ; le script contrôle en plus l'empreinte du fichier Loop, et refuse comme celui de `qwen4-iq4xs`
une carte, une mémoire vive ou un port (30005) qui manquent.

## Limites

- Celles de `strata_qwen4_35b_0227.md`.
- Contre le run sans la boucle, deux choses changent à la fois : la boucle et la couche MTP coupée.
  La couche MTP ne change pas les réponses d'après Strata (non vérifié ici).
