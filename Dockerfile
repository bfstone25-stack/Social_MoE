FROM python:3.12-slim AS deps

WORKDIR /build
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
 && pip install --no-cache-dir \
        torch --extra-index-url https://download.pytorch.org/whl/cu121 \
 && pip install --no-cache-dir -r requirements.txt --ignore-requires-python \
 && pip install --no-cache-dir \
        'langgraph>=1.2.0' \
        'ray[serve]>=2.44.0' \
        fastapi uvicorn aiohttp

FROM python:3.12-slim

WORKDIR /app
COPY --from=deps /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=deps /usr/local/bin /usr/local/bin
COPY . .

ENV PYTHONUNBUFFERED=1
EXPOSE 8000 8005

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
