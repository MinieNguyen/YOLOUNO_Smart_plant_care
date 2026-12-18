import time
import threading
from gateway.model_gateway import load_model, predict_model
from gateway.auto_pump import IrrigationController
from gateway.mqtt_firmware import LocalMQTT
from gateway.mqtt_coreiot import CoreIoTMQTT
from gateway.ota_sender import OtaSender

CHILD_DEVICE = "Smart_plant_care"

local_mqtt = None
cloud_mqtt = None

irrigation_auto = None
pump_state = False
pump_text = "OFF"
pump_auto = False
pending_pump_rpc = {}
alarm_status = [False, False, False, False]
current_cycle_id = None
alarm_deadline = None

ALARM_WAIT_SECONDS = 2.0

# Load Isolation Forest
model = load_model()
print("Load AI model thanh cong!")
print("Model loaded from: models/plant_anomaly.pkl")
print("Model features:", getattr(model, "feature_names_in_", None))

def finish_alarm_cycle():
    global alarm_deadline
    if alarm_deadline is None:
        return
    local_mqtt.publish_alarm_status(alarm_status)
    alarm_deadline = None

def start_alarm_cycle(cycle_id):
    global alarm_status
    global current_cycle_id
    global alarm_deadline

    if alarm_deadline is not None:
        finish_alarm_cycle()

    current_cycle_id = str(cycle_id)
    alarm_status = [False, False, False, False]
    alarm_deadline = time.monotonic() + ALARM_WAIT_SECONDS

def check_alarm_timeout():
    if (alarm_deadline is not None and time.monotonic() >= alarm_deadline):
        finish_alarm_cycle()

# FLOW 1: SENSOR -> TINYML -> ISOLATION FOREST
def on_sensor_data(data):
    print("\n=========================================")
    print("Topic callback: plant/sensor")
    print("Message ID     :", data.get("message_id"))
    print("ESP32 timestamp:", data.get("timestamp"))
    print("Prediction ready:", data.get("prediction_ready"))
    print("=========================================")

    print("---------- NHAN DU LIEU SENSOR ----------")
    print(f"Temperature       : {data.get('temperature')} °C")
    print(f"Humidity          : {data.get('humidity')} %")
    print(f"Soil Raw          : {data.get('soil_raw')}")
    print(f"Soil Percent      : {data.get('soil_percent')} %")

    print("---------- DU LIEU DU DOAN ----------")
    print(f"Predicted Temp    : {data.get('predicted_temperature')} °C")
    print(f"Predicted Humidity: {data.get('predicted_humidity')} %")
    print(f"Predicted Soil Raw: {data.get('predicted_soil_raw')}")
    print(f"Predicted Soil    : {data.get('predicted_soil_percent')} %")

    global alarm_status

    # Kiểm tra dữ liệu đầu vào
    required_fields = ["temperature", "humidity", "soil_percent"]

    if not all(key in data for key in required_fields):
        print("[ERROR] Du lieu cam bien bi thieu!")
        return

    cycle_id = str(data.get("timestamp") or int(time.time() * 1000))
    start_alarm_cycle(cycle_id)

    soil = data["soil_percent"]
    irrigation_auto.update_sensor({"soil_percent": soil})
    try:
        model_data = {
            "soil_percent": soil,
            "temperature": data["temperature"],
            "humidity": data["humidity"],
        }

        print("---------- ISOLATION FOREST ----------")
        result = predict_model(model_data, model)
        print(f"AI status: {result['ai_status']}")
        print(f"AI score: {result['anomaly_score']}")

        if result["ai_status"] == "ANOMALY":
            print("[WARNING] Phat hien du lieu bat thuong")

            if result["suspicious_features"]:
                for item in result["suspicious_features"]:
                    print(
                        f"AI anomaly: {item['feature']} = {item['value']} | "
                        f"Reference = {item['usual_range']} | "
                        f"Reason = {item['reason']}"
                    )
            else:
                print("AI anomaly: Bat thuong theo to hop features")
        else:
            print("Du lieu sensor binh thuong")

    except Exception as error:
        print(f"[ERROR] {type(error).__name__}: {error}")
        result = {
            "ai_status": "AI_ERROR",
            "anomaly_score": None,
            "suspicious_features": []
        }

    output = {
        "message_id": data.get("message_id"),
        "timestamp": data.get("timestamp"),

        "temperature": data["temperature"],
        "humidity": data["humidity"],
        "soil_raw": data.get("soil_raw"),
        "soil_percent": data["soil_percent"],

        "predicted_temperature": data.get("predicted_temperature"),
        "predicted_humidity": data.get("predicted_humidity"),
        "predicted_soil_raw": data.get("predicted_soil_raw"),
        "predicted_soil_percent": data.get("predicted_soil_percent"),
        "prediction_ready": data.get("prediction_ready", False),

        "ai_status": result["ai_status"],
        "suspicious_features": result["suspicious_features"],
        "anomaly_score": result["anomaly_score"],

        "cycle_id": cycle_id
    }

    try:
        local_mqtt.publish_ai(output)
    except Exception as error:
        print(f"[LOCAL MQTT TX ERROR] {type(error).__name__}: {error}")

    try:
        cloud_mqtt.publish_telemetry(output)
    except Exception as error:
        print(f"[COREIOT TX ERROR] {type(error).__name__}: {error}")

