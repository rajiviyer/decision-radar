FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    RADAR_STORE=/data/decisions.json

WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
COPY examples ./examples
RUN pip install --no-cache-dir . \
    && groupadd --gid 10001 radar \
    && useradd --uid 10001 --gid radar --no-create-home radar \
    && mkdir /data \
    && chown radar:radar /data

USER 10001:10001
VOLUME ["/data"]
CMD ["python", "-m", "decision_radar.server"]
