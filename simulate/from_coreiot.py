"""Gia lap firmware ESP32: bom, mode, alarm, nut bam tren web. TAT ESP32 that khi chay."""
import json
import threading
import paho.mqtt.client as mqtt

BROKER, PORT = "localhost", 1883
CMD_TOPIC = "plant/pump/cmd"
ACK_TOPIC = "plant/pump/ack"
ALARM_TOPIC = "plant/alarm/status"
MODE_STATUS_TOPIC = "plant/pump/mode/status"
MODE_CMD_TOPIC = "plant/pump/mode/cmd"
WEB_CMD_TOPIC = "plant/pump/web_cmd"
PUMP_DURATION = 35  

pump_state = False
mode = "?"
reply = "ok"  # ok | noack | fail
timer = None

def auto_off():
    global pump_state
    pump_state = False
    print("\n[AN TOAN] Tu tat bom sau", PUMP_DURATION, "giay")

def set_pump(state):
    global pump_state, timer
    if timer and (not state or not pump_state):
        timer.cancel()
    if state and not pump_state:
        timer = threading.Timer(PUMP_DURATION, auto_off)
        timer.daemon = True
        timer.start()
    pump_state = state
    print("MAY BOM:", "ON" if state else "OFF")

def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code == 0:
        for topic in (CMD_TOPIC, ALARM_TOPIC, MODE_STATUS_TOPIC):
            client.subscribe(topic, qos=1)
        print("Fake Pump da ket noi Mosquitto!")
    else:
        print("Loi ket noi:", reason_code)

def on_message(client, userdata, msg):
    global mode
    try:
        data = json.loads(msg.payload.decode("utf-8"))
        print("\nNhan:", msg.topic, data)
        if msg.topic == CMD_TOPIC:
            pump = data.get("pump")
            if not isinstance(pump, bool):
                print("Lenh may bom khong hop le!")
                return
            if reply == "noack":
                print("(noack) Bo qua, khong gui ACK")
                return
            if reply == "ok":
                set_pump(pump)
            ack = {"request_id": data.get("request_id"),
                   "success": reply == "ok", "pump": pump_state}
            client.publish(ACK_TOPIC, json.dumps(ack), qos=1)
            print("Da gui ACK:", ack)
        elif msg.topic == MODE_STATUS_TOPIC:
            mode = data.get("mode")
            print("MODE:", mode)
        elif msg.topic == ALARM_TOPIC:
            status = data.get("alarm_status") if isinstance(data, dict) else data
            if (not isinstance(status, list) or len(status) != 4
                    or not all(type(x) is bool for x in status)):
                print("Du lieu Alarm khong hop le:", status)
                return
            for name, state in zip(("AI", "SOIL", "TEMP", "HUM"), status):
                print(name + ":", "CANH BAO" if state else "BINH THUONG")
    except (ValueError, TypeError, AttributeError) as e:
        print("Payload khong hop le:", e)

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="fake_plant_pump")
client.on_connect = on_connect
client.on_message = on_message
client.connect(BROKER, PORT, 60)
client.loop_start()

print("Lenh: auto | manual | water | ok | noack | fail | status | q")
while True:
    cmd = input().strip().lower()
    if cmd == "q":
        break
    if cmd in ("auto", "manual"):
        client.publish(MODE_CMD_TOPIC, json.dumps({"mode": cmd.upper()}))
    elif cmd == "water":
        client.publish(WEB_CMD_TOPIC, json.dumps({"pump": True}))
    elif cmd in ("ok", "noack", "fail"):
        reply = cmd
        print("Che do phan hoi:", reply)
    elif cmd == "status":
        print(f"mode={mode} pump={pump_state} reply={reply}")
client.loop_stop()
client.disconnect()