# FLOW 2: COREIOT RPC -> ESP32

def update_pump_mode(auto_mode):
    global pump_auto

    if type(auto_mode) is not bool:
        print("[PUMP] Invalid mode value")
        return False

    if irrigation_auto is None or local_mqtt is None:
        print("[PUMP] Controller or MQTT not ready")
        return False

    try:
        # set_mode() hiện tại không trả về True/False
        irrigation_auto.set_mode(auto_mode)

        # Cập nhật trạng thái Gateway
        pump_auto = auto_mode

        # Gửi trạng thái xuống ESP32
        local_mqtt.publish_mode_status(pump_auto)

        # Đồng bộ trạng thái lên CoreIoT
        if cloud_mqtt is not None:
            cloud_mqtt.publish_telemetry({
                "pump_auto": pump_auto,
                "pump_mode": "AUTO" if pump_auto else "MANUAL"
            })

        print(
            f"[PUMP] Mode synchronized: "
            f"{'AUTO' if pump_auto else 'MANUAL'}"
        )

        return True

    except Exception as e:
        print("[PUMP] Update mode error:", e)
        return False

    
def on_web_mode_request(data):
    mode = data.get("mode") if isinstance(data, dict) else None

    if mode not in ("AUTO", "MANUAL"):
        print("[WEB] Invalid mode request")
        return

    success = update_pump_mode(mode == "AUTO")

    if success:
        print(f"[WEB] Mode changed to {mode}")

def on_web_pump_request(data):
    global pump_auto

    if not isinstance(data, dict) or not isinstance(data.get("pump"), bool):
        print("[WEB] Invalid pump request")
        return

    if pump_auto:
        print("[WEB] Pump locked in AUTO mode")
        return

    if pending_pump_rpc:
        print("[WEB] Pump busy")
        return

    request_id = f"WEB_{time.time_ns()}"

    pending_pump_rpc[request_id] = {"source": "WEB"} 
    if data["pump"]:
        sent = irrigation_auto.manual_start(request_id)
    else:
        sent = irrigation_auto.send_command(False, request_id)

    if not sent:
        pending_pump_rpc.pop(request_id, None)
        print("[WEB] Pump command could not be sent")

def on_cloud_rpc(request_id, request):
    print("========== NHAN LENH COREIOT ==========")
    print(f"Request ID : {request_id}")

    global pump_state, pump_auto
    method = request.get("method", "")
    params = request.get("params")

    print(f"RPC Method     : {method}")
    print(f"RPC Params     : {params}")

    # 1. Lay trang thai mode
    if method == "getAutoPump":
        cloud_mqtt.publish_rpc_response(request_id, pump_auto)
        print(f"Tra ve Auto Pump State: {pump_auto}")

    # 2. Chuyen che do MANUAL / AUTO
    elif method == "setAutoPump":
        if not isinstance(params, bool):
            cloud_mqtt.publish_rpc_response(
                request_id,
                {"success": False, "message": "Invalid mode"}
            )
            return
        success = update_pump_mode(params)
        cloud_mqtt.publish_rpc_response(request_id, {"success": success, "mode": "AUTO" if params else "MANUAL"})

        print(
            f"[COREIOT] Mode change: "
            f"{'AUTO' if params else 'MANUAL'} | "
            f"Success: {success}"
        )

    elif method == "setPump":
        if pump_auto:
            cloud_mqtt.publish_rpc_response(
                request_id,{"success": False,
                            "message": "Pump is locked in AUTO mode"})
            return
        
        if not isinstance(params, bool):
            cloud_mqtt.publish_rpc_response(request_id, {"success": False})
            return

        # Khong cho nhan lenh neu dang co lenh cho ACK
        if pending_pump_rpc:
            cloud_mqtt.publish_rpc_response(
                request_id, {"success": False, "message": "Pump busy"}
            )
            return

        request_id = str(request_id)
        pending_pump_rpc[request_id] = {"source": "CLOUD"}

        if params is True:
            sent = irrigation_auto.manual_start(request_id)
        else:
            sent = irrigation_auto.send_command(False, request_id)

        if not sent:
            pending_pump_rpc.pop(request_id, None)
            cloud_mqtt.publish_rpc_response(
                request_id, {"success": False, "message": "Pump command not sent"})  
            
    # 3. Nhan trang thai Alarm tu CoreIoT Rule Chain
    elif method == "updateAlarmStatus":
        global alarm_status

        alarm_index = params.get("alarm_index") if isinstance(params, dict) else None
        active = params.get("active") if isinstance(params, dict) else None
        cycle_id = params.get("cycle_id") if isinstance(params, dict) else None

        if (type(alarm_index) is not int or alarm_index < 0
            or alarm_index >= 4 or type(active) is not bool):
            print(f"[ERROR] alarm_status khong hop le: {params}")
            return

        if str(cycle_id) != current_cycle_id:
            print(f"cycle ID : {cycle_id}")
            print(f"current cycle ID : {current_cycle_id}")
            print("[ALARM] Bo qua RPC khong thuoc chu ky hien tai")
            return

        if alarm_deadline is None or time.monotonic() >= alarm_deadline:
            print("[ALARM] Chu ky da ket thuc, bo qua RPC")
            return

        alarm_status[alarm_index] = active

        print(f"AI={alarm_status[0]} | SOIL={alarm_status[1]} | TEMP={alarm_status[2]} | HUM={alarm_status[3]}")

    else:
        cloud_mqtt.publish_rpc_response(
            request_id, {"success": False, "message": "Unknown method"})

