#ifndef __SENSOR_MONITOR__
#define __SENSOR_MONITOR__
#include <Arduino.h>
#include "LiquidCrystal_I2C.h"
#include "DHT20.h"
#include "soil_sensor.h"
#include "global.h"
#include "tinyml2.h"
#include <Wire.h>
#include <math.h>

void lcd_init();
void lcd_show_data(float temperature, float humidity, int soilRaw,
                   float predictedTemperature,
                   float predictedHumidity,
                   float predictedSoilRaw,
                   bool predictionReady);
void temp_humi_soil_monitor(void *pvParameters);

#endif
