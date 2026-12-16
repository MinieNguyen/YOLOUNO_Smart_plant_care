#ifndef PUMP_CONTROL_H
#define PUMP_CONTROL_H

#include <Arduino.h>

void pump_init();

// Điều khiển kênh 1 (D4)
void pump_set1(bool state);
bool pump_get_state();

// Điều khiển từng kênh
void pump_set_channel(uint8_t channel, bool state);
bool pump_get_channel_state(uint8_t channel);

// Kiểm tra thời gian tự tắt
void pump_update();

#endif
