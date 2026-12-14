/*
 * AIoT - Forest Fire Risk Prediction (Edge TinyML + Fog/Cloud MQTT)
 * ESP32 + DHT22 + Wind Potentiometer + Rain Button
 * FreeRTOS + Queue + Semaphore + Timer + emlearn Random Forest + MQTT
 *
 * Logique hybride Edge-Fog :
 *   1. Inférence locale immédiate sur ESP32 via forest_fire_model_flouat.h (< 1 ms)
 *      -> Fonctionne même en cas de coupure Wi-Fi / Internet (Exigence EX-R1)
 *   2. Envoi des mesures + prédiction locale par MQTT vers le serveur Fog/Cloud
 *   3. Réception de la confirmation du modèle complet (Extra Trees) par MQTT
 */

#include <Arduino.h>
#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <DHT.h>
#include "esp_timer.h"

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"
#include "freertos/timers.h"

// Modèle Random Forest (20 arbres) généré par emlearn
#include "forest_fire_model_float.h"

// =====================================
// 1. PINS
// =====================================

#define DHT_PIN       4
#define DHT_TYPE      DHT22

#define WIND_PIN      34
#define RAIN_BUTTON   14

#define LED_GREEN     25
#define LED_RED       26
#define BUZZER_PIN    27

DHT dht(DHT_PIN, DHT_TYPE);

// =====================================
// 2. WIFI AND MQTT
// =====================================

const char* WIFI_SSID = "Wokwi-GUEST";
const char* WIFI_PASS = "";

const char* MQTT_SERVER = "broker.hivemq.com";
const int   MQTT_PORT   = 1883;

const char* TOPIC_TELEMETRY  = "aiot/forest-risk/demo01/telemetry";
const char* TOPIC_PREDICTION = "aiot/forest-risk/demo01/prediction";

WiFiClient wifiClient;
PubSubClient mqtt(wifiClient);

// =====================================
// 3. SENSOR PARAMETERS
// =====================================

const float MAX_WIND_KMH    = 60.0f;
const float RAIN_PER_TIP_MM = 0.2f;
const unsigned long HOUR_MS = 3600000UL;

// 24 hourly rainfall buckets
float hourlyRain[24] = {0};
int currentHourIndex = 0;
unsigned long lastHourUpdate = 0;

// =====================================
// 4. DATA STRUCTURES
// =====================================

struct WeatherData {
  float temperature;
  float humidity;
  float windSpeed;
  float rain24h;
};

struct MqttPacket {
  WeatherData weather;
  int32_t localPrediction;     // 1 = fire, 0 = not_fire
  float localProbability;      // Probabilité classe fire [0.0 - 1.0]
  int64_t inferenceTimeUs;     // Temps d'inférence en microsecondes
};

// =====================================
// 5. FREERTOS OBJECTS
// =====================================

QueueHandle_t weatherQueue;
QueueHandle_t mqttQueue;

SemaphoreHandle_t acquisitionSemaphore;
SemaphoreHandle_t rainSemaphore;
SemaphoreHandle_t actuatorMutex;

TimerHandle_t acquisitionTimer;

// =====================================
// 6. ACTUATOR HELPER (THREAD-SAFE)
// =====================================

void setAlarmState(bool isFire, const char* source) {
  if (xSemaphoreTake(actuatorMutex, pdMS_TO_TICKS(100)) == pdTRUE) {
    if (isFire) {
      digitalWrite(LED_GREEN, LOW);
      digitalWrite(LED_RED, HIGH);
      tone(BUZZER_PIN, 2000);
      Serial.printf("[%s] ALERTE : FIRE DETECTE !\n", source);
    } else {
      digitalWrite(LED_RED, LOW);
      digitalWrite(LED_GREEN, HIGH);
      noTone(BUZZER_PIN);
      Serial.printf("[%s] ETAT NORMAL : NOT FIRE\n", source);
    }
    xSemaphoreGive(actuatorMutex);
  }
}

