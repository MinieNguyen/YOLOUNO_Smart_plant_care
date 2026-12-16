import json
import paho.mqtt.client as mqtt

LOCAL_BROKER = "localhost"
LOCAL_PORT = 1883

SENSOR_TOPIC = "plant/sensor"
AI_TOPIC = "plant/ai"
PUMP_CMD_TOPIC = "plant/pump/cmd"
PUMP_ACK_TOPIC = "plant/pump/ack"
LED_ALARM_TOPIC = "plant/alarm/status"

class LocalMQTT:
    def __init__(self, on_sensor, on_pump_ack):
        self.on_sensor = on_sensor
        self.on_pump_ack = on_pump_ack
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                                  client_id="plant_local_gateway")
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            print("Gateway da ket noi Mosquitto!")

            client.subscribe(SENSOR_TOPIC, qos=1)
            client.subscribe(PUMP_ACK_TOPIC, qos=1)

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

        except (ValueError, TypeError) as e:
            print("Local MQTT payload khong hop le:", e)

    def publish_ai(self, data):
        payload = json.dumps(data)
        self.client.publish(AI_TOPIC, payload, qos=1)

    def publish_pump_command(self, data):
        payload = json.dumps(data)
        self.client.publish(PUMP_CMD_TOPIC, payload, qos=1)
        print("Da gui lenh den ESP32:", data)

    def publish_alarm_status(self, data):
        payload = json.dumps(data)
        self.client.publish(LED_ALARM_TOPIC, payload, qos=1)
        print("Da gui Alarm:", data)

    def connect(self):
        self.client.connect(LOCAL_BROKER, LOCAL_PORT, 60)
        self.client.loop_start()
