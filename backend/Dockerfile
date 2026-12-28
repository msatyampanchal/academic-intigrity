FROM python:3.13-slim
# Reads scanned pages, in English.
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng tesseract-ocr-osd \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir --root-user-action=ignore uv==0.11.32
WORKDIR /srv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1 PATH="/srv/.venv/bin:$PATH"
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY app/integrations/model.py /tmp/model.py
RUN python /tmp/model.py /opt/models
ENV EMBEDDING_MODEL_PATH=/opt/models/all-MiniLM-L6-v2 ORT_DISABLE_TELEMETRY=1
COPY alembic.ini ./
COPY migrations migrations
COPY app app
RUN useradd --system --uid 10001 aip && install -d -o aip -m 700 /data
USER aip
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--proxy-headers"]
