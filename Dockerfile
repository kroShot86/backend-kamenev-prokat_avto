FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

CMD ["sh", "-c", "python -c \"from app import app, db; app.app_context().push(); db.create_all()\" && python seed.py && gunicorn --bind 0.0.0.0:8000 --workers 1 --access-logfile - app:app"]