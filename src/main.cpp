#include <Arduino.h>
#include <WiFi.h>
#include <PubSubClient.h>
#include <Adafruit_NeoPixel.h>
#include <ArduinoJson.h>
#include <Update.h>
#include <esp_partition.h>
#include <esp_ota_ops.h>

#include "credential.h"
#include "global.h"
#include "mainserver.h"

#include "sensor_monitor.h"
#include "tinyml2.h"
#include "pump_control.h"

#define NEO_PIN 45
#define LED_COUNT 1 

#define LED_AI_R     18
#define LED_AI_B     17
#define LED_SOIL_G   10
#define LED_TEMP_R   9
#define LED_HUM_B    8

// OTA
bool ota_started = false;
size_t ota_expected_size = 0;
size_t ota_received_size = 0;
unsigned long ota_chunk_index = 0;
unsigned long ota_last_ms = 0;
const char* FIRMWARE_VERSION = "1.0.2";

WiFiClient espClient;
PubSubClient client(espClient);

bool pumpAutoMode = false;
bool pumpState = false;
QueueHandle_t webCmdQueue;
volatile bool mqttReady = false;
bool tinymlInit = false;
unsigned long mqtt_message_id = 0;//db

// Thu tu: [AI, SOIL, TEMP, HUM]
bool alarm_status[4] = {false, false, false, false};
SemaphoreHandle_t alarmMutex;

void check_ota_partitions() {
    Serial.println("\n===== OTA PARTITION CHECK =====");

    const esp_partition_t* running =
        esp_ota_get_running_partition();

    if (running) {
        Serial.printf(
            "Running partition: %s\n",
            running->label
        );

        Serial.printf(
            "Running size: %u bytes\n",
            (unsigned int)running->size
        );
    }

    Serial.println("\nAvailable app partitions:");

    esp_partition_iterator_t iterator =
        esp_partition_find(
            ESP_PARTITION_TYPE_APP,
            ESP_PARTITION_SUBTYPE_ANY,
            nullptr
        );

    while (iterator != nullptr) {
        const esp_partition_t* part =
            esp_partition_get(iterator);

        Serial.printf(
            "Name: %s | Size: %u bytes | Address: 0x%X\n",
            part->label,
            (unsigned int)part->size,
            (unsigned int)part->address
        );

        iterator = esp_partition_next(iterator);
    }

    Serial.println("===== END CHECK =====");
}

void publish_ota_ack(const char* status, const char* message = "") {
    JsonDocument doc;

    doc["status"] = status;
    doc["message"] = message;
    doc["chunk_index"] = ota_chunk_index;
    doc["received_size"] = ota_received_size;

    char payload[256];
    serializeJson(doc, payload, sizeof(payload));

    client.publish("plant/ota/ack", payload);
}

void neo_blinky(void *pvParameters) {
    Adafruit_NeoPixel strip(LED_COUNT, NEO_PIN, NEO_GRB + NEO_KHZ800);

    strip.begin();
    strip.setBrightness(50);
    strip.clear();
    strip.show();

    uint32_t colors[4] = {
        strip.Color(128, 0, 128), // AI: Tim
        strip.Color(255, 255, 0), // SOIL: Vang
        strip.Color(255, 0, 0),   // TEMP: Do
        strip.Color(0, 0, 255)    // HUM: Xanh duong
    };

    int current = -1;

    while (1) {
        bool active[4];

        // Doc trang thai Alarm an toan
        xSemaphoreTake(alarmMutex, portMAX_DELAY);
        memcpy(active, alarm_status, sizeof(active));
        xSemaphoreGive(alarmMutex);

        bool found = false;

        // Tim Alarm ACTIVE tiep theo
        for (int i = 1; i <= 4; i++) {
            int index = (current + i) % 4;

            if (active[index]) {
                current = index;
                found = true;
                break;
            }
        }

        if (found) {
            strip.setPixelColor(0, colors[current]);
            strip.show();

            vTaskDelay(pdMS_TO_TICKS(200));

            strip.clear();
            strip.show();

            vTaskDelay(pdMS_TO_TICKS(1000));
        } else {
            current = -1;
            strip.clear();
            strip.show();

            vTaskDelay(pdMS_TO_TICKS(100));
        }
    }
}

