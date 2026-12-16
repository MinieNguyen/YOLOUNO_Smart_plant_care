#include "global.h"     

float glob_temperature = 0;
float glob_humidity = 0;
int glob_soil_raw = 0;
float glob_soil_percent = 0;

float glob_predicted_temperature = 0.0f;
float glob_predicted_humidity = 0.0f;
float glob_predicted_soil_raw = 0.0f;
float glob_predicted_soil_percent = 0.0f;

bool isWifiConnected = false;
SemaphoreHandle_t xBinarySemaphoreInternet = NULL;

bool glob_prediction_ready = false;