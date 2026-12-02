FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core espeak-ng \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml README.md ./
COPY channelforge ./channelforge
RUN pip install --no-cache-dir . edge-tts

COPY channels ./channels
COPY workflows ./workflows
COPY assets ./assets

ENV CHANNELFORGE_DATA=/app/data \
    CHANNELFORGE_HOST=0.0.0.0 \
    CHANNELFORGE_PORT=8420
EXPOSE 8420
VOLUME ["/app/data"]

CMD ["channelforge", "dashboard"]