void alarm_rgb_task(void *pvParameters) {
    pinMode(LED_AI_R, OUTPUT);
    pinMode(LED_AI_B, OUTPUT);
    pinMode(LED_SOIL_G, OUTPUT);
    pinMode(LED_TEMP_R, OUTPUT);
    pinMode(LED_HUM_B, OUTPUT);

    digitalWrite(LED_AI_R, LOW);
    digitalWrite(LED_AI_B, LOW);
    digitalWrite(LED_SOIL_G, LOW);
    digitalWrite(LED_TEMP_R, LOW);
    digitalWrite(LED_HUM_B, LOW);

    bool active[4];
    while (1) {
        xSemaphoreTake(alarmMutex, portMAX_DELAY);
        memcpy(active, alarm_status, sizeof(active));
        xSemaphoreGive(alarmMutex);

        // AI: Tim (Do + Xanh duong)
        digitalWrite(LED_AI_R, active[0] ? HIGH : LOW);
        digitalWrite(LED_AI_B, active[0] ? HIGH : LOW);

        // SOIL: Xanh la
        digitalWrite(LED_SOIL_G, active[1] ? HIGH : LOW);

        // TEMP: Do
        digitalWrite(LED_TEMP_R, active[2] ? HIGH : LOW);

        // HUM: Xanh duong
        digitalWrite(LED_HUM_B, active[3] ? HIGH : LOW);

        vTaskDelay(pdMS_TO_TICKS(100));
    }
}

void publish_sensor_data()
{
    char payload[512];

    unsigned long message_id = ++mqtt_message_id;
    unsigned long timestamp = millis();

    int len = snprintf(
        payload,
        sizeof(payload),
        "{"
        "\"temperature\":%.2f,"
        "\"humidity\":%.2f,"
        "\"soil_raw\":%d,"
        "\"soil_percent\":%.2f,"
        "\"predicted_temperature\":%.2f,"
        "\"predicted_humidity\":%.2f,"
        "\"predicted_soil_raw\":%.2f,"
        "\"predicted_soil_percent\":%.2f,"
        "\"prediction_ready\":%s,"
        "\"message_id\":%lu,"
        "\"timestamp\":%lu"
        "}",
        glob_temperature,
        glob_humidity,
        glob_soil_raw,
        glob_soil_percent,
        glob_predicted_temperature,
        glob_predicted_humidity,
        glob_predicted_soil_raw,
        glob_predicted_soil_percent,
        glob_prediction_ready ? "true" : "false",
        message_id,
        timestamp
    );

    client.publish("plant/sensor", payload);
}

void publish_pump_ack(const char* requestId, bool success, bool pump) {
    JsonDocument doc;

    doc["request_id"] = requestId;
    doc["success"] = success;
    doc["pump"] = pump;

    char payload[256];
    serializeJson(doc, payload, sizeof(payload));

    if (client.publish("plant/pump/ack", payload)) {
        Serial.println("[MQTT] Pump ACK sent:");
        Serial.println(payload);
    } else Serial.println("[MQTT] Pump ACK failed");
}

