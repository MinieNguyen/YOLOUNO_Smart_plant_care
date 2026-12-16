#pragma once

#include <Arduino.h>

int read_soil_raw();
int soil_raw_to_percent(int raw);