# FLOW 3: ESP32 ACK -> COREIOT RPC RESPONSE
def publish_cloud_state():
    cloud_mqtt.publish_telemetry({
        "pump_auto": pump_auto,
        "pump_mode": "AUTO" if pump_auto else "MANUAL",
        "pump_state": pump_state,          
        "pump_status": "ON" if pump_state else "OFF"
    })

def on_pump_ack(data):
    global pump_state
    global pump_text

    request_id = str(data.get("request_id"))
    print("========== NHAN ACK TU ESP32 ==========")
    print(f"Request ID : {request_id}")
    print(f"Response   : {data}")

    if not irrigation_auto.handle_ack(data):
        print("ESP32 khong chap nhan lenh may bom!")
        if request_id in pending_pump_rpc:
            cloud_mqtt.publish_rpc_response(
                request_id, {"success": False, "message": "Pump failed"})
            pending_pump_rpc.pop(request_id, None)
        return

    pump_state = data["pump"]
    pump_text = "ON" if pump_state else "OFF"
    print(f"May bom: {'ON' if pump_state else 'OFF'}")

    publish_cloud_state()

    pending = pending_pump_rpc.get(request_id)

    if pending is not None:
        if isinstance(pending, dict) and pending.get("source") == "WEB":
            print("[WEB] Pump command completed")
            pending_pump_rpc.pop(request_id, None)

        else:
            cloud_mqtt.publish_rpc_response(request_id, pump_state)
            pending_pump_rpc.pop(request_id, None)
            print(f"Da tra loi RPC ID={request_id}")

def sync_mode():
    local_mqtt.publish_mode_status(pump_auto)

def run_ota(path, version):
    cloud_mqtt.publish_ota_state("UPDATING")
    ok = ota.send(path, version)
    cloud_mqtt.publish_ota_state("UPDATED" if ok else "FAILED")

def start_ota(path, version):
    threading.Thread(target=run_ota, args=(path, version), daemon=True).start()

# START MQTT CONNECTIONS
cloud_mqtt = CoreIoTMQTT(on_rpc=on_cloud_rpc, on_ready=publish_cloud_state)
cloud_mqtt.on_firmware_ready = start_ota

local_mqtt = LocalMQTT(
    on_sensor=on_sensor_data,
    on_pump_ack=on_pump_ack,
    on_mode_request=on_web_mode_request,
    on_web_pump_request=on_web_pump_request,
    on_ready=sync_mode,
    on_ota_ack=lambda data: ota.handle_ack(data)
)

ota = OtaSender(local_mqtt.client.publish)   # sau LocalMQTT

irrigation_auto = IrrigationController(
    send_pump_command=local_mqtt.publish_pump_command)

def main():
    try:
        cloud_mqtt.connect()
        local_mqtt.connect()
        time.sleep(2)                 
        update_pump_mode(pump_auto) 

        print("Smart Plant Gateway is running!")

        while True:
            irrigation_auto.check_timeout()
            check_alarm_timeout()
            expired_id = irrigation_auto.check_ack_timeout()
            if expired_id:
                info = pending_pump_rpc.pop(expired_id, None)
                if info and info["source"] == "CLOUD":
                    cloud_mqtt.publish_rpc_response(
                        expired_id, {"success": False, "message": "ACK timeout"})
            time.sleep(0.05)

    except KeyboardInterrupt:
        print("\nDang dung Smart Plant Gateway...")

    finally:
        local_mqtt.client.loop_stop()
        local_mqtt.client.disconnect()

        cloud_mqtt.client.loop_stop()
        cloud_mqtt.client.disconnect()

        print("Gateway da dung!")


if __name__ == "__main__":
    main()
