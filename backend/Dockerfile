FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN addgroup --system arquiplanet && adduser --system --ingroup arquiplanet arquiplanet
COPY pyproject.toml ./
COPY app ./app
COPY migrations ./migrations
COPY alembic.ini ./
RUN pip install --upgrade pip && pip install .
RUN mkdir -p /data/project-files/objects /data/project-files/staging /data/project-files/quarantine \
    && chown -R arquiplanet:arquiplanet /data/project-files

USER arquiplanet
EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && python -m app.documents.reconcile && python -m app.core.seed && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
