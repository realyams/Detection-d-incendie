# Conception et simulation d'un système AIoT de détection précoce des incendies par Machine Learning avec alertes automatiques

**M2 I2A – Embedded Systems and IoT – UMBB 2026-2027**  
**Team n°08:** IGHIL AMEUR Asmaa Yamina, HABI Maroua, HAMDI Amira, BENJAKBOUB Hayet, BENKEMACHE Sabrina, TELDJA Hamida

---

## 1. What this project does

This project implements a hybrid **Edge–Fog/Cloud AIoT** forest-fire risk classification system:

1. **Edge (ESP32 in Wokwi + FreeRTOS + TinyML):** Reads temperature and humidity (`DHT22`), wind speed (potentiometer), and 24-hour cumulative rainfall (interrupt-driven rain-gauge button), runs an embedded `emlearn` Random Forest model locally (`< 1 ms`) to trigger LEDs and a buzzer even without network connectivity, and publishes telemetry + local predictions over MQTT.
2. **Fog / Inference & Storage (Python + Docker):**
   - `mqtt_server.py` subscribes to ESP32 telemetry, runs a full scikit-learn `Extra_Trees` pipeline (`forest_fire_weather_model.joblib`), and publishes confirmation predictions back to the ESP32.
   - `mqtt_database.py` persists incoming telemetry and Edge inference metadata into SQLite (`data/incendie.db`).
3. **Broker Security & REST Bridge (`Securite/E5-mqtt-rest/`):** Provides a secured Mosquitto broker (password authentication + ACLs), QoS 0/1/2 + Last Will (`online`/`offline`), and a Flask HTTP/REST bridge (`/api/v1/*`) for dashboards and remote buzzer control (`mute`/`unmute`).

```text
+-----------------------------------+        MQTT (telemetry + edge ML)        +-------------------------------------+
|        EDGE: ESP32 (Wokwi)        | -----------------------------------------> |      FOG / CLOUD (Python/Docker)    |
|  - DHT22 (Temp, RH)               |   aiot/forest-risk/demo01/telemetry        |  - mqtt_server.py (Extra_Trees ML)  |
|  - Wind Potentiometer + Rain IRQ  |                                            |  - mqtt_database.py -> SQLite DB    |
|  - FreeRTOS (3 tasks, queues)     | <----------------------------------------- |    (data/incendie.db)               |
|  - TinyML emlearn (< 1 ms)        |   aiot/forest-risk/demo01/prediction       +-------------------------------------+
|  - LEDs (Green/Red) + Buzzer      |        MQTT (cloud ML confirmation)
+-----------------------------------+

                     [Optional E5 Security & REST Module: Securite/E5-mqtt-rest/]
ESP32 ──MQTT (m2i2a/08/edge/*)──► Mosquitto (:1883/:9001, ACL+Auth) ◄──MQTT── Flask Bridge (:5000 /api/v1/*)
```

---

## 2. Architecture

| Layer | What runs there | Location |
|---|---|---|
| **Edge (E6)** | ESP32 (Wokwi), FreeRTOS (`taskAcquisition`, `taskInference`, `taskCommunication`), `emlearn` TinyML C header | [`Securite/E5-mqtt-rest/sketch/sketch.ino`](Securite/E5-mqtt-rest/sketch/sketch.ino) |
| **Fog / ML Inference** | Python MQTT subscriber/publisher running `Extra_Trees` (`forest_fire_weather_model.joblib`) | [`mqtt_server.py`](mqtt_server.py) |
| **Persistence / DB** | Python MQTT subscriber saving `weather_data` to SQLite (`data/incendie.db`) + CLI viewer scripts | [`mqtt_database.py`](mqtt_database.py), [`show_weather.py`](show_weather.py), [`show_data.py`](show_data.py) |
| **Containerization** | Docker Compose stack launching `aiot-database` and `aiot-inference` | [`docker-compose.yml`](docker-compose.yml), [`Dockerfile`](Dockerfile) |
| **Security & REST Bridge (E5)** | Mosquitto broker (auth + ACLs) and Flask REST API (`m2i2a/08/#`) | [`Securite/E5-mqtt-rest/`](Securite/E5-mqtt-rest/README.md) |
| **ML Training & Dataset** | Kaggle/Jupyter notebook and Algerian forest fires dataset | [`iotprojectnotebook.ipynb`](iotprojectnotebook.ipynb), [`The extended Algerian forest fires dataset.xlsx`](The%20extended%20Algerian%20forest%20fires%20dataset.xlsx) |

