# fairvalue web demo + API image.
# Build:  docker build -t fairvalue .
# Run UI: docker run -p 8501:8501 fairvalue
# Run API: docker run -p 8000:8000 fairvalue uvicorn fairvalue.api.main:app --host 0.0.0.0 --port 8000
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8501 \
    FAIRVALUE_ARTIFACTS=/app/artifacts

# libgomp is needed by LightGBM; curl for the healthcheck.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install dependencies first so code edits don't bust the pip layer.
COPY pyproject.toml README.md ./
COPY src/ src/
RUN pip install ".[app]"

COPY configs/ configs/
COPY app/ app/
# Streamlit reads its theme from .streamlit/ in the working directory.
COPY app/.streamlit/ .streamlit/
COPY artifacts/ artifacts/

RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

EXPOSE 8501 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD curl -fsS "http://localhost:${PORT}/_stcore/health" || curl -fsS "http://localhost:${PORT}/health" || exit 1

CMD ["sh", "-c", "streamlit run app/streamlit_app.py --server.port=${PORT} --server.address=0.0.0.0 --server.headless=true"]
