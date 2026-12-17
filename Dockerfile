FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml requirements.txt README.md ./
RUN pip install --no-cache-dir -r requirements.txt

COPY config ./config
COPY memoryos ./memoryos

ENV MEMORYOS_DATA_DIR=/data
VOLUME ["/data"]
EXPOSE 8080

CMD ["uvicorn", "memoryos.api.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8080"]
