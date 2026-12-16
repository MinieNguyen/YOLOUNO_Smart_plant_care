#ifndef TINYML2_H
#define TINYML2_H

#include <Arduino.h>
#include <stdint.h>

bool tinyml_begin();
bool tinyml_ready();

bool tinyml_add_sample(
    float temperature,
    float humidity,
    int soilRaw,
    float &predictedSoilRaw,
    float &predictedTemperature,
    float &predictedHumidity
);

uint8_t tinyml_sample_count();

#endif