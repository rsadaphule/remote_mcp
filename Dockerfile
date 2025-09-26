FROM python:3.11-slim

WORKDIR /app

# Faster rebuilds: install deps first
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy app
COPY remote_server.py ./remote_server.py
COPY task_manager.py ./task_manager.py     

# Optional: make imports predictable
ENV PYTHONPATH=/app

EXPOSE 8000

# Boot the ASGI app by module:object
CMD sh -c "uvicorn remote_server:app --host 0.0.0.0 --port ${PORT:-8000}"
