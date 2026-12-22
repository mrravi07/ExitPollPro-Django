FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_DEBUG=False

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r /app/requirements.txt

COPY ExitPollPro /app/ExitPollPro
WORKDIR /app/ExitPollPro

RUN python manage.py collectstatic --no-input && \
    python manage.py migrate --no-input && \
    python manage.py loadelection2019 && \
    python manage.py train_ml_models

RUN addgroup --system app && adduser --system --ingroup app app && \
    chown -R app:app /app
USER app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import http.client; c = http.client.HTTPConnection('127.0.0.1', 8000, timeout=3); c.request('GET', '/health/'); r = c.getresponse(); exit(0 if r.status == 200 else 1)"

CMD ["gunicorn", "ExitPollPro.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--timeout", "60"]
