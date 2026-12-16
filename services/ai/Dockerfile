FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /srv

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
COPY migrations ./migrations

# The storage directory must exist and belong to the app user before a volume is mounted
# on it: Docker copies that ownership into a new named volume.
RUN useradd --system --no-create-home app \
    && mkdir -p /data/storage \
    && chown -R app:app /data

USER app

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
