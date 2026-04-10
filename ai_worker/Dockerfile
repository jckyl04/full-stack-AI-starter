# Build context: project root (set in docker-compose.yml)
FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    git \
    && rm -rf /var/lib/apt/lists/*

# torch (CPU-only) is required only for the one-time ONNX export via optimum.
# The serving path uses ONNX Runtime exclusively — torch is not imported at inference time.
COPY ai_worker/requirements.txt .
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu && \
    pip install --no-cache-dir -r requirements.txt

# shared package
COPY shared/ /app/shared/

# AI Worker application
COPY ai_worker/app/ /app/app/

ENV PYTHONPATH=/app
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# /app/model_cache is mounted as a named Docker volume so ONNX models exported
# on first startup persist across container restarts.
VOLUME ["/app/model_cache"]

EXPOSE 8001

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001", "--workers", "1"]
