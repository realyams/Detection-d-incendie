# E5 — Broker MQTT, topics/QoS et interface HTTP/REST
Projet AIoT de détection précoce d'incendie — équipe 08

## Architecture
```
ESP32 (Wokwi) ──MQTT──►  Mosquitto  ◄──MQTT──  Pont REST (Flask)  ◄──HTTP──  curl / dashboard
   capteurs (QoS0)       :1883 / :9001 WS       consolide l'état,
   status+LWT (QoS1)                            expose /api/v1/*, envoie les commandes
   ◄── cmd/buzzer (QoS1)
```

## 1. Installer le broker
**Docker (recommandé)** — broker + pont REST d'un coup :
```bash
docker compose up -d --build
docker compose logs -f mosquitto
```
**Directement sur la VM** : `./scripts/install_vm.sh` (Mosquitto via apt, puis lancer `bridge/bridge.py` avec `pip install -r bridge/requirements.txt`).

Ouvrir le port **1883** (et 5000 pour le REST) dans le pare-feu / groupe de sécurité de la VM.
Test : `mosquitto_sub -h <ip> -t 'm2i2a/08/#' -v`

## 2. Plan de topics
Convention : `m2i2a/<équipe>/<domaine>/<objet>` — minuscules, pas d'espaces, pas de `/` initial.

| Topic | Sens | QoS | Retain | Contenu |
|---|---|---|---|---|
| `m2i2a/08/edge/capteurs` | ESP32 → broker | **0** | non | JSON mesures toutes les 2 s (temp, hum, fumee, flamme, etat) |
| `m2i2a/08/edge/status` | ESP32 → broker | **1** | **oui** | `online` / `offline` (**Last Will** automatique si coupure) |
| `m2i2a/08/etat/courant` | pont → broker | **1** | **oui** | état consolidé : tout nouvel abonné le reçoit immédiatement |
| `m2i2a/08/alerte` | pont → broker | **1** (alerte précoce) / **2** (incendie confirmé) | non | publié seulement si état ≥ 1 |
| `m2i2a/08/cmd/buzzer` | pont → ESP32 | **1** | non | `mute` / `unmute` |

Wildcards : `m2i2a/08/#` (tout), `m2i2a/08/edge/+` (un niveau).

**Pourquoi ces QoS ?**
- *Mesures en QoS 0* : envoyées toutes les 2 s, une perte est sans gravité (la suivante arrive) et c'est le moins coûteux pour l'ESP32.
- *Statut, état, commandes en QoS 1* : on ne doit pas les perdre ; un doublon éventuel est inoffensif (valeurs idempotentes).
- *Incendie confirmé en QoS 2* : livraison exactement une fois, pour ne pas déclencher deux fois une procédure d'urgence.
- *Retained* : l'état et le statut sont des « dernières valeurs connues ».
- Limite : `PubSubClient` ne publie qu'en QoS 0 (il sait s'abonner en QoS 1). C'est pourquoi les messages QoS 1/2 sont publiés par le pont Python, et que le statut de l'ESP32 passe par le Last Will (QoS 1 déclarable à la connexion).

`./scripts/demo_qos.sh <hôte>` démontre QoS 0/1/2, retained et Last Will (captures pour le rapport).

## 3. Interface HTTP/REST (port 5000)
| Méthode | Route | Rôle |
|---|---|---|
| GET | `/health` | santé HTTP + connexion MQTT |
| GET | `/api/v1/capteurs/latest` | dernière mesure |
| GET | `/api/v1/capteurs/history?limit=50` | historique (500 max en mémoire) |
| GET | `/api/v1/etat` | état courant (0 normal, 1 alerte, 2 incendie) |
| GET | `/api/v1/status` | ESP32 `online` / `offline` |
| GET | `/api/v1/topics` | dernier message de chaque topic (avec qos, retain) |
| POST | `/api/v1/commande` | `{"action":"mute"\|"unmute"}` → `cmd/buzzer` QoS 1 |
| POST | `/api/v1/publish` | `{"topic","payload","qos","retain"}` (limité à `m2i2a/08/`) |

Codes : 200 / 202 (commande acceptée) / 400 (entrée invalide) / 401 (clé API) / 404 (pas encore de donnée).
Si `API_KEY` est définie (docker-compose), les POST exigent l'en-tête `X-API-Key`.
`./scripts/test_rest.sh http://localhost:5000 [clé]`

## 4. Côté Wokwi
Le dossier `sketch/` contient ton projet avec ces ajouts : Last Will + `online` retained, abonnement à `cmd/buzzer` (QoS 1) et commande `mute`/`unmute` du buzzer. **Non compilé ici** : à lancer dans Wokwi pour valider.

Le simulateur ne voit pas `localhost` de ta VM. Trois options pour `MQTT_BROKER` :
1. `broker.hivemq.com` (par défaut) : démarre direct, mais le broker est public, donc lance aussi le pont avec `MQTT_HOST=broker.hivemq.com` pour tester toute la chaîne.
2. L'IP publique / DNS de ta VM (port 1883 ouvert) : c'est le vrai scénario E5.
3. `host.wokwi.internal` avec la Wokwi IoT Gateway (nécessite l'offre Wokwi qui l'inclut) pour un broker sur ta machine.

Avec un broker public, change l'équipe/topic pour éviter de croiser d'autres groupes.

## 5. Sécurité (à mentionner dans le rapport)
Mode labo = anonyme. Pour le rendu : `password_file` + `acl.conf` (fournis, voir `mosquitto.conf`), clé API sur le REST, TLS (8883) si exposé sur Internet.
