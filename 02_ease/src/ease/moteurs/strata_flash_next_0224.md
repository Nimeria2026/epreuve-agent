# Fiche du moteur : Strata 0.2.24, Qwen3.8-Flash-Next (IQ3_S)

Fiche officielle du serveur de modèle du candidat `agent_seul_qwen_flash_next_strata_0224`. Relevée le
2026-12-03 sur le poste de mesure, par `strata --version`, `strata components engines`, le journal du
moteur et des appels directs. Le préréglage de lancement est à côté, sans sa clé :
`strata_flash_next_0224.json`. Ses runs ne s'assemblent pas avec ceux de la fiche
`strata_flash_next.md` (Strata 0.2.4.2).

## Le modèle et le moteur

- Modèle : Qwen3.8-Flash-Next en IQ3_S (GSQ-RCO), les fichiers de la fiche `strata_flash_next.md`.
- Strata 0.2.24, Control 0.1.72 ; moteur 0.1.72 (CUDA 13.0).
- Machine : AMD Ryzen 9 7950X3D, 62 Gio de mémoire vive, NVIDIA GeForce RTX 3090 (24 Gio), pilote
  595.99.02, noyau 7.0.0-34, Ubuntu 24.04.

## Le préréglage `flash-next-0224`

| Choix | Valeur |
|---|---|
| Contexte | 131 072 jetons |
| Images | coupées |
| Cache de la conversation | int8 |
| Prédiction des jetons | MTP |
| Requêtes en parallèle | trois |
| Réglage | aucun, `tune` à `skip` |
| Accès | cet ordinateur seul, port 30001, clé d'API (celle de STRATA_API_KEY dans le .env) |

Ce que le moteur exécute, d'après son journal :

```
strata --serve --pack ~/Modeles/strata/packs/iq3_s \
  --native ~/Modeles/strata/models/IQ3_S/Qwen3.8-Flash-Next-GSQ-RCO-IQ3_S-00001-of-00002.gguf \
  --ple-gguf ~/Modeles/strata/models/IQ3_S/Qwen3.8-Flash-Next-GSQ-RCO-IQ3_S-00002-of-00002.gguf \
  --expert-profile ~/.local/share/strata/components/control/0.1.72/data/expert-profile.bin \
  --expert-cache auto --prefill auto --spec 4 --spec-min-p 0.5 --mtp ~/Modeles/strata/mtp/rt \
  --max-context 131072 --kv int8 --prompt-cache-spread --batch 3
```

- Par rapport à la commande relevée en 0.2.4.2 : `--prompt-cache-spread` s'ajoute, et le profil des
  experts se lit dans Control 0.1.72 (même empreinte MD5 que celui du Terminal 0.1.49.2).
- Cache des experts sur la carte : 4 636 places sur 24 576, 8,84 Gio ; 835 Mio libres après le
  chargement ; 46,84 Gio d'experts chargés en mémoire vive.
- La configuration installée de Strata (`~/.local/share/strata/install/strata-iq3_s.json`) a été
  repointée à la main vers Control 0.1.72 le 2026-12-03 (JOURNAL, entrée 424).

## Les appels du 2026-12-03

19 appels directs, par `appels.py` de `99_local/brouillons/2026-12-03_flash_next_0224/`, réponses dans
`appels.jsonl`.

| Réglages | Appels | Textes distincts |
|---|---|---|
| aucun | 3 | 3 |
| température 0 | 3 | 3 |
| novembre (température 1.0, top_p 0.95, top_k 20) | 3 | 3 |
| novembre, graine 1 | 3 | 3 |
| novembre, graine 2 | 3 | 3 |

- Deux appels identiques ne rendent pas le même texte, même à température 0 ou à graine égale. Les
  runs ne sont pas reproductibles à l'identique. Le moteur dit que la carte, qui calcule les experts
  en cache, arrondit autrement que le processeur ; que ce soit la seule cause n'est pas vérifié.
- Le raisonnement revient dans `reasoning_content`. Renvoyé avec le tour de l'assistant, il entre dans
  le prompt : 375 jetons sans lui, 408 avec, 629 avec un raisonnement allongé à la main. La
  configuration ne le renvoie pas, comme en novembre.
- L'appel d'outil revient en `tool_calls` bien formé.

## Lancer, vérifier, arrêter

```
make strata-0224                                  # vérifie, montre le plan, lance avec le moniteur
strata launch --status                            # ce qui tourne
strata launch --stop --preset flash-next-0224     # l'arrêter
```

La garde (`09_outillage/scripts/verifier_strata.py flash-next-0224`) refuse un Strata d'une autre
version que 0.2.24 ou un préréglage de lancement dont les choix diffèrent de la copie du dépôt ; le
script refuse une carte sans 23 000 Mio libres, moins de 51 200 Mio de mémoire vive disponibles ou un
port 30001 pris. Le préréglage a été écrit au premier lancement du 2026-12-03, par
`strata launch --save-preset flash-next-0224`, avec `--api-key-env STRATA_API_KEY` ; le moteur a été
prêt en 1 008 s.

## Limites

- Un run à la fois sur la carte.
- Le moteur occupe près de 50 Gio de mémoire vive ; pendant les mesures, `systemd-oomd` arrêté.
- La garde refuse un moteur d'une autre version que 0.1.72 (depuis le 2026-12-04) ; elle ne contrôle
  pas les fichiers du modèle. Une mise à jour de Strata ou de son moteur demande une fiche nouvelle.
- L'électricité relevée est celle de la carte seule.
