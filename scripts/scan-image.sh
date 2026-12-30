#!/usr/bin/env bash
# Analyse l'image Docker déjà construite et range les rapports dans reports/.
# Ce script PRODUIT les preuves. Il ne décide pas : la décision viendra à part.
set -euo pipefail

IMAGE="devis-api:local"

# Outils officiels, épinglés par digest.
TRIVY="aquasec/trivy:0.77.0@sha256:6c905f47039ccead7e05e9c452b9a880e02d5a410d7eb6b70fa71fd9f7f54a36"
SYFT="anchore/syft:v1.58.0@sha256:1be4f32a53fdf0e20751603b88a26853044648089a017cc5cad7f5778a9fda03"
GRYPE="anchore/grype:v0.124.0@sha256:4a04a5aa499cf7b31034a7a64adc098d642ab35b76535db878503dfacf8e9a77"

mkdir -p reports
# Ne jamais relire les rapports d'une ancienne analyse.
rm -f reports/trivy.json reports/sbom.cdx.json reports/grype.json

# On exporte l'image dans image/image.tar. Les outils lisent ce fichier :
# pas besoin de leur donner accès à Docker. C'est aussi ce fichier qui sera publié.
mkdir -p image
docker save "$IMAGE" --output image/image.tar
sha256sum image/image.tar > reports/image.sha256 # la preuve de ce qui a été analysé

# Dossier de travail temporaire, supprimé à la fin.
# /var/tmp est sur le disque. /tmp peut être en mémoire vive, donc trop petit
# pour les bases de vulnérabilités de Trivy et de Grype.
TMP="$(mktemp -d -p /var/tmp)"
trap 'rm -rf "$TMP"' EXIT
mkdir "$TMP/travail"

# Options communes : notre utilisateur (pas root), image en lecture seule,
# /tmp pour les fichiers de travail, /reports pour les résultats.
OPTIONS=(--rm --user "$(id -u):$(id -g)" -e XDG_CACHE_HOME=/tmp
  -v "$PWD/image":/scan:ro -v "$TMP/travail":/tmp -v "$PWD/reports":/reports)

echo "== Trivy : toutes les vulnérabilités, sans filtre =="
docker run "${OPTIONS[@]}" "$TRIVY" image --input /scan/image.tar \
  --scanners vuln \
  --format json --output /reports/trivy.json

echo "== Syft : la liste des composants (SBOM) =="
docker run "${OPTIONS[@]}" --network none -e SYFT_CHECK_FOR_APP_UPDATE=false \
  "$SYFT" scan docker-archive:/scan/image.tar \
  --output cyclonedx-json=/reports/sbom.cdx.json

# Grype est informatif : s'il tombe en panne, on prévient sans bloquer.
echo "== Grype : second avis, à partir du SBOM =="
docker run "${OPTIONS[@]}" -e GRYPE_CHECK_FOR_APP_UPDATE=false \
  "$GRYPE" sbom:/reports/sbom.cdx.json --output json --file /reports/grype.json \
  || { rm -f reports/grype.json; echo "ATTENTION : Grype est en panne, pas de second avis."; }

echo "Rapports prêts :"
ls -lh reports