void callback(char* topic, byte* payload, unsigned int length) {
    Serial.print("MQTT topic: ");
    Serial.println(topic);

    if (strcmp(topic, "plant/ota/start") == 0) {
        JsonDocument doc;
        DeserializationError error = deserializeJson(doc, payload, length);
        if (error) {
            publish_ota_ack("ERROR", "Invalid OTA JSON");
            return;
        }
        size_t firmware_size = doc["size"] | 0;
        if (firmware_size == 0) {
            publish_ota_ack("ERROR", "Invalid firmware size");
            return;
        }
        if (ota_started) {
            Update.abort();
            ota_started = false;
        }
        if (!Update.begin(firmware_size, U_FLASH)) {
            publish_ota_ack("ERROR", "Update.begin failed");
            return;
        }
        const char* md5 = doc["md5"] | "";
        if (!Update.setMD5(md5)) {
            Update.abort();
            publish_ota_ack("ERROR", "Invalid MD5");
            return;
        }
        pump_set1(false);
        pumpState = false;
        ota_last_ms = millis();
        ota_expected_size = firmware_size;
        ota_received_size = 0;
        ota_chunk_index = 0;
        ota_started = true;

        Serial.println("[OTA] Started");
        publish_ota_ack("STARTED", "Ready to receive firmware");
        return;
    } else if (strcmp(topic, "plant/ota/chunk") == 0) {
        if (!ota_started) {
            publish_ota_ack("ERROR", "OTA not started");
            return;
        }
        size_t written = Update.write(payload, length);
        if (written != length) {
            Update.abort();
            ota_started = false;
            publish_ota_ack("ERROR", "Firmware write failed");
            return;
        }
        ota_last_ms = millis();
        ota_received_size += written;
        ota_chunk_index++;
        publish_ota_ack("CHUNK_OK", "Chunk received");
        return;
    } else if (strcmp(topic, "plant/ota/end") == 0) {
        if (!ota_started) {
            publish_ota_ack("ERROR", "OTA not started");
            return;
        }
        if (ota_received_size != ota_expected_size) {
            Update.abort();
            ota_started = false;
            publish_ota_ack("ERROR", "Firmware size mismatch");
            return;
        }
        if (!Update.end(true)) {
            ota_started = false;
            publish_ota_ack("ERROR", "Update.end failed");
            return;
        }
        ota_started = false;
        Serial.println("[OTA] Update successful!");
        publish_ota_ack("UPDATED", "Firmware installed");
        delay(1000);
        ESP.restart();
        return;
    } else if (strcmp(topic, "plant/pump/cmd") == 0) {
        JsonDocument doc;
        DeserializationError error = deserializeJson(doc, payload, length);

        if (error) {
            Serial.print("[MQTT] Pump JSON error: ");
            Serial.println(error.c_str());
            publish_pump_ack("", false, pumpState);
            return;
        }

        if (!doc["pump"].is<bool>()) {
            Serial.println("[MQTT] Invalid pump command");
            publish_pump_ack("", false, pumpState);
            return;
        }

        bool pump = doc["pump"].as<bool>();
        pump_set1(pump);
        pumpState = pump;
        const char* requestId = doc["request_id"] | "";
        if (ota_started) {
            publish_pump_ack(requestId, false, pumpState);
            return;
        }
        publish_pump_ack(requestId, true, pumpState);

        Serial.printf("[MQTT] Pump command executed: %s\n", pumpState ? "ON" : "OFF");

    } else if (strcmp(topic, "plant/pump/mode/status") == 0) {
        JsonDocument doc;

        DeserializationError error =
            deserializeJson(doc, payload, length);

        if (error) {
            Serial.printf(
                "[MQTT] Mode status JSON error: %s\n",
                error.c_str()
            );
            return;
        }

        const char* mode = doc["mode"] | "";

        if (strcmp(mode, "AUTO") == 0) {
            pumpAutoMode = true;
        }
        else if (strcmp(mode, "MANUAL") == 0) {
            pumpAutoMode = false;
        }
        else {
            Serial.printf("[MQTT] Invalid mode status: %s\n", mode);
            return;
        }

        Serial.printf(
            "[MQTT RX] Mode confirmed by Gateway: %s\n",
            pumpAutoMode ? "AUTO" : "MANUAL"
        );
    
    
    } else if (String(topic) == "plant/alarm/status") {
        JsonDocument doc;
        DeserializationError error = deserializeJson(doc, payload, length);

        if (error) {
            Serial.print("[MQTT] JSON error: ");
            Serial.println(error.c_str());
            return;
        }

        if (!doc.is<JsonArray>() || doc.size() < 4) {
            Serial.println("[MQTT] Invalid alarm array");
            return;
        }

        if (alarmMutex != NULL &&
            xSemaphoreTake(alarmMutex, pdMS_TO_TICKS(100)) == pdTRUE) {
            for (int i = 0; i < 4; i++) {
                alarm_status[i] = doc[i].as<bool>();
            }
            xSemaphoreGive(alarmMutex);
        }
    }
}

