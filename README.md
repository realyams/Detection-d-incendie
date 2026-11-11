# Conception et simulation d'un système AIoT de détection précoce des incendies par Machine Learning avec alertes automatiques.
M2 I2A – Embedded Systems and IoT – UMBB 2026-2027
Team n°08: IGHIL AMEUR Asmaa Yamina, HABI Maroua, HAMDI Amira, BENJAKBOUB Hayet, BENKEMACHE Sabrina, TELDJA Hamida

## 1. What this project does
A simulated ESP32 reads 3 sensors, detects fire risk and sends alerts through Fog and Cloud. Add the Edge/Fog/Cloud diagram here.

## 2. Architecture
| Layer | What runs there | Folder |
|---|---|---|
| Edge | ESP32 (Wokwi), FreeRTOS, small model in C | `edge/` |
| Fog | Mosquitto, Python service, Random Forest | `fog/` |
| Cloud | FastAPI, SQLite, dashboard | `cloud/` |

## 3. Requirements
List what must be installed: Docker, Python version, libraries
(`requirements.txt`), Wokwi account, Arduino-ESP32 or PlatformIO.

## 4. How to run (step by step)
1. Edge: link to the Wokwi project, how to start the simulation.
2. Fog: `docker compose up` (describe what starts).
3. Cloud: command to start the API and the dashboard.
4. How to see that it works (where to look, what you should see).

## 5. Data format and MQTT topics
- The JSON message (copy the example, give units, say what `flame` 0/1 means).
- The topic list and QoS for each.
- Alert levels (NORMAL, PRE_ALERTE, ALERTE).

## 6. Dataset and models
- Where the dataset comes from (or the generator script), how many samples.
- How train/validation/test are split.
- Models used (baseline, Random Forest, small tree for the Edge).
- Where the results are (link to the notebook and the report).

## 7. Security
How to configure the broker (users, ACL or TLS). Say clearly that
passwords are NOT in the repo: provide a `.env.example` instead.

## 8. Tests to try
Normal operation, injected anomaly, network cut. How to trigger each one.

## 9. Limits
Wokwi times are indicative [I]. Energy is estimated [E]. The dataset sensors
differ from the prototype sensors. This is an academic prototype, not a certified alarm.

## 10. Repository structure
Short tree of the folders.

## 11. Use of AI tools
Short statement (the project asks for one).

## 12. Known issues and contacts
