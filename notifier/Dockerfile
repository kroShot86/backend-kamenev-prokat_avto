FROM python:3.11-slim
WORKDIR /app
RUN pip install --no-cache-dir redis
COPY listener.py .
CMD ["python", "listener.py"]