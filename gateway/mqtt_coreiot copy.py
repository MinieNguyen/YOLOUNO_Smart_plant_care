import json
import time
import paho.mqtt.client as mqtt

CLOUD_BROKER = "app.coreiot.io"
CLOUD_PORT = 1883

CLIENTID = "minie123"
USERNAME = "Minie"
PASSWORD = "csehcmut"

CHILD_DEVICE = "Smart_plant_care"

class CoreIoTMQTT:
    def __init__(self, on_rpc):
        self.on_rpc = on_rpc
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=CLIENTID)
        self.client.username_pw_set(username=USERNAME, password=PASSWORD)
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message
        self.client.on_publish = self._on_publish
        self.client.on_subscribe = self._on_subscribe

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            print("Gateway da ket noi CoreIoT!")

            # Nhan RPC tu CoreIoT
            result, mid = client.subscribe("v1/devices/me/rpc/request/+", qos=1)

            print("Dang lang nghe RPC:")
            print("v1/devices/me/rpc/request/+")
        else:
            print("Loi ket noi CoreIoT:", reason_code)

    def _on_message(self, client, userdata, msg):
        try:
            # Lay request ID tu MQTT topic
            request_id = msg.topic.split("/")[-1]

            # Doc JSON
            data = json.loads(msg.payload.decode("utf-8"))

            print("\n========== COREIOT RPC ==========")
            print("Request ID:", request_id)
            print("Method:", data.get("method"))
            print("Payload:", data)

            # Chuyen RPC cho gateway.py xu ly
            self.on_rpc(request_id, data)

        except (ValueError, TypeError) as e:
            print("RPC payload khong hop le:", e)

    def _on_subscribe(self, client, userdata, mid, reason_code_list, properties):
        print("========== COREIOT SUBACK ==========")
        print("MID:", mid)
        print("Reason codes:", reason_code_list)

        for reason in reason_code_list:
            if reason.is_failure:
                print("[RPC ERROR] Subscribe that bai!")
            else:
                print("[RPC SUCCESS] Da dang ky nhan RPC!")

    def publish_telemetry(self, data):
        # Lay timestamp
        timestamp = data.get("timestamp")
        if timestamp is None:
            timestamp = int(time.time() * 1000)

        # Khong dua timestamp vao values
        values = data.copy()
        values.pop("timestamp", None)

        message = json.dumps(values)

        # Publish len CoreIoT
        result = self.client.publish("v1/devices/me/telemetry", message, qos=1)

    def publish_rpc_response(self, request_id, result):
        topic = f"v1/devices/me/rpc/response/{request_id}"

        info = self.client.publish(topic, json.dumps(result), qos=1)

        print("Da gui RPC response:", result)
        print("Response topic:", topic)
        print("Message ID:", info.mid)

    def connect(self):
        self.client.connect(CLOUD_BROKER, CLOUD_PORT, 60)
        self.client.loop_start()

    def _on_publish(self, client, userdata, mid, reason_code, properties):
        print("CoreIoT MQTT PUBACK:", "MID =", mid, "| Reason =", reason_code)