---

## 3. Requirements

- **Docker & Docker Compose** (recommended for running the Fog/DB services and the Mosquitto/REST stack)
- **Python 3.11 / 3.12** (Docker uses `python:3.12-slim`)
- **Python packages:**
  - Inference + DB ([`requirements.txt`](requirements.txt)): `paho-mqtt>=2,<3`, `joblib>=1.3`, `numpy>=1.26,<2.2`, `pandas>=2.1,<3.0`, `scikit-learn==1.6.1`
  - DB-only ([`requirements-db.txt`](requirements-db.txt)): `paho-mqtt>=2,<3`
  - E5 REST Bridge ([`Securite/E5-mqtt-rest/bridge/requirements.txt`](Securite/E5-mqtt-rest/bridge/requirements.txt)): `flask>=3.0`, `paho-mqtt>=2.0`
- **Wokwi / Arduino-ESP32** with libraries from [`Securite/E5-mqtt-rest/sketch/libraries.txt`](Securite/E5-mqtt-rest/sketch/libraries.txt):
  - `DHT sensor library`, `Adafruit Unified Sensor`, `ArduinoJson`, `PubSubClient`
  - Generated `emlearn` header `forest_fire_model_float.h` (placed beside `sketch.ino`)

---

## 4. How to run (step by step)

### 1. Fog / Cloud Services (Docker — recommended)
From the repository root:
```bash
docker compose up -d --build
```
This builds the image from [`Dockerfile`](Dockerfile) using [`requirements.txt`](requirements.txt) and [`requirements-db.txt`](requirements-db.txt), loads `.env`, and starts:
- `aiot-database` (`mqtt_database.py`) writing to `./data/incendie.db`
- `aiot-inference` (`mqtt_server.py`) loading `forest_fire_weather_model.joblib`

