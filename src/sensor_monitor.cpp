#include "sensor_monitor.h"
DHT20 dht20;
LiquidCrystal_I2C lcd(33,16,2);

void lcd_init() {
    Wire.begin(11, 12);
    lcd.begin();
    lcd.backlight();
    lcd.clear();
}

void lcd_show_data(float temperature, float humidity, int soildata,
                   float predictedTemperature, float predictedHumidity,
                   float predictedSoildata, bool predictionReady) {
    static bool showPrediction = false;
    lcd.clear();

    if (!showPrediction) {
        // Màn hình 1: Dữ liệu cảm biến thực tế
        lcd.setCursor(0, 0);
        lcd.print("T:");
        lcd.print(temperature, 1);
        lcd.print("C H:");
        lcd.print(humidity, 0);
        lcd.print("%");

        lcd.setCursor(0, 1);
        lcd.print("Soil:");
        lcd.print(soildata);
        lcd.print("%");
    } else {
        // Màn hình 2: Dữ liệu dự đoán sau 2 phút
        if (predictionReady) {
            lcd.setCursor(0, 0);
            lcd.print("PT:");
            lcd.print(predictedTemperature, 1);
            lcd.print(" PH:");
            lcd.print(predictedHumidity, 0);

            lcd.setCursor(0, 1);
            lcd.print("P Soil:");
            lcd.print(predictedSoildata, 0);
        } else {
            lcd.setCursor(0, 0);
            lcd.print("TinyML waiting");

            lcd.setCursor(0, 1);
            lcd.print("Samples:");
            lcd.print(tinyml_sample_count());
            lcd.print("/24");
        }
    }
    showPrediction = !showPrediction;
}

void temp_humi_soil_monitor(void *pvParameters){

    Wire.begin(11, 12);
    Serial.begin(115200);
    dht20.begin();

    while (1){
        dht20.read();
        float temperature = dht20.getTemperature();
        float humidity = dht20.getHumidity();
        int soilRaw = read_soil_raw();
        
        // Check if any reads failed and exit early
        if (isnan(temperature) || isnan(humidity)) {
            Serial.println("Failed to read from DHT sensor!");
            vTaskDelay(pdMS_TO_TICKS(5000));
            continue;
        }

        //Update global variables for temperature and humidity
        glob_temperature = temperature;
        glob_humidity = humidity;
        glob_soil_raw = soilRaw;
        glob_soil_percent = soil_raw_to_percent(glob_soil_raw);

        float predictedSoilRaw = 0.0f;
        float predictedTemperature = 0.0f;
        float predictedHumidity = 0.0f;

        bool predictionReady = false;

        if (tinyml_ready()) {
            predictionReady = tinyml_add_sample(temperature, humidity, soilRaw,
                                                predictedSoilRaw,
                                                predictedTemperature,
                                                predictedHumidity);
            if (predictionReady) {
                glob_predicted_soil_raw = predictedSoilRaw;
                glob_predicted_temperature = predictedTemperature;
                glob_predicted_humidity = predictedHumidity;
                glob_predicted_soil_percent = soil_raw_to_percent(glob_predicted_soil_raw);
                glob_prediction_ready = true;
            }
        }
        // Print the results
        lcd_show_data(temperature, humidity, glob_soil_percent,
                      glob_predicted_temperature,
                      glob_predicted_humidity,
                      glob_predicted_soil_percent,
                      glob_prediction_ready);
        Serial.println("\n---------- Sensor Data ----------");
        Serial.print("Humidity: ");
        Serial.print(humidity);
        Serial.print("%  Temperature: ");
        Serial.print(temperature);
        Serial.println("°C");
        Serial.print("Soil raw: ");
        Serial.print(soilRaw);
        Serial.print(" | Soil: ");
        Serial.print(glob_soil_percent);
        Serial.println("%");
        Serial.printf("TinyML samples: %u/24\n", tinyml_sample_count());
        if (glob_prediction_ready) {
            Serial.printf("\n---------- TinyML Predict ----------\n");
            Serial.printf("Predicted temperature: %.2f C\n",
                          glob_predicted_temperature);   
            Serial.printf("Predicted humidity: %.2f %%\n",
                          glob_predicted_humidity);
            Serial.printf("Predicted soil raw: %.2f\n",
                          glob_predicted_soil_raw);
            Serial.printf("Predicted soil percent: %.2f %%\n",
                          glob_predicted_soil_percent); 
        }
        vTaskDelay(pdMS_TO_TICKS(5000));
    }
}
