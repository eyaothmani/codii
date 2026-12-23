FROM node:22-slim AS interface
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY frontend ./
RUN npm run build

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/app/.cache/huggingface \
    CHROMA_DIR=/app/data/.chroma \
    MLFLOW_TRACKING_URI=sqlite:////app/data/mlflow.db \
    ALLOWED_ROOT=/repos \
    CODII_DATA_DIR=/app/data/codii \
    WEB_ENABLED=true

WORKDIR /app
RUN useradd --create-home --uid 1000 app
# git : clonage des dépôts analysés depuis l'interface.
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates && rm -rf /var/lib/apt/lists/*

# torch CPU : image ~4x plus légère que la variante CUDA par défaut.
# REQUIREMENTS=requirements-demo.txt : image légère, sans torch ni modèle.
ARG REQUIREMENTS=requirements.txt
COPY requirements*.txt ./
RUN pip install --extra-index-url https://download.pytorch.org/whl/cpu -r "$REQUIREMENTS"

COPY code_assistant ./code_assistant
COPY --from=interface /frontend/dist ./frontend/dist
RUN mkdir -p /app/data /app/.cache /repos && chown -R app:app /app /repos
USER app

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)" || exit 1

CMD ["uvicorn", "code_assistant.api:app", "--host", "0.0.0.0", "--port", "8000"]
