#include "soil_sensor.h"

constexpr int SOIL_PIN = 1;  

// Thay bằng số đo thực tế sau khi hiệu chuẩn
constexpr int DRY_RAW = 0;
constexpr int WET_RAW = 4096;

int read_soil_raw() {
    return analogRead(SOIL_PIN);
}

int soil_raw_to_percent(int raw) {
    long percent = map(raw, DRY_RAW, WET_RAW, 0, 100);
    return constrain(percent, 0, 100);
}