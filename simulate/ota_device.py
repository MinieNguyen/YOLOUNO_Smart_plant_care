"""ESP32 gia cho OTA: nhan file, kiem tra kich thuoc va MD5. TAT ESP32 that khi chay."""
import hashlib
import json
import paho.mqtt.client as mqtt

size, md5, data, index = 0, "", bytearray(), 0

def ack(client, status, message=""):
    client.publish("plant/ota/ack", json.dumps({"status": status, "message": message,
                   "chunk_index": index, "received_size": len(data)}))

def on_message(client, userdata, msg):
    global size, md5, data, index
    if msg.topic == "plant/ota/start":
        info = json.loads(msg.payload)
        size, md5, data, index = info["size"], info["md5"], bytearray(), 0
        print("Bat dau, size =", size)
        ack(client, "STARTED")
    elif msg.topic == "plant/ota/chunk":
        data += msg.payload
        index += 1
        ack(client, "CHUNK_OK")
    elif msg.topic == "plant/ota/end":
        ok = len(data) == size and hashlib.md5(data).hexdigest() == md5
        print("Ket qua:", "DUNG" if ok else "SAI")
        ack(client, "UPDATED" if ok else "ERROR")

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="fake_ota_device")
client.on_connect = lambda c, *a: c.subscribe(
    [("plant/ota/start", 0), ("plant/ota/chunk", 0), ("plant/ota/end", 0)])
client.on_message = on_message
client.connect("localhost", 1883, 60)
print("Fake OTA device dang chay...")
client.loop_forever()