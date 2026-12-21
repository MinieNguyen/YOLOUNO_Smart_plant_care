#ifndef __GLOBAL_H__
#define __GLOBAL_H__
 
#include <Arduino.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/semphr.h"

struct WebCmd { char topic[32]; char payload[32]; };
extern QueueHandle_t webCmdQueue;
extern volatile bool mqttReady;

extern bool isWifiConnected;
extern SemaphoreHandle_t xBinarySemaphoreInternet;
 
extern float glob_temperature;
extern float glob_humidity;
extern int glob_soil_raw;
extern float glob_soil_percent;

extern float glob_predicted_temperature;
extern float glob_predicted_humidity;
extern float glob_predicted_soil_raw;
extern float glob_predicted_soil_percent;

extern bool glob_prediction_ready;
 
#endif
