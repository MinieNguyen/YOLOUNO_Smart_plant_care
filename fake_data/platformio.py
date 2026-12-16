import json
import time
import csv
from pathlib import Path
import paho.mqtt.client as mqtt
from fake_data.esp32 import generate_sensor_data, run_fake_tinyml, apply_watering

LOCAL_BROKER = "localhost"
LOCAL_PORT = 1883

SENSOR_TOPIC = "plant/sensor"
AI_TOPIC = "plant/ai"
PUMP_CMD_TOPIC = "plant/pump/cmd"
PUMP_ACK_TOPIC = "plant/pump/ack"

CLIENT_ID = "platformio_simulator"
PUBLISH_INTERVAL = 5

# ===== soil sensor =====
SOIL_RAW_DRY = 3200  
SOIL_RAW_WET = 1200  

def soil_raw_to_percent(raw):
    if raw is None:
        return None
    if not isinstance(raw, (int, float)):
        return None

    raw = max(SOIL_RAW_WET, min(SOIL_RAW_DRY, raw))
    percent = ((SOIL_RAW_DRY - raw) / (SOIL_RAW_DRY - SOIL_RAW_WET)) * 100
    return round(percent, 2)

# ===== data processing =====
def build_sensor_payload(sensor_data):
    soil_raw = sensor_data.get("soil_raw")
    return {"temperature": sensor_data.get("temperature"),
            "humidity": sensor_data.get("humidity"),
            "soil_raw": soil_raw,
            "soil_percent": soil_raw_to_percent(soil_raw),
            "timestamp": int(time.time() * 1000)}

def build_ai_payload(tinyml_data):
    predicted_soil_raw = tinyml_data.get("predicted_soil_raw")

    return {"predicted_temperature": tinyml_data.get("predicted_temperature"),
            "predicted_humidity": tinyml_data.get("predicted_humidity"),
            "predicted_soil_raw": predicted_soil_raw,
            "predicted_soil_percent": soil_raw_to_percent(predicted_soil_raw),
            "timestamp": int(time.time() * 1000),}

# ===== simulate pump =====
pump_is_on = False

def on_pump_command(client, userdata, msg):
    global pump_is_on
    try:
        command = json.loads(msg.payload.decode("utf-8"))

        request_id = command.get("request_id")
        requested_state = command.get("pump")

        if not isinstance(requested_state, bool):
            print("Lệnh bơm không hợp lệ:", command)
            return

        pump_is_on = requested_state

        ack = {"request_id": request_id, "success": True, "pump": pump_is_on,}

        client.publish(PUMP_ACK_TOPIC, json.dumps(ack), qos=1,)

        print("\n========== PUMP SIMULATOR ==========")
        print("Pump:", "ON" if pump_is_on else "OFF")
        print("ACK:", json.dumps(ack))

    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        print("Lệnh bơm không phải JSON hợp lệ:", error)

# ===== mqtt =====
def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code == 0:
        print("PlatformIO Simulator đã kết nối MQTT")
        client.subscribe(PUMP_CMD_TOPIC, qos=1)
        print("Subscribe:", PUMP_CMD_TOPIC)
    else:
        print("Kết nối MQTT thất bại:", reason_code)
        

def main():
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=CLIENT_ID)

    client.on_connect = on_connect
    client.on_message = on_pump_command

    csv_path = Path("dataset/plant_cleaned.csv")
    csv_path.parent.mkdir(parents=True, exist_ok=True)

    csv_path.unlink(missing_ok=True)

    fields = ["timestamp", "soil_raw", "soil_percent", "temperature", "humidity"]

    write_header = (not csv_path.exists() or csv_path.stat().st_size == 0)

    print("Đang kết nối MQTT broker...")
    client.connect(LOCAL_BROKER, LOCAL_PORT, 60)
    client.loop_start()

    try:
        with csv_path.open("a", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=fields)

            if write_header:
                writer.writeheader()
                file.flush()

            print(f"Đang ghi dataset vào: {csv_path}")

            while True:
                if pump_is_on:
                    new_raw = apply_watering(raw_drop=300)
                    print("[WATERING] Pump ON, soil_raw:", new_raw)

                sensor_data = generate_sensor_data()
                tinyml_data = run_fake_tinyml(sensor_data)

                sensor_payload = build_sensor_payload(sensor_data)
                ai_payload = build_ai_payload(tinyml_data)

                row = {"timestamp": sensor_payload["timestamp"],
                       "soil_raw": sensor_payload["soil_raw"],
                       "soil_percent": sensor_payload["soil_percent"],
                       "temperature": sensor_payload["temperature"],
                       "humidity": sensor_payload["humidity"]}

                if row["humidity"] is None:
                    raise KeyError("Dữ liệu fake thiếu humidity")

                writer.writerow(row)
                file.flush()

                combined_payload = {**sensor_payload, **ai_payload}

                client.publish(SENSOR_TOPIC, json.dumps(combined_payload), qos=1)

                print("\n========== PLATFORMIO SIMULATOR ==========")
                print("Sensor topic:", SENSOR_TOPIC)
                print(json.dumps(sensor_payload, indent=4))
                print(json.dumps(ai_payload, indent=4))
                print("Đã ghi CSV:", row)

                time.sleep(PUBLISH_INTERVAL)

    except KeyboardInterrupt:
        print("\nDừng PlatformIO Simulator")

    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()