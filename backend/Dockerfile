# syntax=docker/dockerfile:1
# FinSight API image: non-root, includes Tesseract (fra/eng/ara) for receipt OCR.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Tesseract OCR with French, English and Arabic traineddata (Sprint 5 OCR).
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        tesseract-ocr \
        tesseract-ocr-fra \
        tesseract-ocr-eng \
        tesseract-ocr-ara \
        libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Dependencies first (cached layer).
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Application code.
COPY wsgi.py .
COPY app ./app

RUN addgroup --system finsight && adduser --system --ingroup finsight finsight
USER finsight

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4).status == 200 else 1)"

# 2 workers is enough for development/demo; raise via GUNICORN_WORKERS in production.
CMD ["sh", "-c", "gunicorn --workers ${GUNICORN_WORKERS:-2} --bind 0.0.0.0:8000 --timeout 60 --access-logfile - wsgi:app"]
