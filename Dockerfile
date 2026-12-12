# Build from the repository root:
#   docker build -t invoice-reader .
#   docker run -p 8000:8000 -v invoice-data:/app/data invoice-reader
FROM python:3.12-slim

WORKDIR /app

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

COPY backend /app/backend
COPY frontend/dist /app/frontend/dist

ENV DATA_DIR=/app/data \
    DATABASE_PATH=/app/data/invoices.db \
    PYTHONUNBUFFERED=1

RUN mkdir -p /app/data

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--app-dir", "/app/backend", "--host", "0.0.0.0", "--port", "8000"]
