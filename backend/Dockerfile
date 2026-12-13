FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 STORAGE_DIR=/data
COPY requirements-hosted.txt .
RUN pip install --no-cache-dir -r requirements-hosted.txt
COPY app/ ./app/
CMD ["sh", "-c", "exec python -m uvicorn app.hosted:app --host 0.0.0.0 --port ${PORT:-8080}"]
