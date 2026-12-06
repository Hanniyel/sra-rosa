FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends tzdata && rm -rf /var/lib/apt/lists/*
WORKDIR /app
RUN pip install --no-cache-dir "mcp>=1.9,<2" "cookidoo-api>=0.19" "python-dotenv>=1.0" "uvicorn>=0.30" tzdata
COPY server.py auto.py ./
ENV TZ=America/Mexico_City DESPENSA_DB=/data/despensa.db PORT=8080 PYTHONUNBUFFERED=1
CMD ["python", "server.py"]