// =====================================
// 7. ISR - RAIN BUTTON
// =====================================

volatile unsigned long lastRainPulseUs = 0;

void IRAM_ATTR rainButtonISR() {
  unsigned long now = micros();

  // Debouncing: 200 ms
  if (now - lastRainPulseUs > 200000) {
    lastRainPulseUs = now;

    BaseType_t higherPriorityTaskWoken = pdFALSE;
    xSemaphoreGiveFromISR(rainSemaphore, &higherPriorityTaskWoken);

    if (higherPriorityTaskWoken) {
      portYIELD_FROM_ISR();
    }
  }
}

// =====================================
// 8. SOFTWARE TIMER CALLBACK
// =====================================

void acquisitionTimerCallback(TimerHandle_t timer) {
  xSemaphoreGive(acquisitionSemaphore);
}

// =====================================
// 9. RAINFALL CALCULATION
// =====================================

void updateRainfall() {
  unsigned long now = millis();

  while (now - lastHourUpdate >= HOUR_MS) {
    lastHourUpdate += HOUR_MS;
    currentHourIndex = (currentHourIndex + 1) % 24;
    hourlyRain[currentHourIndex] = 0.0f;
  }

  // Consume all recorded rain pulses
  while (xSemaphoreTake(rainSemaphore, 0) == pdTRUE) {
    hourlyRain[currentHourIndex] += RAIN_PER_TIP_MM;
  }
}

float getRainfall24h() {
  float total = 0.0f;
  for (int i = 0; i < 24; i++) {
    total += hourlyRain[i];
  }
  return total;
}

// =====================================
// 10. WIFI & MQTT CONNECTION
// =====================================

void connectWiFi() {
  if (WiFi.status() == WL_CONNECTED) {
    return;
  }

  Serial.println("Connecting to WiFi...");
  WiFi.begin(WIFI_SSID, WIFI_PASS, 6);

  int attempts = 0;
  while (WiFi.status() != WL_CONNECTED && attempts < 20) {
    vTaskDelay(pdMS_TO_TICKS(500));
    Serial.print(".");
    attempts++;
  }

  if (WiFi.status() == WL_CONNECTED) {
    Serial.println("\nWiFi connected!");
    Serial.println(WiFi.localIP());
  } else {
    Serial.println("\nWiFi connection timeout (offline mode active).");
  }
}

void mqttCallback(char* topic, byte* payload, unsigned int length) {
  StaticJsonDocument<256> doc;
  DeserializationError error = deserializeJson(doc, payload, length);

  if (error) {
    Serial.println("Invalid MQTT JSON received");
    return;
  }

  const char* prediction = doc["prediction"] | "";
  float probability = doc["risk_probability"] | -1.0f;
  const char* modelName = doc["model"] | "Cloud";

  Serial.println("\n--- FOG/CLOUD CONFIRMATION ---");
  Serial.printf("Model: %s | Class: %s | Probability: %.4f\n",
                modelName, prediction, probability);

  if (strcmp(prediction, "fire") == 0) {
    setAlarmState(true, "FOG-AI");
  } else if (strcmp(prediction, "not_fire") == 0) {
    setAlarmState(false, "FOG-AI");
  }
}

void reconnectMQTT() {
  if (WiFi.status() != WL_CONNECTED) {
    return;
  }

  if (!mqtt.connected()) {
    Serial.println("Connecting to MQTT...");
    String clientID = "ForestESP32-" + String((uint32_t)ESP.getEfuseMac(), HEX);

    if (mqtt.connect(clientID.c_str())) {
      Serial.println("MQTT connected!");
      mqtt.subscribe(TOPIC_PREDICTION);
    } else {
      Serial.print("MQTT error: ");
      Serial.println(mqtt.state());
      vTaskDelay(pdMS_TO_TICKS(2000));
    }
  }
}

