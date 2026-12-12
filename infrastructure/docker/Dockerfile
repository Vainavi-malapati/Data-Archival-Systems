# ArchivalIQ application image (API, worker and migration job share this image).
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/srv/backend

WORKDIR /srv

RUN groupadd --system app && useradd --system --gid app --home-dir /srv --no-create-home app

COPY requirements/runtime.txt requirements/constraints.txt /srv/requirements/
RUN pip install -r /srv/requirements/runtime.txt -c /srv/requirements/constraints.txt

COPY backend /srv/backend
COPY frontend /srv/frontend

USER app
EXPOSE 8000

CMD ["uvicorn", "--factory", "app.main:create_app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