To run locally without Docker, create a fresh virtual environment first:
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python mqtt_server.py
python mqtt_database.py
```

### 2. Edge Simulation (Wokwi)
1. Open [`Securite/E5-mqtt-rest/sketch/sketch.ino`](Securite/E5-mqtt-rest/sketch/sketch.ino) in Wokwi (with `forest_fire_model_float.h` in the sketch folder).
2. Verify `MQTT_SERVER` (`broker.hivemq.com`) and topics (`aiot/forest-risk/demo01/...`) match the inference service.
3. Start the Wokwi simulation.

### 3. Inspect Stored Data
Run from the repository root:
```bash
python show_weather.py   # Latest 10 rows in weather_data (data/incendie.db)
python show_data.py      # Rows in capteurs table (data/incendie.db)
```

### 4. Optional: E5 Secured Mosquitto + Flask REST Bridge
```bash
cd Securite/E5-mqtt-rest
docker compose up -d --build
./scripts/test_rest.sh http://localhost:5000
```
Exposes Mosquitto on ports `1883` (MQTT) / `9001` (WebSocket) and the REST API on port `5000` (`/health`, `/api/v1/capteurs/latest`, `/api/v1/capteurs/history`, `/api/v1/etat`, `/api/v1/status`, `/api/v1/topics`, `/api/v1/commande`, `/api/v1/publish`).

### 5. How to see that it works
- **Wokwi Serial Monitor:** prints sensor readings, `[EDGE-ML]` inference time in `µs`, local classification, MQTT publish confirmation, and `[FOG-AI]` confirmation messages.
- **`mqtt_server.py` logs:** show incoming JSON telemetry and published `"prediction": "fire" | "not_fire"` with `risk_probability`.
- **`show_weather.py`:** prints newly saved rows from `data/incendie.db`.

---

## 5. Data format and MQTT topics

### E6 TinyML Weather Pipeline (`broker.hivemq.com:1883`)

| Topic | Direction | QoS | Payload |
|---|---|---|---|
| `aiot/forest-risk/demo01/telemetry` | ESP32 → `mqtt_server.py` & `mqtt_database.py` | 0 | Weather features + Edge TinyML metadata |
| `aiot/forest-risk/demo01/prediction` | `mqtt_server.py` → ESP32 | 0 | Fog/Cloud `Extra_Trees` prediction |

**Telemetry payload example (ESP32 → Fog/Cloud):**
```json
{
  "temperature": 35.0,
  "humidity": 30.0,
  "wind_speed": 18.0,
  "rain": 0.0,
  "edge_prediction": "fire",
  "edge_probability": 0.85,
  "inference_us": 420
}
```
- `temperature`: °C (`DHT22`)
- `humidity`: % relative humidity (`DHT22`)
- `wind_speed`: km/h (`0–60 km/h` scaled from 12-bit ADC on `GPIO 34`)
- `rain`: mm accumulated over 24 hourly buckets (`0.2 mm` per rain-button tip on `GPIO 14`)
- `edge_prediction`: `"fire"` or `"not_fire"`
- `edge_probability`: local Random Forest class-1 probability (`0.0–1.0`)
- `inference_us`: embedded inference time in microseconds

**Prediction payload example (`mqtt_server.py` → ESP32):**
```json
{
  "prediction": "fire",
  "risk_probability": 0.928937,
  "model": "Extra_Trees"
}
```

### E5 Secured Broker & REST Topics (`Securite/E5-mqtt-rest/`)

| Topic | Direction | QoS | Retain | Content |
|---|---|---|---|---|
| `m2i2a/08/edge/capteurs` | ESP32 → Broker | 0 | No | Sensor JSON (`equipe`, `temp`, `hum`, `fumee`, `flamme`, `etat`, `nom_etat`, `uptime_ms`) |
| `m2i2a/08/edge/status` | ESP32 → Broker | 1 | Yes | `online` / `offline` (via MQTT Last Will) |
| `m2i2a/08/etat/courant` | Bridge → Broker | 1 | Yes | Consolidated state (`0` `NORMAL`, `1` `ALERTE PRECOCE`, `2` `INCENDIE CONFIRME`) |
| `m2i2a/08/alerte` | Bridge → Broker | 1 / 2 | No | Alert when `etat >= 1` (QoS 1 for `etat=1`, QoS 2 for `etat=2`) |
| `m2i2a/08/cmd/buzzer` | Bridge → ESP32 | 1 | No | `"mute"` / `"unmute"` |

---

## 6. Dataset and models

- **Dataset:** [`The extended Algerian forest fires dataset.xlsx`](The%20extended%20Algerian%20forest%20fires%20dataset.xlsx) — ABID (2026), Mendeley Data (`DOI 10.17632/8rkd9cdgs5.1`), 1,215 observations.
- **Inputs & target:** 4 weather features matching the Wokwi sensors (`temperature`, `rh`, `ws`, `rain`) predicting binary `classes` (`not fire = 0`, `fire = 1`). Fire Weather Index (FWI) sub-indices are intentionally excluded.
- **Split & validation:** 80% train / 20% stratified test (`random_state`, `stratify=y`), with stratified cross-validation selecting the best pipeline on macro F1.
- **Models compared in [`iotprojectnotebook.ipynb`](iotprojectnotebook.ipynb):**
  - `Dummy_baseline` (`most_frequent`)
  - `Logistic_Regression` (`StandardScaler`, `class_weight="balanced"`)
  - `Random_Forest` (400 trees, `min_samples_leaf=2`, `class_weight="balanced"`)
  - `Extra_Trees` (400 trees, `min_samples_leaf=2`, `class_weight="balanced"`) — **selected and exported** to [`forest_fire_weather_model.joblib`](forest_fire_weather_model.joblib)
- **Test set metrics ([`model_metadata.json`](model_metadata.json)):**
  - Accuracy: `0.8519` | Balanced Accuracy: `0.8519`
  - Precision (`fire`): `0.8640` | Recall (`fire`): `0.8504` | F1 (`fire`): `0.8571`
  - F1 Macro: `0.8516` | ROC AUC: `0.9119`
- **Edge model:** 20-tree Random Forest exported to C via `emlearn` (`forest_fire_model_float.h`).

---

## 7. Security

- **MQTT Authentication & ACLs ([`Securite/E5-mqtt-rest/mosquitto/config/`](Securite/E5-mqtt-rest/mosquitto/config/mosquitto.conf)):**
  - `allow_anonymous false`
  - `password_file` (`passwd` using PBKDF2-SHA512 password hashes for `esp32` and `bridge`)
  - `acl.conf`: `esp32` can only write `m2i2a/08/edge/#` and read `m2i2a/08/cmd/#`; `bridge` has `readwrite` on `m2i2a/08/#`
- **REST API Protection (`bridge.py`):** `POST /api/v1/commande` and `POST /api/v1/publish` enforce the `X-API-Key` header whenever `API_KEY` is set.
- **Configuration note:** Root [`.env`](.env) contains only public HiveMQ demo settings (`broker.hivemq.com`). Before any public deployment of the E5 stack, replace the lab credentials in [`Securite/E5-mqtt-rest/docker-compose.yml`](Securite/E5-mqtt-rest/docker-compose.yml), configure `API_KEY`, and enable TLS (port `8883`) on Mosquitto.

