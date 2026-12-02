FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 KSK_DATA_DIR=/var/lib/ksk KSK_OUTPUT_DIR=/var/lib/ksk/web-bung TZ=Asia/Ho_Chi_Minh
WORKDIR /app
COPY requirements.txt /app/requirements.txt
RUN apt-get update \
    && apt-get install -y --no-install-recommends tzdata \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir -r requirements.txt \
    && useradd --uid 10001 --create-home ksk \
    && mkdir -p /var/lib/ksk \
    && chown ksk:ksk /var/lib/ksk
COPY --chown=ksk:ksk app/ /app/
USER ksk
EXPOSE 8000
CMD ["uvicorn", "asgi:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-access-log", "--limit-concurrency", "64"]
