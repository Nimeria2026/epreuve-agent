#!/usr/bin/env bash
# Sert Inkling-2-Mini (SQ-20 v2) par Strata 0.2.24, en local, pour les candidats *_strata_0224*.
#
# Seul domicile de cette commande dans le dépôt (AGENTS.md, « Ajouter un modèle »). La fiche
# officielle du préréglage inkling-0224 : 02_ease/src/ease/moteurs/strata_inkling_2_mini_sq20_0224.md.
# Les choix qui comptent pour la mesure sont redits ici, pour qu'un préréglage modifié ne change rien
# sans se voir : contexte de 131 072 jetons, images coupées, cache des clés et valeurs en FP8 (le
# défaut de la 0.2.24 sur NVIDIA, écrit pour qu'un changement de défaut ne passe pas inaperçu), une
# seule requête à la fois, réglage automatique coupé, cet ordinateur seul, port 30003, clé d'API du
# préréglage (celle de STRATA_API_KEY dans le .env). Le drafter est le fichier posé à côté du modèle
# (DFlash 2) ; il ne se règle pas ici.
#
#   bash 09_outillage/scripts/servir_strata_inkling.sh            # le plan de Strata, sans rien lancer
#   bash 09_outillage/scripts/servir_strata_inkling.sh --lancer   # le lance, avec le moniteur au premier plan
#   strata launch --status                                        # ce qui tourne
#   strata launch --stop --preset inkling-0224                    # l'arrêter
#
# Codes de refus : 2 programme introuvable, 4 carte déjà occupée, 5 port déjà pris, 6 Strata ou son
# préréglage différents de leur fiche, 7 mémoire vive insuffisante.
set -euo pipefail

STRATA="${POA_STRATA:-strata}"
PRESET=inkling-0224
PORT=30003
PRESET_FICHIER="$HOME/.config/strata/launch-presets/$PRESET.json"
MEMOIRE_LIBRE_MIN_MIO=23000  # même plancher que les autres Strata : le modèle occupe la carte
# Le modèle tient sur la carte (experts : 0 en mémoire vive) ; la mémoire vive ne porte que le chargeur et les jetons déjà lus. Plancher prudent,
# relevé au journal du premier lancement (fiche).
VIVE_LIBRE_MIN_MIO=16000

CHOIX=(
  --preset "$PRESET"
  --context 131072
  --vision off
  --kv fp8
  --parallel 1
  --tune skip
  --access local
  --port "$PORT"
)

command -v "$STRATA" >/dev/null 2>&1 || { echo "REFUS : programme introuvable : $STRATA (POA_STRATA)" >&2; exit 2; }
# Garde 0 : Strata et son préréglage tels que les dit la fiche (02_ease/src/ease/moteurs/).
python3 "$(dirname "$0")/verifier_strata.py" "$PRESET" || exit 6
"$STRATA" launch "${CHOIX[@]}" --plan

if [ "${1:-}" != "--lancer" ]; then
  echo
  echo "(rien lancé : ajouter --lancer pour exécuter)"
  exit 0
fi

# Garde 1 : la carte doit être libre ; un autre modèle chargé ferait échouer le démarrage, ou
# mesurer sous une mémoire amputée.
LIBRE="$(nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits | head -1 | tr -d ' ')"
if [ "${LIBRE:-0}" -lt "$MEMOIRE_LIBRE_MIN_MIO" ]; then
  echo "REFUS : ${LIBRE:-?} Mio libres sur la carte, il en faut $MEMOIRE_LIBRE_MIN_MIO." >&2
  nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader | sed 's/^/    /' >&2
  echo "  Arrête-les toi-même avant de relancer (make qwen ou strata launch --status)." >&2
  exit 4
fi

# Garde 2 : la mémoire vive disponible.
VIVE="$(awk '/^MemAvailable:/ {print int($2 / 1024)}' /proc/meminfo)"
if [ "${VIVE:-0}" -lt "$VIVE_LIBRE_MIN_MIO" ]; then
  echo "REFUS : ${VIVE:-?} Mio de mémoire vive disponibles, il en faut $VIVE_LIBRE_MIN_MIO." >&2
  echo "  Ce qui en prend le plus :" >&2
  ps -eo rss=,comm= --sort=-rss | head -8 | awk '{printf "    %6d Mio  %s\n", $1 / 1024, $2}' >&2
  echo "  Ferme ce qui peut l'être (navigateur, autres modèles, conteneurs), puis relance." >&2
  exit 7
fi

# Garde 3 : un serveur déjà debout sur le port ferait mesurer une autre configuration.
if command -v ss >/dev/null 2>&1 && ss -ltn "sport = :$PORT" 2>/dev/null | grep -q LISTEN; then
  echo "REFUS : quelque chose écoute déjà sur le port $PORT (strata launch --status)." >&2
  exit 5
fi

# Avertissement : systemd-oomd ferme tout le terminal quand la pression sur la mémoire de la session
# dépasse 50 % pendant 20 s ; le chargement du moteur l'a déclenché le 2026-10-26 (JOURNAL, entrée
# 298). Ce n'est pas un refus.
if systemctl is-active --quiet systemd-oomd 2>/dev/null; then
  echo "ATTENTION : systemd-oomd est actif ; il peut fermer ce terminal pendant le chargement ou les runs." >&2
  echo "  Pour les mesures : sudo systemctl stop systemd-oomd ; après : sudo systemctl start systemd-oomd" >&2
fi

echo "Strata va servir $PRESET sur http://127.0.0.1:$PORT/v1 ; arrêt : strata launch --stop --preset $PRESET"
exec "$STRATA" launch "${CHOIX[@]}"
