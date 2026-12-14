"""
Pont HTTP/REST <-> MQTT  -  Projet AIoT detection precoce d'incendie (equipe 08)

- S'abonne a  m2i2a/<EQUIPE>/#  (QoS 1) et garde en memoire le dernier message
  de chaque topic + un historique des mesures.
- Consolide l'etat : publie  <base>/etat/courant (QoS 1, retained) a chaque mesure
  et <base>/alerte (QoS 1 pour ALERTE, QoS 2 pour INCENDIE) quand etat >= 1.
- Expose le tout en REST (JSON) et permet d'envoyer des commandes vers l'ESP32.

Variables d'environnement : MQTT_HOST, MQTT_PORT, EQUIPE, API_KEY (optionnel), HTTP_PORT
"""
import json
import os
import threading
import time
from collections import deque

import paho.mqtt.client as mqtt
from flask import Flask, jsonify, request

MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
EQUIPE = os.getenv("EQUIPE", "08")
API_KEY = os.getenv("API_KEY", "")
HTTP_PORT = int(os.getenv("HTTP_PORT", "5000"))

BASE = f"m2i2a/{EQUIPE}"
T_CAPTEURS = f"{BASE}/edge/capteurs"
T_STATUS = f"{BASE}/edge/status"
T_CMD = f"{BASE}/cmd/buzzer"
T_ETAT = f"{BASE}/etat/courant"
T_ALERTE = f"{BASE}/alerte"
OWN_TOPICS = {T_ETAT, T_ALERTE}          # publies par le pont lui-meme

NOMS_ETAT = {0: "NORMAL", 1: "ALERTE PRECOCE", 2: "INCENDIE CONFIRME"}

lock = threading.Lock()
topics = {}                               # topic -> {payload, qos, retain, ts}
history = deque(maxlen=500)               # dernieres mesures (dict JSON)
mqtt_connected = False

app = Flask(__name__)
client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                     client_id=f"rest-bridge-{EQUIPE}-{os.getpid()}")

MQTT_USER = os.getenv("MQTT_USER", "bridge")
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD", "")

client.username_pw_set(MQTT_USER, MQTT_PASSWORD)


# ------------------------------------------------------------------ MQTT
def on_connect(c, userdata, flags, reason_code, properties):
    global mqtt_connected
    mqtt_connected = (not reason_code.is_failure)
    print(f"[MQTT] connecte a {MQTT_HOST}:{MQTT_PORT} -> {reason_code}", flush=True)
    c.subscribe(f"{BASE}/#", qos=1)       # reabonnement a chaque (re)connexion


def on_disconnect(c, userdata, flags, reason_code, properties):
    global mqtt_connected
    mqtt_connected = False
    print(f"[MQTT] deconnecte ({reason_code}), reconnexion automatique", flush=True)


def on_message(c, userdata, msg):
    try:
        payload = msg.payload.decode("utf-8", errors="replace")
    except Exception:
        payload = repr(msg.payload)

    with lock:
        topics[msg.topic] = {
            "payload": payload, "qos": msg.qos,
            "retain": bool(msg.retain), "ts": time.time(),
        }

    if msg.topic != T_CAPTEURS:
        return

    try:
        data = json.loads(payload)
    except json.JSONDecodeError:
        print(f"[WARN] JSON invalide sur {msg.topic}: {payload[:80]}", flush=True)
        return

    data["recu_ts"] = time.time()
    with lock:
        history.append(data)

    etat = int(data.get("etat", 0))
    consolide = {
        "etat": etat,
        "nom_etat": NOMS_ETAT.get(etat, "INCONNU"),
        "temp": data.get("temp"), "fumee": data.get("fumee"),
        "flamme": data.get("flamme"), "ts": data["recu_ts"],
    }
    # etat courant : retained => tout nouvel abonne le recoit immediatement
    c.publish(T_ETAT, json.dumps(consolide), qos=1, retain=True)
    if etat >= 1:
        # QoS 2 uniquement pour l'incendie confirme (livraison exactement une fois)
        c.publish(T_ALERTE, json.dumps(consolide), qos=2 if etat == 2 else 1)


client.on_connect = on_connect
client.on_disconnect = on_disconnect
client.on_message = on_message
client.reconnect_delay_set(min_delay=1, max_delay=30)
client.connect_async(MQTT_HOST, MQTT_PORT, keepalive=30)
client.loop_start()


# ------------------------------------------------------------------ REST
def check_key():
    """Si API_KEY est definie, les routes POST exigent l'en-tete X-API-Key."""
    if API_KEY and request.headers.get("X-API-Key") != API_KEY:
        return jsonify(error="cle API invalide"), 401
    return None


def parse_json(payload):
    try:
        return json.loads(payload)
    except (json.JSONDecodeError, TypeError):
        return payload


@app.get("/health")
def health():
    return jsonify(http="ok", mqtt="connected" if mqtt_connected else "disconnected",
                   broker=f"{MQTT_HOST}:{MQTT_PORT}", base_topic=BASE)


@app.get("/api/v1/capteurs/latest")
def latest():
    with lock:
        if not history:
            return jsonify(error="aucune mesure recue"), 404
        return jsonify(history[-1])


@app.get("/api/v1/capteurs/history")
def get_history():
    try:
        limit = max(1, min(int(request.args.get("limit", 50)), 500))
    except ValueError:
        return jsonify(error="limit doit etre un entier"), 400
    with lock:
        items = list(history)[-limit:]
    return jsonify(count=len(items), items=items)


@app.get("/api/v1/etat")
def etat():
    with lock:
        t = topics.get(T_ETAT)
    if not t:
        return jsonify(error="etat inconnu"), 404
    return jsonify(parse_json(t["payload"]))


@app.get("/api/v1/status")
def status():
    """Etat de connexion de l'ESP32 (Last Will & Testament, retained)."""
    with lock:
        t = topics.get(T_STATUS)
    return jsonify(esp32=t["payload"] if t else "inconnu")


@app.get("/api/v1/topics")
def all_topics():
    with lock:
        snap = {k: {**v, "payload": parse_json(v["payload"])} for k, v in topics.items()}
    return jsonify(snap)


@app.post("/api/v1/commande")
def commande():
    """Corps : {"action": "mute" | "unmute"}  -> publie sur cmd/buzzer en QoS 1."""
    err = check_key()
    if err:
        return err
    body = request.get_json(silent=True) or {}
    action = body.get("action")
    if action not in ("mute", "unmute"):
        return jsonify(error='action doit valoir "mute" ou "unmute"'), 400
    info = client.publish(T_CMD, action, qos=1, retain=False)
    return jsonify(ok=True, topic=T_CMD, action=action, mid=info.mid), 202


@app.post("/api/v1/publish")
def publish():
    """Publication libre (debug) limitee au prefixe de l'equipe."""
    err = check_key()
    if err:
        return err
    b = request.get_json(silent=True) or {}
    topic, payload = b.get("topic", ""), b.get("payload", "")
    qos = int(b.get("qos", 0))
    if not topic.startswith(BASE + "/"):
        return jsonify(error=f"topic doit commencer par {BASE}/"), 400
    if qos not in (0, 1, 2):
        return jsonify(error="qos doit valoir 0, 1 ou 2"), 400
    if not isinstance(payload, str):
        payload = json.dumps(payload)
    info = client.publish(topic, payload, qos=qos, retain=bool(b.get("retain", False)))
    return jsonify(ok=True, mid=info.mid), 202


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=HTTP_PORT, threaded=True)
