import json
import paho.mqtt.client as mqtt

LOCAL_BROKER = "localhost"
LOCAL_PORT = 1883

SENSOR_TOPIC = "plant/sensor"
AI_TOPIC = "plant/ai"
PUMP_CMD_TOPIC = "plant/pump/cmd"
PUMP_ACK_TOPIC = "plant/pump/ack"
LED_ALARM_TOPIC = "plant/alarm/status"
PUMP_MODE_CMD_TOPIC = "plant/pump/mode/cmd"
PUMP_MODE_STATUS_TOPIC = "plant/pump/mode/status"
PUMP_WEB_CMD_TOPIC = "plant/pump/web_cmd"

class LocalMQTT:
    def __init__(self, on_sensor, on_pump_ack, on_mode_request, 
                 on_web_pump_request, on_ready=None, on_ota_ack=None):
        self.on_ready = on_ready
        self.on_sensor = on_sensor
        self.on_ota_ack = on_ota_ack
        self.on_pump_ack = on_pump_ack
        self.on_mode_request = on_mode_request
        self.on_web_pump_request = on_web_pump_request
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                                  client_id="plant_local_gateway")
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            print("Gateway da ket noi Mosquitto!")

            client.subscribe(SENSOR_TOPIC, qos=1)
            client.subscribe(PUMP_ACK_TOPIC, qos=1)
            client.subscribe(PUMP_MODE_CMD_TOPIC, qos=1)
            client.subscribe(PUMP_WEB_CMD_TOPIC, qos=1)
            client.subscribe("plant/ota/ack", qos=1)
            if self.on_ready:
                self.on_ready()

            print("Subscribed:", SENSOR_TOPIC)
            print("Subscribed:", PUMP_ACK_TOPIC)
        else:
            print("Loi ket noi Mosquitto:", reason_code)

    def _on_message(self, client, userdata, msg):
        try:
            data = json.loads(msg.payload.decode("utf-8"))
            if msg.topic == SENSOR_TOPIC:
                self.on_sensor(data)

            elif msg.topic == PUMP_ACK_TOPIC:
                print("Nhan ACK may bom:", data)
                self.on_pump_ack(data)

            elif msg.topic == PUMP_MODE_CMD_TOPIC:
                print("[WEB] Nhan yeu cau doi mode:", data)
                self.on_mode_request(data)

            elif msg.topic == PUMP_WEB_CMD_TOPIC:
                print("[WEB] Nhan yeu cau dieu khien bom:", data)
                self.on_web_pump_request(data)
            
            elif msg.topic == "plant/ota/ack" and self.on_ota_ack:
                self.on_ota_ack(data)

        except (ValueError, TypeError) as e:
            print("Local MQTT payload khong hop le:", e)

    def publish_ai(self, data):
        payload = json.dumps(data)
        self.client.publish(AI_TOPIC, payload, qos=1)

    def publish_pump_command(self, data):
        payload = json.dumps(data)
        self.client.publish(PUMP_CMD_TOPIC, payload, qos=1)
        print("Da gui lenh den ESP32:", data)

    def publish_mode_status(self, auto_mode):
        mode = "AUTO" if auto_mode else "MANUAL"
        payload = json.dumps({"mode": mode})
        result = self.client.publish(PUMP_MODE_STATUS_TOPIC, payload, qos=1, retain=True)

        if result.rc == mqtt.MQTT_ERR_SUCCESS:
            print(f"[MQTT] Da dong bo mode xuong ESP32: {mode}")
            return True

        print("[MQTT] Loi gui mode status:", result.rc)
        return False
    
    def publish_alarm_status(self, data):
        payload = json.dumps(data)
        self.client.publish(LED_ALARM_TOPIC, payload, qos=1)
        print("Da gui Alarm:", data)

    def connect(self):
        self.client.connect(LOCAL_BROKER, LOCAL_PORT, 60)
        self.client.loop_start()
