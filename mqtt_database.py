import os
import json
import sqlite3
from pathlib import Path
import paho.mqtt.client as mqtt

BROKER = os.getenv("MQTT_HOST", "broker.hivemq.com")
PORT = int(os.getenv("MQTT_PORT", "1883"))
TOPIC = os.getenv("MQTT_TOPIC", "aiot/forest-risk/demo01/telemetry")

# Fonctionne à la fois dans Docker (/app/data) et en local (./data)
DEFAULT_DB = "/app/data/incendie.db" if Path("/app/data").exists() else "data/incendie.db"
DATABASE = os.getenv("DB_PATH", DEFAULT_DB)


def initialize_database():
    Path(DATABASE).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DATABASE)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS weather_data (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            temperature REAL NOT NULL,
            humidity REAL NOT NULL,
            wind_speed REAL NOT NULL,
            rain REAL NOT NULL,
            edge_prediction TEXT,
            edge_probability REAL,
            inference_us INTEGER,
            date_heure DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Ajout automatique des colonnes si une ancienne table existe déjà
    existing_cols = {
        row[1] for row in conn.execute("PRAGMA table_info(weather_data)").fetchall()
    }
    if "edge_prediction" not in existing_cols:
        conn.execute("ALTER TABLE weather_data ADD COLUMN edge_prediction TEXT")
    if "edge_probability" not in existing_cols:
        conn.execute("ALTER TABLE weather_data ADD COLUMN edge_probability REAL")
    if "inference_us" not in existing_cols:
        conn.execute("ALTER TABLE weather_data ADD COLUMN inference_us INTEGER")

    conn.commit()
    conn.close()
    print(f"Table weather_data ready in {DATABASE}!")


def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code == 0:
        print("MQTT connection successful!")
        client.subscribe(TOPIC)
        print("Subscribed to topic:", TOPIC)
    else:
        print("MQTT connection error:", reason_code)


def on_message(client, userdata, msg):
    try:
        data = json.loads(msg.payload.decode("utf-8"))
        print("\nNew weather data received:", data)

        temperature = float(data["temperature"])
        humidity = float(data["humidity"])
        wind_speed = float(data["wind_speed"])
        rain = float(data["rain"])
        edge_pred = data.get("edge_prediction", None)
        edge_prob = float(data["edge_probability"]) if "edge_probability" in data else None
        inf_us = int(data["inference_us"]) if "inference_us" in data else None

        conn = sqlite3.connect(DATABASE)
        conn.execute("""
            INSERT INTO weather_data
            (temperature, humidity, wind_speed, rain, edge_prediction, edge_probability, inference_us)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (temperature, humidity, wind_speed, rain, edge_pred, edge_prob, inf_us))

        conn.commit()
        conn.close()
        print("Weather data + Edge AI result saved in SQLite!")

    except Exception as e:
        print("Error:", e)


if __name__ == "__main__":
    initialize_database()
    client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
    client.on_connect = on_connect
    client.on_message = on_message

    print("Connecting to MQTT broker...")
    client.connect(BROKER, PORT, 60)
    client.loop_forever()