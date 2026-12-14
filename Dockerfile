FROM python:3.12-slim

WORKDIR /app

# Installation rapide pour la base de données
COPY requirements-db.txt .
RUN pip install --no-cache-dir --default-timeout=300 -r requirements-db.txt

COPY mqtt_database.py .
COPY show_weather.py .
RUN mkdir -p /app/data

# Installation ML avec timeout étendu (300s) et tentatives multiples
COPY requirements.txt .
RUN pip install --no-cache-dir --default-timeout=300 --retries 10 -r requirements.txt

COPY mqtt_server.py .
COPY forest_fire_weather_model.joblib .
COPY model_metadata.json .

CMD ["python", "-u", "mqtt_database.py"]