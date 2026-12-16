import math
import random
import numpy as np

WINDOW_SIZE = 24
SOIL_RAW_DRY = 3200
SOIL_RAW_WET = 1200
PUBLISH_INTERVAL = 5

sample_count = 0
soil_raw = 2000

temperature_history = []
humidity_history = []
soil_raw_history = []

# ===== simulate sensor data =====
def apply_watering(raw_drop=300):
    global soil_raw
    soil_raw = max(SOIL_RAW_WET, soil_raw - raw_drop)
    return round(soil_raw, 2)

def generate_sensor_data():
    global soil_raw
    global sample_count

    sample_count += 1

    # Mo phong nhiet do va do am khong khi
    daily_cycle = 2 * math.pi * sample_count / 100
    temperature = (28.5 + 8 * math.sin(daily_cycle) + random.gauss(0, 0.15))
    humidity = (68 - 25 * math.sin(daily_cycle) + random.gauss(0, 0.5))

    # Mo phong do am dat giam dan theo thoi gian
    drying = 20 + 0.1 * (temperature - 28.5)
    soil_raw += drying + random.gauss(0, 1)

    # Giới hạn raw trong khoảng hiệu chuẩn cảm biến
    soil_raw = max(SOIL_RAW_WET, min(SOIL_RAW_DRY, soil_raw))

    return {"temperature": round(temperature, 2),
            "humidity": round(humidity, 2),
            "soil_raw": round(soil_raw, 2)}

# ===== simulate tinyml prediction =====
def predict_next(history):
    if len(history) < WINDOW_SIZE:
        return None

    x = np.arange(len(history))
    slope, intercept = np.polyfit(x, history, 1)

    prediction = slope * len(history) + intercept

    return round(float(prediction), 2)


def run_fake_tinyml(sensor_data):
    temperature_history.append(float(sensor_data["temperature"]))
    humidity_history.append(float(sensor_data["humidity"]))
    soil_raw_history.append(float(sensor_data["soil_raw"]))

    # Chi giu lai 24 mau gan nhat
    if len(temperature_history) > WINDOW_SIZE:
        temperature_history.pop(0)

    if len(humidity_history) > WINDOW_SIZE:
        humidity_history.pop(0)

    if len(soil_raw_history) > WINDOW_SIZE:
        soil_raw_history.pop(0)

    # Khoi tao gia tri du doan
    predicted_temperature = None
    predicted_humidity = None
    predicted_soil_raw = None

    # Dự đoán từ lịch sử dữ liệu
    predicted_temperature = predict_next(temperature_history)
    predicted_humidity = predict_next(humidity_history)
    predicted_soil_raw = predict_next(soil_raw_history)

    return {
        "temperature": sensor_data["temperature"],
        "humidity": sensor_data["humidity"],
        "soil_raw": sensor_data["soil_raw"],
        "predicted_temperature": predicted_temperature,
        "predicted_humidity": predicted_humidity,
        "predicted_soil_raw": predicted_soil_raw,
    }
