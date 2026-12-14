
import os
import json
import sqlite3
import paho.mqtt.client as mqtt

BROKER = os.getenv("MQTT_HOST", "broker.hivemq.com")
PORT = int(os.getenv("MQTT_PORT", "1883"))
TOPIC = os.getenv("MQTT_TOPIC", "m2i2a/08/edge/capteurs")
DATABASE = "/app/data/incendie.db"


def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code == 0:
        print("Connexion au broker MQTT réussie !")
        client.subscribe(TOPIC)
        print("Abonné au topic :", TOPIC)
    else:
        print("Erreur de connexion :", reason_code)


def on_message(client, userdata, msg):
    try:
        # Récupérer le message JSON
        data = json.loads(msg.payload.decode("utf-8"))

        print("\nNouvelle donnée reçue :")
        print(data)

        # Enregistrer dans SQLite
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO capteurs
            (equipe, temperature, humidite, fumee,
             flamme, etat, nom_etat, uptime_ms)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            data["equipe"],
            data["temp"],
            data["hum"],
            data["fumee"],
            data["flamme"],
            data["etat"],
            data["nom_etat"],
            data["uptime_ms"]
        ))

        conn.commit()
        conn.close()

        print("Donnée enregistrée dans SQLite !")

    except Exception as e:
        print("Erreur :", e)


# Création du client MQTT
client = mqtt.Client(
    callback_api_version=mqtt.CallbackAPIVersion.VERSION2
)

client.on_connect = on_connect
client.on_message = on_message

# Connexion au broker
print("Connexion au broker MQTT...")
client.connect(BROKER, PORT, 60)

# Attendre et recevoir les messages
client.loop_forever()
