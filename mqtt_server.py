"""
AIoT - Forest Fire Risk Classification
Python MQTT inference service for the Kaggle Extra Trees pipeline.

Expected ESP32 telemetry JSON:
{
  "temperature": 24.0,
  "humidity": 50.0,
  "wind_speed": 12.5,
  "rain": 0.2
}

Published prediction JSON:
{
  "prediction": "fire" or "not_fire",
  "risk_probability": 0.42,
  "model": "Extra_Trees"
}
"""

import json
import logging
import os
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import paho.mqtt.client as mqtt

# ---------------------------------------------------------
# 1. CONFIGURATION
# ---------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "forest_fire_weather_model.joblib"
METADATA_PATH = BASE_DIR / "model_metadata.json"

MQTT_HOST = "broker.hivemq.com"
MQTT_PORT = 1883

# Must match the topics in the ESP32 sketch.
DEVICE_ID = "demo01"
TOPIC_TELEMETRY = f"aiot/forest-risk/{DEVICE_ID}/telemetry"
TOPIC_PREDICTION = f"aiot/forest-risk/{DEVICE_ID}/prediction"

# This threshold is an initial classification threshold, not a
# validated operational fire-risk threshold.
FIRE_THRESHOLD = 0.50

FEATURES = ["temperature", "rh", "ws", "rain"]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)
log = logging.getLogger("forest-fire-mqtt")


# ---------------------------------------------------------
# 2. LOAD THE TRAINED MODEL
# ---------------------------------------------------------

if not MODEL_PATH.exists():
    raise FileNotFoundError(
        f"Model not found: {MODEL_PATH}\n"
        "Download forest_fire_weather_model.joblib from Kaggle "
        "and place it beside mqtt_server.py."
    )

model = joblib.load(MODEL_PATH)

metadata = {}
if METADATA_PATH.exists():
    with open(METADATA_PATH, "r", encoding="utf-8") as f:
        metadata = json.load(f)

metadata_features = metadata.get("features")
if metadata_features and metadata_features != FEATURES:
    raise ValueError(
        f"Feature mismatch. Metadata says {metadata_features}, "
        f"server expects {FEATURES}."
    )

log.info("Model loaded successfully.")
log.info("Model name: %s", metadata.get("model_name", "unknown"))
log.info("Expected features: %s", FEATURES)


# ---------------------------------------------------------
# 3. PREDICTION FUNCTION
# ---------------------------------------------------------

def predict_weather(payload: dict) -> dict:
    """Convert ESP32 telemetry to model inputs and predict its class."""

    required_esp_fields = [
        "temperature", "humidity", "wind_speed", "rain"
    ]
    missing = [key for key in required_esp_fields if key not in payload]
    if missing:
        raise ValueError(f"Missing telemetry fields: {missing}")

    # Map ESP32 JSON names to the exact Kaggle model feature names.
    row = {
        "temperature": float(payload["temperature"]),
        "rh": float(payload["humidity"]),
        "ws": float(payload["wind_speed"]),
        "rain": float(payload["rain"]),
    }

    values = np.array(list(row.values()), dtype=float)
    if not np.all(np.isfinite(values)):
        raise ValueError("Telemetry contains NaN or infinite values.")

    # Basic physical-range checks. These are sanity checks, not
    # calibration of the Wokwi sensors.
    if not 0 <= row["rh"] <= 100:
        raise ValueError("Humidity must be between 0 and 100%.")
    if row["temperature"] < -50 or row["temperature"] > 70:
        raise ValueError("Temperature is outside the accepted sanity range.")
    if row["ws"] < 0 or row["rain"] < 0:
        raise ValueError("Wind and rainfall cannot be negative.")

    X_live = pd.DataFrame([row], columns=FEATURES)

    # Find the probability column corresponding to class 1 (fire).
    probabilities = model.predict_proba(X_live)[0]
    classes = list(model.named_steps["model"].classes_) \
        if hasattr(model, "named_steps") else list(model.classes_)

    if 1 not in classes:
        raise RuntimeError(f"Model does not contain positive class 1: {classes}")

    fire_index = classes.index(1)
    fire_probability = float(probabilities[fire_index])

    prediction = (
        "fire" if fire_probability >= FIRE_THRESHOLD else "not_fire"
    )

    return {
        "prediction": prediction,
        "risk_probability": round(fire_probability, 6),
        "model": metadata.get("model_name", "Extra_Trees"),
    }


# ---------------------------------------------------------
# 4. MQTT CALLBACKS
# ---------------------------------------------------------

def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code == 0:
        log.info("Connected to MQTT broker %s:%s", MQTT_HOST, MQTT_PORT)
        client.subscribe(TOPIC_TELEMETRY, qos=0)
        log.info("Subscribed to: %s", TOPIC_TELEMETRY)
        log.info("Publishing predictions to: %s", TOPIC_PREDICTION)
    else:
        log.error("MQTT connection failed, reason code: %s", reason_code)


def on_message(client, userdata, msg):
    log.info("Telemetry received on %s", msg.topic)

    try:
        payload = json.loads(msg.payload.decode("utf-8"))
        log.info("Input: %s", payload)

        result = predict_weather(payload)
        result_json = json.dumps(result)

        info = client.publish(
            TOPIC_PREDICTION,
            result_json,
            qos=0,
            retain=False
        )

        if info.rc == mqtt.MQTT_ERR_SUCCESS:
            log.info("Prediction published: %s", result_json)
        else:
            log.error("Could not publish prediction. MQTT rc=%s", info.rc)

    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        log.error("Invalid JSON message: %s", exc)
    except (ValueError, TypeError, KeyError) as exc:
        log.error("Invalid telemetry: %s", exc)
    except Exception:
        log.exception("Unexpected prediction error")


# ---------------------------------------------------------
# 5. START MQTT CLIENT
# ---------------------------------------------------------

def main():
    # Paho MQTT 2.x callback API.
    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id="ForestFirePythonInference"
    )

    client.on_connect = on_connect
    client.on_message = on_message

    client.reconnect_delay_set(min_delay=1, max_delay=30)

    log.info("Starting AIoT forest-fire inference service...")
    log.info("Waiting for ESP32 telemetry...")
    client.connect(MQTT_HOST, MQTT_PORT, keepalive=60)
    client.loop_forever()


if __name__ == "__main__":
    main()