// =====================================
// 11. TASK 1 - ACQUISITION (CORE 1)
// =====================================

void taskAcquisition(void* parameter) {
  WeatherData data;

  while (true) {
    if (xSemaphoreTake(acquisitionSemaphore, portMAX_DELAY) == pdTRUE) {
      updateRainfall();

      float temperature = dht.readTemperature();
      float humidity = dht.readHumidity();

      if (isnan(temperature) || isnan(humidity)) {
        Serial.println("DHT22 reading error");
        continue;
      }

      int windADC = analogRead(WIND_PIN);
      float windSpeed = (windADC / 4095.0f) * MAX_WIND_KMH;

      data.temperature = temperature;
      data.humidity    = humidity;
      data.windSpeed   = windSpeed;
      data.rain24h     = getRainfall24h();

      Serial.println("\n--- WEATHER ACQUISITION ---");
      Serial.printf("Temperature: %.2f C\n", data.temperature);
      Serial.printf("Humidity:    %.2f %%\n", data.humidity);
      Serial.printf("Wind:        %.2f km/h\n", data.windSpeed);
      Serial.printf("Rain 24h:    %.2f mm\n", data.rain24h);

      xQueueSend(weatherQueue, &data, portMAX_DELAY);
    }
  }
}

// =====================================
// 12. TASK 2 - EDGE TINYML INFERENCE (CORE 1)
// =====================================

void taskInference(void* parameter) {
  WeatherData received;
  MqttPacket packet;

  while (true) {
    if (xQueueReceive(weatherQueue, &received, portMAX_DELAY) == pdTRUE) {
      // Validation des plages physiques
      if (received.humidity < 0.0f || received.humidity > 100.0f ||
          received.windSpeed < 0.0f || received.rain24h < 0.0f) {
        Serial.println("Invalid weather data");
        continue;
      }

      // Ordre exact des features du modèle emlearn :
      // [0] temperature, [1] humidity (rh), [2] windSpeed (ws), [3] rain24h (rain)
      float features[4] = {
        received.temperature,
        received.humidity,
        received.windSpeed,
        received.rain24h
      };

      float probas[2] = {0.0f, 0.0f};

      // Mesure du temps d'inférence embarquée
      int64_t tStart = esp_timer_get_time();
      int32_t predClass = forest_fire_predict(features, 4);
      forest_fire_predict_proba(features, 4, probas, 2);
      int64_t tEnd = esp_timer_get_time();

      int64_t inferenceUs = tEnd - tStart;
      float fireProb = probas[1];

      Serial.println("--- EDGE TINYML INFERENCE ---");
      Serial.printf("Local Class: %s (code=%d) | Prob(fire): %.2f | Time: %lld us\n",
                    (predClass == 1 ? "FIRE" : "NOT_FIRE"),
                    predClass, fireProb, inferenceUs);

      // Action immédiate locale (indépendante du réseau)
      setAlarmState(predClass == 1, "EDGE-ML");

      // Préparation du paquet MQTT pour la couche Fog/Cloud
      packet.weather          = received;
      packet.localPrediction  = predClass;
      packet.localProbability = fireProb;
      packet.inferenceTimeUs  = inferenceUs;

      // Si la file MQTT est pleine (ex: coupure réseau), on ne bloque pas l'Edge
      if (xQueueSend(mqttQueue, &packet, 0) != pdTRUE) {
        Serial.println("MQTT queue full (offline), oldest packet dropped.");
      }
    }
  }
}

// =====================================
// 13. TASK 3 - MQTT COMMUNICATION (CORE 0)
// =====================================

