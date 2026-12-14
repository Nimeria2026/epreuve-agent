#!/usr/bin/env bash
# Sert Qwen4-35B-A3B (UD-IQ4_XS) par Strata 0.2.27, en local, avec Loop, pour
# agent_seul_qwen4_35b_strata_0227_boucle.
#
# Seul domicile de cette commande dans le dépôt (AGENTS.md, « Ajouter un modèle »). La fiche
# officielle du préréglage qwen4-iq4xs-boucle : 02_ease/src/ease/moteurs/strata_qwen4_35b_0227_boucle.md.
# Les choix qui comptent pour la mesure sont redits ici, pour qu'un préréglage modifié ne change rien
# sans se voir : contexte de 131 072 jetons, images coupées, cache int8, sans MTP, Loop, une seule
# requête à la fois, réglage automatique coupé, cet ordinateur seul, port 30005, sans clé.
#
#   bash 09_outillage/scripts/servir_strata_qwen4_boucle.sh            # le plan de Strata, sans rien lancer
#   bash 09_outillage/scripts/servir_strata_qwen4_boucle.sh --lancer   # le lance, avec le moniteur au premier plan
#   strata launch --status                                      # ce qui tourne
#   strata launch --stop --preset qwen4-iq4xs-boucle                   # l'arrêter
#
# Codes de refus : 2 programme introuvable, 4 carte déjà occupée, 5 port déjà pris, 6 Strata ou son
# préréglage différents de leur fiche (ou fichier Loop absent ou autre), 7 mémoire vive insuffisante.
set -euo pipefail

STRATA="${POA_STRATA:-strata}"
PRESET=qwen4-iq4xs-boucle
PORT=30005
FICHIER_LOOP="$HOME/Modeles/strata/models/qwen4-ud-iq4_xs/Qwen4-35B-A3B-Loop.safetensors"
SHA_LOOP=072faae7c344eaa807fa19c0e6c2a1d87bec7503452f5403be75d05e2210b7f2
MEMOIRE_LIBRE_MIN_MIO=23000  # même plancher que les autres Strata : le modèle occupe la carte
# Strata met la table Engram (10,7 Gio) et un tampon des experts en mémoire vive quand il y en a
# assez ; en dessous, il changerait de façon de lire. Plancher prudent (fiche).
VIVE_LIBRE_MIN_MIO=40000

CHOIX=(
  --preset "$PRESET"
  --context 131072
  --vision off
  --kv int8
  --mtp off
  --loop on
  --parallel 1
  --tune skip
  --access local
  --port "$PORT"
  --no-api-key
)

command -v "$STRATA" >/dev/null 2>&1 || { echo "REFUS : programme introuvable : $STRATA (POA_STRATA)" >&2; exit 2; }
# Garde 0 : Strata et son préréglage tels que les dit la fiche (02_ease/src/ease/moteurs/).
python3 "$(dirname "$0")/verifier_strata.py" qwen4-boucle-0227 || exit 6
echo "$SHA_LOOP  $FICHIER_LOOP" | sha256sum --check --status 2>/dev/null \
  || { echo "REFUS : fichier Loop absent ou différent de sa fiche : $FICHIER_LOOP" >&2; exit 6; }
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
  echo "  Arrête-les toi-même avant de relancer (make qwen4 ou strata launch --status)." >&2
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
