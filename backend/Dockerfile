# AquaScope Core (FastAPI). Build context: ./backend
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.lock.txt .
RUN pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.lock.txt
COPY aquascope ./aquascope
COPY data ./data
# non-root; /app/data/ops (database + JWT secret) and data/live (reveal key) must be writable -> mounted volumes in compose
RUN useradd -m -u 10001 aqua && mkdir -p /app/data/ops /app/data/live /app/data/audit /app/data/scenarios && chown -R aqua /app/data
USER aqua
EXPOSE 8077
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8077/api/city/health',timeout=4)"
# Bound to 0.0.0.0 INSIDE the container only; compose publishes it on the host loopback.
CMD ["python", "-m", "uvicorn", "aquascope.api:app", "--host", "0.0.0.0", "--port", "8077"]
