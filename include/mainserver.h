#ifndef ___MAIN_SERVER__
#define ___MAIN_SERVER__
#include <Arduino.h>
#include <WiFi.h>
#include <WebServer.h>
#include "global.h"

#define BOOT_PIN 0

String mainPage();
String settingsPage();

void setupServer();
void connectToWiFi();

void main_server_task(void *pvParameters);

#endif