bool reconnectMQTT(){
    if (client.connect("YOLOUNO")){
        Serial.println("[MQTT] Connected!");
        client.subscribe("plant/ota/start");
        client.subscribe("plant/ota/chunk");
        client.subscribe("plant/ota/end");
        client.subscribe("plant/pump/cmd");
        client.subscribe("plant/pump/mode/status");
        client.subscribe("plant/alarm/status");
        return true;
    } 
    Serial.printf("[MQTT] Connection failed");
    return false;
}

void mqtt_task(void *pvParameters) {
    unsigned long lastReconnect = 0;
    unsigned long lastPublish = 0;
    const unsigned long reconnectInterval = 5000;
    const unsigned long publishInterval = 5000;
    while (true) {
        if (ota_started && millis() - ota_last_ms > 30000) {
            Update.abort();
            ota_started = false;
            Serial.println("[OTA] Timeout");
        }
        mqttReady = WiFi.status() == WL_CONNECTED && client.connected();
        unsigned long now = millis();
        if (WiFi.status() != WL_CONNECTED) {
            isWifiConnected = false;
            vTaskDelay(pdMS_TO_TICKS(100));
            continue;
        }
        isWifiConnected = true;
        if (!client.connected()) {
            if (now - lastReconnect >= reconnectInterval) {
                lastReconnect = now;
                reconnectMQTT();
            }
            vTaskDelay(pdMS_TO_TICKS(50));
            continue;
        }
        client.loop();
        WebCmd cmd;
        while (xQueueReceive(webCmdQueue, &cmd, 0) == pdTRUE) {
            client.publish(cmd.topic, cmd.payload);
        }
        if (now - lastPublish >= publishInterval) {
            lastPublish = now;
            publish_sensor_data();
        }
        vTaskDelay(pdMS_TO_TICKS(10));
    }
}

void setup() {
  Serial.begin(115200);
  delay(2000);

  check_ota_partitions();
  lcd_init();
  pump_init();

  Serial.println("Initializing TinyML...");
  tinymlInit = tinyml_begin();
  if (tinymlInit) Serial.println("TinyML initialized successfully!");
  else Serial.println("ERROR: TinyML initialization failed!");

  alarmMutex = xSemaphoreCreateMutex();
  xBinarySemaphoreInternet = xSemaphoreCreateBinary();

  Serial.println("");
  Serial.println("WiFi connected");
  client.setBufferSize(2048);
  client.setServer(MQTT_SERVER, 1883);
  client.setCallback(callback);

  client.setSocketTimeout(2);
  client.setKeepAlive(15);

  WiFi.setSleep(false);
  Serial.printf("WiFi connected: %s\n", WiFi.status() == WL_CONNECTED ? "YES" : "NO");
  Serial.print("ESP32 IP: ");
  Serial.println(WiFi.localIP());

  webCmdQueue = xQueueCreate(5, sizeof(WebCmd));

  xTaskCreate(neo_blinky, "NEO Control", 2048, NULL, 2, NULL);
  xTaskCreate(alarm_rgb_task, "Alarm RGB", 2048, NULL, 2, NULL);
  xTaskCreate(temp_humi_soil_monitor, "TEMP and HUMI", 4096, NULL, 2, NULL);
  xTaskCreate(main_server_task, "Main Server", 8192, NULL, 3, NULL);
  xTaskCreate(mqtt_task, "MQTT Task", 8192, NULL, 2, NULL);
}

void loop() {
    vTaskDelay(pdMS_TO_TICKS(1000));
}