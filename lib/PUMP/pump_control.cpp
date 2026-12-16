#include "pump_control.h"

#define PUMP_CH1_PIN 10  // D4
#define PUMP_CH2_PIN 9   // D3

// Thời gian tưới: 5 giây
#define PUMP_DURATION 5000UL

#define PUMP_ON_LEVEL  HIGH
#define PUMP_OFF_LEVEL LOW

static bool pumpState[2] = {false, false};
static unsigned long pumpStartTime[2] = {0, 0};

static const uint8_t pumpPins[2] = {PUMP_CH1_PIN, PUMP_CH2_PIN};

void pump_init() {
    pinMode(PUMP_CH1_PIN, OUTPUT);
    pinMode(PUMP_CH2_PIN, OUTPUT);
    digitalWrite(PUMP_CH1_PIN, PUMP_OFF_LEVEL);
    digitalWrite(PUMP_CH2_PIN, PUMP_OFF_LEVEL);

    pumpState[0] = false;
    pumpState[1] = false;

    Serial.println("[PUMP] 2-channel module initialized");
    Serial.println("[PUMP] CH1 OFF");
    Serial.println("[PUMP] CH2 OFF");
}

// Điều khiển một kênh
void pump_set_channel(uint8_t channel, bool state) {
    if (channel < 1 || channel > 2) {
        Serial.println("[PUMP] Invalid channel");
        return;
    }
    uint8_t index = channel - 1;
    if (state) {
        if (!pumpState[index]) {
            digitalWrite(pumpPins[index], PUMP_ON_LEVEL);
            pumpState[index] = true;
            pumpStartTime[index] = millis();
            Serial.printf("[PUMP] CH%d ON\n", channel);
        }
    } else {
        digitalWrite(pumpPins[index], PUMP_OFF_LEVEL);
        pumpState[index] = false;
        Serial.printf("[PUMP] CH%d OFF\n", channel);
    }
}

// Điều khiển máy bơm chính
void pump_set1(bool state) {
    pump_set_channel(1, state);
}

// Đọc trạng thái máy bơm chính
bool pump_get_state() {
    return pumpState[0];
}

// Đọc trạng thái từng kênh
bool pump_get_channel_state(uint8_t channel) {
    if (channel < 1 || channel > 2) return false;
    return pumpState[channel - 1];
}

// Tự động tắt sau 5 giây
void pump_update() {
    unsigned long now = millis();
    for (uint8_t i = 0; i < 2; i++) {
        if (pumpState[i] &&
            now - pumpStartTime[i] >= PUMP_DURATION) {
            pump_set_channel(i + 1, false);
            Serial.printf("[PUMP] CH%d AUTO OFF after 5 seconds\n", i + 1);
        }
    }
}
