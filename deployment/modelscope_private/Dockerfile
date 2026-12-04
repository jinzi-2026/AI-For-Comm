FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    MPLBACKEND=Agg \
    PORT=7860 \
    AI_COMM_DATA_DIR=/mnt/workspace \
    AI_COMM_CONFIG_PATH=/mnt/workspace/config.json

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
    && apt-get update \
    && apt-get install -y --no-install-recommends fonts-noto-cjk iverilog yosys \
    && rm -rf /var/lib/apt/lists/*

COPY . .
RUN chmod +x /app/docker-entrypoint.sh

EXPOSE 7860
ENTRYPOINT ["/app/docker-entrypoint.sh"]
