FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app

RUN groupadd --system newsroom \
    && useradd --system --gid newsroom --create-home --home-dir /app --shell /usr/sbin/nologin newsroom

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=newsroom:newsroom app ./app
COPY --chown=newsroom:newsroom tests ./tests
COPY --chown=newsroom:newsroom alembic.ini .
COPY --chown=newsroom:newsroom migrations ./migrations

RUN mkdir -p /var/lib/newsroom/media/quarantine /var/lib/newsroom/media/objects \
    && chown -R newsroom:newsroom /var/lib/newsroom/media \
    && chmod 0700 /var/lib/newsroom/media /var/lib/newsroom/media/quarantine /var/lib/newsroom/media/objects

USER newsroom
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
