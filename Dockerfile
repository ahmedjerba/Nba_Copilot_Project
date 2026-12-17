FROM python:3.13-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt fastapi==0.138.0 uvicorn==0.49.0 streamlit==1.54.0 httpx lightgbm hdbscan psycopg[binary]

COPY . .

ENV PYTHONPATH=/app:/app/Composant3
ENV PYTHONUNBUFFERED=1
