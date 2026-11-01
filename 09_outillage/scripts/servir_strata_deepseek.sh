#!/usr/bin/env bash
# Sert DeepSeek V4.1 Flash 1017 (IST-DAS 2,25 bits) par Strata, en local, pour le candidat
# agent_seul_deepseek_flash_strata.
#
# Seul domicile de cette commande dans le dépôt (AGENTS.md, « Ajouter un modèle »). Sa fiche
# officielle : 02_ease/src/ease/moteurs/strata_deepseek41.md. Elle lance le préréglage « deepseek41 »
# de Strata, créé le 2026-10-30 par strata launch avec son réglage rapide. Les choix qui comptent
# pour la mesure sont redits ici, pour qu'un préréglage modifié ne change rien sans se voir :
# contexte de 131 072 jetons, images coupées, cet ordinateur seul, port 30002, clé d'API du
# préréglage (celle de STRATA_API_KEY dans le .env). La qualité pleine (six experts par mot) est le
# choix par défaut de Strata sur ce poste (plan du 2026-10-30) : le préréglage ne la fixe pas, et la
# redire ici le changerait. Strata sert DeepSeek une requête à la fois.
#
#   bash 09_outillage/scripts/servir_strata_deepseek.sh            # le plan de Strata, sans rien lancer
#   bash 09_outillage/scripts/servir_strata_deepseek.sh --lancer   # le lance, avec le moniteur au premier plan
#   strata launch --status                                         # ce qui tourne
#   strata launch --stop --preset deepseek41                       # l'arrêter
#
# Codes de refus : 2 programme introuvable, 4 carte déjà occupée, 5 port déjà pris, 6 Strata ou son
# préréglage différents de leur fiche, 7 mémoire vive insuffisante.
set -euo pipefail

STRATA="${POA_STRATA:-strata}"
PRESET=deepseek41
PORT=30002
MEMOIRE_LIBRE_MIN_MIO=23000  # relevé du 2026-10-30 : 23 576 Mio occupés sur la carte, modèle chargé
# Strata dimensionne lui-même la part des experts en mémoire vive et lit le reste sur le disque. Le
# 2026-10-30, lancé avec 52 501 Mio disponibles, il a dimensionné sa réserve à 38,4 Go (3 376 places)
# et y a lu d'emblée 30,9 Go d'experts (journal du moteur). Moins de mémoire ne
# change pas le modèle servi, seulement la vitesse, donc la marge sous les délais (3 600 s par appel,
# 7 200 s par exécution) ; la garde tient les runs dans les mêmes conditions.
VIVE_LIBRE_MIN_MIO=50000

CHOIX=(
  --preset "$PRESET"
  --context 131072
  --vision off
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

# Garde 1 : la carte doit être libre (Flash-Next ou Qwen 27B chargés ?).
LIBRE="$(nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits | head -1 | tr -d ' ')"
if [ "${LIBRE:-0}" -lt "$MEMOIRE_LIBRE_MIN_MIO" ]; then
  echo "REFUS : ${LIBRE:-?} Mio libres sur la carte, il en faut $MEMOIRE_LIBRE_MIN_MIO." >&2
  nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader | sed 's/^/    /' >&2
  exit 4
fi

# Garde 2 : la mémoire vive disponible.
VIVE="$(awk '/^MemAvailable:/ {print int($2 / 1024)}' /proc/meminfo)"
if [ "${VIVE:-0}" -lt "$VIVE_LIBRE_MIN_MIO" ]; then
  echo "REFUS : ${VIVE:-?} Mio de mémoire vive disponibles, il en faut $VIVE_LIBRE_MIN_MIO." >&2
  echo "  Ce qui en prend le plus :" >&2
  ps -eo rss=,comm= --sort=-rss | head -8 | awk '{printf "    %6d Mio  %s\n", $1 / 1024, $2}' >&2
  echo "  Ferme ce qui peut l'être (navigateur, conteneurs Dify et stack, OpenCode), puis relance." >&2
  exit 7
fi

# Garde 3 : un serveur déjà debout sur le port.
if command -v ss >/dev/null 2>&1 && ss -ltn "sport = :$PORT" 2>/dev/null | grep -q LISTEN; then
  echo "REFUS : quelque chose écoute déjà sur le port $PORT (strata launch --status)." >&2
  exit 5
fi

if systemctl is-active --quiet systemd-oomd 2>/dev/null; then
  echo "ATTENTION : systemd-oomd est actif ; il peut fermer ce terminal pendant le chargement ou les runs." >&2
  echo "  Pour les mesures : sudo systemctl stop systemd-oomd ; après : sudo systemctl start systemd-oomd" >&2
fi

echo "Strata va servir $PRESET sur http://127.0.0.1:$PORT/v1 ; arrêt : strata launch --stop --preset $PRESET"
exec "$STRATA" launch "${CHOIX[@]}"
