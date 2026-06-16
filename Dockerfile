FROM python:3.12-slim AS deps

WORKDIR /build
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
 && pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir \
        'ray[serve]>=2.44.0' \
        'langgraph>=1.2.0' \
        fastapi uvicorn aiohttp \
        numpy redis \
        neo4j \
        opentelemetry-api opentelemetry-sdk \
        'opentelemetry-exporter-otlp-proto-grpc' \
        opentelemetry-instrumentation-fastapi \
        mlflow \
        transformers sentencepiece accelerate

FROM python:3.12-slim

WORKDIR /app
COPY --from=deps /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=deps /usr/local/bin /usr/local/bin
COPY . .

ENV PYTHONUNBUFFERED=1
EXPOSE 8000 8005

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
