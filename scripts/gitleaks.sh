#!/usr/bin/env bash
# Cherche des secrets dans tout l'historique Git du commit actuel.
# Règle bloquante n°1 : un secret trouvé, ou un contrôle en panne = échec.
set -euo pipefail

# Image officielle, épinglée par digest.
IMAGE="zricethezav/gitleaks:v8.30.1@sha256:c00b6bd0aeb3071cbcb79009cb16a60dd9e0a7c60e2be9ab65d25e6bc8abbb7f"
LOG="reports/gitleaks.log"
mkdir -p reports
rm -f reports/gitleaks.json # ne jamais relire un ancien rapport

# Historique incomplet (fetch-depth: 0 oublié) = analyse incomplète, donc on refuse.
if [ "$(git rev-parse --is-shallow-repository)" != "false" ]; then
  echo "PANNE : l'historique Git est incomplet."
  exit 1
fi

# --network none : l'outil lit notre code, il n'a pas besoin d'Internet.
# :ro            : il peut lire le dépôt, pas le modifier.
# --redact       : le secret est masqué dans les logs et dans le rapport.
# --exit-code 2  : 2 veut dire "secret trouvé", pour ne pas confondre avec 1 (erreur).
code=0
docker run --rm --network none --user "$(id -u):$(id -g)" \
  -v "$PWD":/repo:ro -v "$PWD/reports":/reports \
  "$IMAGE" git /repo \
  --log-opts="--full-history HEAD" \
  --redact --verbose --exit-code 2 \
  --report-format json --report-path /reports/gitleaks.json \
  > "$LOG" 2>&1 || code=$?
cat "$LOG"

if [ "$code" -eq 2 ]; then
  echo "BLOQUÉ : au moins un secret détecté."
  exit 1
fi

# Gitleaks peut renvoyer 0 alors que Git a échoué. On vérifie donc aussi ses logs.
if [ "$code" -ne 0 ] || grep -qE "ERR|FTL|(^|[^0-9])0 commits scanned" "$LOG"; then
  rm -f reports/gitleaks.json # ce rapport n'est pas fiable
  echo "PANNE : Gitleaks n'a pas pu faire son travail (code $code)."
  exit 1
fi

echo "OK : aucun secret détecté."
