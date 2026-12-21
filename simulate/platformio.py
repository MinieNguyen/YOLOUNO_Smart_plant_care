"""Gui du lieu sensor + du doan. Khi bom ON (tu nut bam hoac AUTO), do am dat tang dan.
Trang thai bom lay tu 'sim/pump/state' (sim_pump.py) va tu ACK (ESP32 that/gia lap)."""
import csv
import json
import threading
import time
from pathlib import Path
import paho.mqtt.client as mqtt
from simulate import from_sensor as sensor

LOCAL_BROKER, LOCAL_PORT = "localhost", 1883
SENSOR_TOPIC = "plant/sensor"
PUMP_ACK_TOPIC = "plant/pump/ack"
SIM_STATE_TOPIC = "sim/pump/state"
CLIENT_ID = "platformio_simulator"
CSV_PATH = Path("dataset/sim_sensor.csv")  # KHONG dung vao plant_cleaned.csv
FIELDS = ["timestamp", "soil_raw", "soil_percent", "temperature", "humidity"]

# Bom chay: soil_raw giam (dat uot hon) moi giay. 60 raw/giay => tuoi 5 giay ~ +15% do am dat
WATER_RAW_PER_SEC = 60

pump_is_on = False
forced_soil = None  # dat mot lan bang lenh "soil <phan tram>"
lock = threading.Lock()  # bao ve sensor.soil_raw (luong tuoi va luong gui du lieu)

def soil_raw_to_percent(raw):
    if not isinstance(raw, (int, float)):
        return None
    raw = max(sensor.SOIL_RAW_WET, min(sensor.SOIL_RAW_DRY, raw))
    return round((sensor.SOIL_RAW_DRY - raw)
                 / (sensor.SOIL_RAW_DRY - sensor.SOIL_RAW_WET) * 100, 2)

def build_sensor_payload(data):
    return {"temperature": data["temperature"],
            "humidity": data["humidity"],
            "soil_raw": data["soil_raw"],
            "soil_percent": soil_raw_to_percent(data["soil_raw"]),
            "timestamp": int(time.time() * 1000)}

def build_ai_payload(tiny):
    keys = ("predicted_temperature", "predicted_humidity", "predicted_soil_raw")
    payload = {k: tiny.get(k) for k in keys}
    payload["predicted_soil_percent"] = soil_raw_to_percent(tiny.get("predicted_soil_raw"))
    payload["prediction_ready"] = all(tiny.get(k) is not None for k in keys)
    return payload

def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code == 0:
        client.subscribe(PUMP_ACK_TOPIC, qos=1)
        client.subscribe(SIM_STATE_TOPIC, qos=1)
        print("Sensor simulator da ket noi MQTT")

def on_message(client, userdata, msg):
    global pump_is_on
    try:
        data = json.loads(msg.payload.decode("utf-8"))
        if msg.topic == PUMP_ACK_TOPIC and not data.get("success"):
            return
        if isinstance(data.get("pump"), bool):
            if data["pump"] != pump_is_on:
                print("[BOM]", "ON" if data["pump"] else "OFF")
            pump_is_on = data["pump"]
    except (ValueError, AttributeError) as e:
        print("Tin nhan khong hop le:", e)

def watering_loop():
    """Moi giay, neu bom dang chay thi tang do am dat (khong phu thuoc chu ky gui)."""
    while True:
        time.sleep(1)
        if pump_is_on:
            with lock:
                raw = sensor.apply_watering(raw_drop=WATER_RAW_PER_SEC)
            print(f"[WATERING] soil_raw={raw} ({soil_raw_to_percent(raw)}%)")

def read_commands():
    global forced_soil
    while True:
        try:
            parts = input().split()
            if parts[:1] == ["soil"]:
                forced_soil = max(0.0, min(100.0, float(parts[1])))
                print("Se dat do am dat:", forced_soil)
        except EOFError:
            return
        except (IndexError, ValueError):
            print("Vi du: soil 30")

def main():
    global forced_soil
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=CLIENT_ID)
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(LOCAL_BROKER, LOCAL_PORT, 60)
    client.loop_start()
    threading.Thread(target=read_commands, daemon=True).start()
    threading.Thread(target=watering_loop, daemon=True).start()

    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    new_file = not CSV_PATH.exists() or CSV_PATH.stat().st_size == 0
    message_id = 0
    print("Lenh: soil <0-100> | Ctrl+C de dung")
    try:
        with CSV_PATH.open("a", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=FIELDS)
            if new_file:
                writer.writeheader()
            while True:
                with lock:
                    if forced_soil is not None:
                        sensor.soil_raw = sensor.SOIL_RAW_DRY - forced_soil / 100 * (
                            sensor.SOIL_RAW_DRY - sensor.SOIL_RAW_WET)
                        forced_soil = None
                    data = sensor.generate_sensor_data()
                sensor_payload = build_sensor_payload(data)
                ai_payload = build_ai_payload(sensor.run_fake_tinyml(data))
                writer.writerow({k: sensor_payload[k] for k in FIELDS})
                file.flush()

                message_id += 1
                payload = {**sensor_payload, **ai_payload, "message_id": message_id}
                client.publish(SENSOR_TOPIC, json.dumps(payload), qos=1)

                print(f"\n===== #{message_id} | pump={'ON' if pump_is_on else 'OFF'} =====")
                print("SENSOR:", json.dumps(sensor_payload, indent=4))
                print("PREDICT:", json.dumps(ai_payload, indent=4))
                if not ai_payload["prediction_ready"]:
                    print(f"Dang gom mau du doan: {message_id}/{sensor.WINDOW_SIZE}")
                time.sleep(sensor.PUBLISH_INTERVAL)
    except KeyboardInterrupt:
        print("\nDung simulator")
    finally:
        client.loop_stop()
        client.disconnect()

if __name__ == "__main__":
    main()
