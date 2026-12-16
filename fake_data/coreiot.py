import json
import paho.mqtt.client as mqtt

BROKER = "localhost"
PORT = 1883

CMD_TOPIC = "plant/pump/cmd"
ACK_TOPIC = "plant/pump/ack"
ALARM_TOPIC = "plant/alarm/status"

pump_state = False

# Trạng thái Alarm: [AI, SOIL, TEMP, HUM]
alarm_status = [False, False, False, False]

def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code == 0:
        print("Fake Pump da ket noi Mosquitto!")

        # Lang nghe lenh may bom
        client.subscribe(CMD_TOPIC, qos=1)

        # Lang nghe trang thai Alarm tu CoreIoT
        client.subscribe(ALARM_TOPIC, qos=1)

        print("Dang lang nghe:", CMD_TOPIC)
        print("Dang lang nghe:", ALARM_TOPIC)

    else:
        print("Loi ket noi:", reason_code)

def on_message(client, userdata, msg):
    global pump_state, alarm_status

    try:
        data = json.loads(msg.payload.decode("utf-8"))
        print("\nNhan du lieu:", msg.topic, data)

        if msg.topic == CMD_TOPIC:
            request_id = data.get("request_id")
            pump = data.get("pump")
            if not isinstance(pump, bool):
                print("Lenh may bom khong hop le!")
                return
            pump_state = pump
            print("MAY BOM:", "ON" if pump_state else "OFF")
            ack = {"request_id": request_id, "success": True, "pump": pump_state}
            client.publish(ACK_TOPIC, json.dumps(ack), qos=1)
            print("Da gui ACK:", ack)

        elif msg.topic == ALARM_TOPIC:
            if isinstance(data, list):
                status = data
            elif isinstance(data, dict):
                status = data.get("alarm_status")
            else:
                print("Du lieu Alarm khong hop le!")
                return
            
            if (not isinstance(status, list) or len(status) != 4
                or not all(type(x) is bool for x in status)):
                print("Du lieu Alarm khong hop le:", status)
                return

            alarm_status = status
            alarm_names = ["AI", "SOIL", "TEMP", "HUM"]
            for name, state in zip(alarm_names, alarm_status):
                print(name + ":","CANH BAO" if state else "BINH THUONG")

    except (ValueError, TypeError) as e:
        print("Payload khong hop le:", e)

client = mqtt.Client(
    mqtt.CallbackAPIVersion.VERSION2,
    client_id="fake_plant_pump"
)

client.on_connect = on_connect
client.on_message = on_message

client.connect(BROKER, PORT, 60)

print("Fake Pump dang chay...")
client.loop_forever()
