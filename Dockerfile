# Saathi - one image: the React app is built, then served by FastAPI together with the API.
# NOTE: written for convenience but NOT built or run in the development environment (no Docker daemon
# was available there) - see TEST_REPORT.md. The tested path is ./scripts/run.sh.

FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    FRONTEND_DIST=/app/frontend/dist \
    DATABASE_URL=sqlite:////data/dairy.db \
    RAG_INDEX_DIR=/data/index
RUN useradd --create-home --uid 10001 saathi && mkdir -p /data && chown saathi:saathi /data
WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install -r requirements.txt
COPY backend/ ./
COPY --from=web /web/dist /app/frontend/dist
USER saathi
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health').status == 200 else 1)"
# 0.0.0.0 inside the container only; compose.yaml publishes the port on the host's 127.0.0.1.
CMD ["sh", "-c", "python -m app.migrate && python -m app.seed && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
