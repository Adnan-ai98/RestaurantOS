FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN apt-get update && apt-get install -y --no-install-recommends postgresql-client && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Normalise line endings in case the repo was checked out on Windows (CRLF breaks sh scripts)
RUN sed -i 's/\r$//' docker-entrypoint.sh
ENTRYPOINT ["sh", "/app/docker-entrypoint.sh"]
