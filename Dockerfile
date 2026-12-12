# Build from the repository root:
#   docker build -t invoice-reader .
#   docker run -p 8000:8000 -v invoice-data:/app/data invoice-reader
#
# Stage 1: build the React app
FROM node:22-slim AS frontend-build
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: runtime (FastAPI + built frontend + Tesseract OCR)
FROM python:3.12-slim
WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

COPY backend /app/backend
COPY --from=frontend-build /app/frontend/dist /app/frontend/dist

ENV DATA_DIR=/app/data \
    DATABASE_PATH=/app/data/invoices.db \
    PYTHONUNBUFFERED=1

RUN mkdir -p /app/data

EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --app-dir /app/backend --host 0.0.0.0 --port ${PORT:-8000}"]