void taskCommunication(void* parameter) {
  MqttPacket packet;

  while (true) {
    connectWiFi();

    if (WiFi.status() == WL_CONNECTED) {
      if (!mqtt.connected()) {
        reconnectMQTT();
      }
      mqtt.loop();
    }

    if (xQueueReceive(mqttQueue, &packet, pdMS_TO_TICKS(100)) == pdTRUE) {
      if (mqtt.connected()) {
        StaticJsonDocument<256> doc;

        // Champs attendus par mqtt_server.py et mqtt_database.py
        doc["temperature"] = roundf(packet.weather.temperature * 100.0f) / 100.0f;
        doc["humidity"]    = roundf(packet.weather.humidity * 100.0f) / 100.0f;
        doc["wind_speed"]  = roundf(packet.weather.windSpeed * 100.0f) / 100.0f;
        doc["rain"]        = roundf(packet.weather.rain24h * 100.0f) / 100.0f;

        // Métadonnées Edge supplémentaires
        doc["edge_prediction"]  = (packet.localPrediction == 1) ? "fire" : "not_fire";
        doc["edge_probability"] = roundf(packet.localProbability * 100.0f) / 100.0f;
        doc["inference_us"]     = packet.inferenceTimeUs;

        char payload[256];
        size_t size = serializeJson(doc, payload);

        bool sent = mqtt.publish(TOPIC_TELEMETRY, payload, size);

        if (sent) {
          Serial.println("Telemetry + Edge ML sent to Fog/Cloud:");
          Serial.println(payload);
        } else {
          Serial.println("MQTT publish failed");
        }
      } else {
        Serial.println("Offline: telemetry not published (local alarm active).");
      }
    }

    vTaskDelay(pdMS_TO_TICKS(10));
  }
}

// =====================================
// 14. SETUP
// =====================================

void setup() {
  Serial.begin(115200);

  pinMode(LED_GREEN, OUTPUT);
  pinMode(LED_RED, OUTPUT);
  pinMode(BUZZER_PIN, OUTPUT);
  pinMode(RAIN_BUTTON, INPUT_PULLUP);
  pinMode(WIND_PIN, INPUT);

  digitalWrite(LED_GREEN, LOW);
  digitalWrite(LED_RED, LOW);

  dht.begin();
  analogReadResolution(12);
  lastHourUpdate = millis();

  Serial.println("\n=== AIoT FOREST FIRE RISK SYSTEM (EDGE + FOG) ===");

  weatherQueue         = xQueueCreate(5, sizeof(WeatherData));
  mqttQueue            = xQueueCreate(5, sizeof(MqttPacket));
  acquisitionSemaphore = xSemaphoreCreateBinary();
  rainSemaphore        = xSemaphoreCreateCounting(100, 0);
  actuatorMutex        = xSemaphoreCreateMutex();

  acquisitionTimer = xTimerCreate(
    "WeatherTimer",
    pdMS_TO_TICKS(5000),
    pdTRUE,
    NULL,
    acquisitionTimerCallback
  );

  if (!weatherQueue || !mqttQueue || !acquisitionSemaphore ||
      !rainSemaphore || !actuatorMutex || !acquisitionTimer) {
    Serial.println("FreeRTOS object creation failed!");
    while (true) {
      vTaskDelay(pdMS_TO_TICKS(1000));
    }
  }

  attachInterrupt(digitalPinToInterrupt(RAIN_BUTTON), rainButtonISR, FALLING);

  mqtt.setServer(MQTT_SERVER, MQTT_PORT);
  mqtt.setBufferSize(512);
  mqtt.setCallback(mqttCallback);

  xTaskCreatePinnedToCore(taskAcquisition,   "Acquisition",   4096, NULL, 3, NULL, 1);
  xTaskCreatePinnedToCore(taskInference,     "Inference",     4096, NULL, 2, NULL, 1);
  xTaskCreatePinnedToCore(taskCommunication, "Communication", 6144, NULL, 1, NULL, 0);

  xTimerStart(acquisitionTimer, 0);
  Serial.println("FreeRTOS + TinyML started!");
}

// =====================================
// 15. LOOP
// =====================================

void loop() {
  vTaskDelay(pdMS_TO_TICKS(1000));
}