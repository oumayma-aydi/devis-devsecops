# Image de base : tag lisible + digest qui fixe le contenu exact.
# Elle n'est écrite qu'une fois, les deux étapes en partent.
FROM python:3.14.11-slim-trixie@sha256:6d1ef73b35eb9aa9e2e268517bc82e2e8ec7a74dbac397b46c70b020331084d0 AS base

# --- Étape 1 : installer les dépendances ---
FROM base AS builder
WORKDIR /build
# requirements.txt seul d'abord : tant qu'il ne change pas, Docker garde le cache.
COPY requirements.txt .
# Le venv regroupe les dépendances dans un seul dossier, sans y mettre pip.
RUN python -m venv --without-pip /venv \
    && pip --python /venv/bin/python install --no-cache-dir -r requirements.txt

# --- Étape 2 : l'image livrée ---
FROM base AS runtime
# PATH : utiliser le Python du venv.
# PYTHONDONTWRITEBYTECODE : ne pas écrire de fichiers .pyc.
# PYTHONUNBUFFERED : afficher les logs tout de suite.
ENV PATH="/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Utilisateur sans droits, sans dossier personnel et sans shell.
RUN groupadd --gid 10001 app \
    && useradd --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app

WORKDIR /srv
# Ces fichiers appartiennent à root : l'application peut les lire, pas les modifier.
COPY --from=builder /venv /venv
COPY app/ ./app/

# UID numérique : Kubernetes peut ainsi vérifier que ce n'est pas root.
USER 10001:10001

EXPOSE 8000

# urlopen lève une erreur si /health ne répond pas 200 : le conteneur devient "unhealthy".
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