---

## 8. Tests to try

1. **Normal vs. Fire weather test (E6):** In Wokwi, set low humidity / high temperature (`> 35 °C`, `< 35% RH`) and low rain (`0 mm`) vs. mild/rainy conditions (click the rain button to add `0.2 mm` tips). Verify LEDs/buzzer on Wokwi, logs in `mqtt_server.py`, and records via `python show_weather.py`.
2. **Offline / Network cut resilience:** Disconnect Wi-Fi/broker in Wokwi; `taskInference` continues running local `emlearn` predictions and actuating LEDs/buzzer without blocking (full `mqttQueue` drops stale packets gracefully).
3. **E5 QoS / Retained / Last Will & REST API tests:**
   ```bash
   cd Securite/E5-mqtt-rest
   ./scripts/demo_qos.sh localhost
   ./scripts/test_rest.sh http://localhost:5000
   ```

---

## 9. Limits

- **Academic prototype only:** Not a certified fire-detection or life-safety alarm system.
- **Historical classification, not forecasting:** As noted in [`model_metadata.json`](model_metadata.json), the ML model classifies historical weather observations (`fire` vs. `not fire` classes) rather than validated future-fire forecasting, and excludes FWI indices.
- **Simulation assumptions:** Wokwi inference timings `[I]` and sensor inputs (wind potentiometer, rain pushbutton) are simulated approximations; energy figures are estimates `[E]`.

---

## 10. Repository structure

```text
.
├── .env
├── .gitignore
├── Dockerfile
├── docker-compose.yml
├── forest_fire_weather_model.joblib
├── model_metadata.json
├── iotprojectnotebook.ipynb
├── The extended Algerian forest fires dataset.xlsx
├── mqtt_server.py
├── mqtt_database.py
├── mqtt_database_backup.py
├── database.py
├── insert_data.py
├── show_data.py
├── show_weather.py
├── requirements.txt
├── requirements-db.txt
├── incendie.db
├── data/
│   └── incendie.db
└── Securite/
    └── E5-mqtt-rest/
        ├── README.md
        ├── docker-compose.yml
        ├── mute.json
        ├── bridge/
        │   ├── Dockerfile
        │   ├── bridge.py
        │   └── requirements.txt
        ├── mosquitto/config/
        │   ├── acl.conf
        │   ├── mosquitto.conf
        │   └── passwd
        ├── scripts/
        │   ├── demo_qos.sh
        │   ├── install_vm.sh
        │   └── test_rest.sh
        └── sketch/
            ├── diagram.json
            ├── libraries.txt
            └── sketch.ino
```

---

## 11. Use of AI tools

AI coding assistants were used to help structure scripts, draft configuration files, and review documentation. All dataset preparation, ML pipeline evaluation, FreeRTOS/TinyML integration, and broker/security setups were reviewed and adapted by Team n°08.

---

## 12. Known issues and contacts

- **Missing C header for Wokwi compilation:** `forest_fire_model_float.h` (included in [`sketch.ino`](Securite/E5-mqtt-rest/sketch/sketch.ino)) is not committed in `Securite/E5-mqtt-rest/sketch/` and must be generated with `emlearn` and placed alongside `sketch.ino` before building.
- **E5 vs. E6 alignment in `Securite/E5-mqtt-rest/sketch/`:** `sketch.ino` implements the **E6** weather/TinyML pipeline (`aiot/forest-risk/demo01/...`), whereas `diagram.json` wires an MQ-2 gas sensor (`D34`) and flame potentiometer (`D35`), and `bridge.py` expects the **E5** `m2i2a/08/#` topics.
- **Hardcoded MQTT settings in `mqtt_server.py`:** `MQTT_HOST`, `MQTT_PORT`, and `TOPIC_TELEMETRY` are currently hardcoded instead of reading `.env`, and `client_id` is fixed (`"ForestFirePythonInference"`).
- **Duplicate SQLite file at root:** Root `incendie.db` (0 bytes, referenced by legacy `database.py` and `insert_data.py`) is separate from the active [`data/incendie.db`](data/incendie.db) used by `mqtt_database.py`, `show_data.py`, and `show_weather.py`.

**Contact:** Team n°08 — M2 I2A, UMBB | Repository: https://github.com/realyams/Detection-d-incendie
