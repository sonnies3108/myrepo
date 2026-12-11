FROM python:3.12.8-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY emulator.py ./
COPY config.example.yaml ./config.yaml

RUN useradd --system --uid 10001 emulator
USER emulator

CMD ["python", "emulator.py", "-c", "/app/config.yaml"]
