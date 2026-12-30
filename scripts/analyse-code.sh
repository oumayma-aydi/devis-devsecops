#!/usr/bin/env bash
# Lit notre code (Semgrep) et notre Dockerfile (Hadolint), sans rien exécuter.
# Ces deux contrôles sont INFORMATIFS : ils préviennent, ils ne bloquent pas.
set -euo pipefail

# Images officielles, épinglées par digest.
SEMGREP="semgrep/semgrep:1.190.0-nonroot@sha256:450e7629f8bf35e13a25f1a0824c8cfebdebd08e7325823d8ac2cc8be189de45"
HADOLINT="hadolint/hadolint:v2.17.0@sha256:fcfb13bca1f605f3eb57d6afe57feb3451d1d4cbdfee1d3bdeeb3e7275b0f569"

mkdir -p reports
rm -f reports/semgrep.json reports/hadolint.json # ne jamais relire un ancien rapport

echo "== Semgrep : le code Python et le pipeline =="
# p/python et p/github-actions : listes de règles publiques, téléchargées à chaque fois.
# --metrics off : n'envoyer aucune statistique d'utilisation.
docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp \
  -v "$PWD":/src:ro -v "$PWD/reports":/reports -w /src \
  "$SEMGREP" semgrep scan --config p/python --config p/github-actions \
  --metrics off --disable-version-check \
  --json --output /reports/semgrep.json . \
  || { rm -f reports/semgrep.json; echo "ATTENTION : Semgrep est en panne."; }

echo "== Hadolint : le Dockerfile =="
# --no-fail : un conseil trouvé n'est pas une erreur. --network none : pas besoin d'Internet.
docker run --rm --network none -i "$HADOLINT" \
  hadolint --no-fail --format json - < Dockerfile > reports/hadolint.json \
  || { rm -f reports/hadolint.json; echo "ATTENTION : Hadolint est en panne."; }

echo "Analyse du code terminée."
