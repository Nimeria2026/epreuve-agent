#!/usr/bin/env bash
# Sert Qwen4-35B-A3B (UD-IQ4_XS) par llama.cpp, en local, sur le port 30110.
#
# Seul domicile de cette commande dans le dépôt (AGENTS.md, « Ajouter un modèle »). Fiche officielle
# du moteur, avec les essais qui ont fixé ces réglages : 02_ease/src/ease/moteurs/llamacpp_qwen4_35b.md.
# Les poids tiennent sur la carte ; la table n-gramme se lit à la demande sur le disque
# (--lazy-mode on). Écoute sur 127.0.0.1 seulement.
#
#   bash 09_outillage/scripts/servir_qwen4.sh            # affiche la commande, ne lance rien
#   bash 09_outillage/scripts/servir_qwen4.sh --lancer   # la lance, au premier plan (Ctrl-C pour arrêter)
#
# Chemins réglables pour une autre machine : POA_QWEN4_MODELE (le dossier), POA_LLAMACPP (le dépôt
# compilé). Codes de refus : 2 modèle ou llama-server introuvable, 4 carte déjà occupée, 5 port déjà
# pris, 6 llama.cpp ou modèle différents de la fiche (verifier_qwen4.py).
set -euo pipefail

MODELE="${POA_QWEN4_MODELE:-$HOME/modeles/Qwen4-35B-A3B-GGUF}"
SERVEUR="${POA_LLAMACPP:-$HOME/llama.cpp-qwen4}/build/bin/llama-server"
POIDS="$MODELE/UD-IQ4_XS/Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf"
PORT=30110
MEMOIRE_LIBRE_MIN_MIO=23400  # le serveur en a pris environ 23 350 aux essais

COMMANDE=(
  "$SERVEUR" -m "$POIDS"
  --alias qwen4-35b-a3b-iq4xs
  -c 131072 -np 1
  -ngl 99 -fit off --lazy-mode on
  -ctk q8_0 -ctv q8_0
  -b 2048 -ub 1024
  --spec-type draft-mtp --spec-draft-n-max 1
  --jinja --min-p 0
  --host 127.0.0.1 --port "$PORT"
)

echo "COMMANDE (port $PORT) :"
printf '  %s\n' "${COMMANDE[*]}"

if [ "${1:-}" != "--lancer" ]; then
  echo
  echo "(rien lancé : ajouter --lancer pour exécuter)"
  exit 0
fi

[ -f "$POIDS" ] || { echo "REFUS : modèle introuvable : $POIDS (POA_QWEN4_MODELE)" >&2; exit 2; }
[ -x "$SERVEUR" ] || { echo "REFUS : llama-server introuvable : $SERVEUR (POA_LLAMACPP)" >&2; exit 2; }

# Garde 0 : llama.cpp et le modèle doivent être ceux de la fiche.
python3 "$(dirname "$0")/verifier_qwen4.py" --modele "$MODELE" --serveur "$SERVEUR" || exit 6

# Garde 1 : la carte doit être libre.
LIBRE="$(nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits | head -1 | tr -d ' ')"
if [ "${LIBRE:-0}" -lt "$MEMOIRE_LIBRE_MIN_MIO" ]; then
  echo "REFUS : ${LIBRE:-?} Mio libres sur la carte, il en faut $MEMOIRE_LIBRE_MIN_MIO." >&2
  nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader | sed 's/^/    /' >&2
  exit 4
fi

# Garde 2 : un serveur déjà debout sur le port ferait mesurer une autre configuration.
if command -v ss >/dev/null 2>&1 && ss -ltn "sport = :$PORT" 2>/dev/null | grep -q LISTEN; then
  echo "REFUS : quelque chose écoute déjà sur le port $PORT." >&2
  exit 5
fi

exec "${COMMANDE[@]}"
