import hashlib
import json
import queue
import sys
import threading
from pathlib import Path

CHUNK_SIZE = 1024  # phai nho hon buffer 2048 cua ESP32

class OtaSender:
    def __init__(self, publish):
        self.publish = publish
        self.acks = queue.Queue()
        self.lock = threading.Lock()

    def handle_ack(self, data):
        self.acks.put(data)

    def _step(self, topic, payload, expected, received, timeout=15):
        self.publish("plant/ota/" + topic, payload, qos=1)
        try:
            ack = self.acks.get(timeout=timeout)
        except queue.Empty:
            raise RuntimeError(f"Qua thoi gian cho {expected}")
        if ack.get("status") != expected or ack.get("received_size") != received:
            raise RuntimeError(f"ESP32 tra ve: {ack}")

    def send(self, path, version=""):
        if not self.lock.acquire(blocking=False):
            print("[OTA] Dang gui firmware khac")
            return False
        try:
            image = Path(path).read_bytes()
            self.acks = queue.Queue()  # bo ACK cu
            start = {"size": len(image), "version": version,
                     "md5": hashlib.md5(image).hexdigest()}
            self._step("start", json.dumps(start), "STARTED", 0)
            sent = 0
            for i in range(0, len(image), CHUNK_SIZE):
                chunk = image[i:i + CHUNK_SIZE]
                sent += len(chunk)
                self._step("chunk", chunk, "CHUNK_OK", sent)
                if (i // CHUNK_SIZE) % 100 == 0 or sent == len(image):
                    print(f"[OTA] {sent * 100 // len(image)}%")
            self._step("end", "{}", "UPDATED", sent, timeout=30)
            print("[OTA] ESP32 da cap nhat xong")
            return True
        except (OSError, RuntimeError) as e:
            print("[OTA] That bai:", e)
            return False
        finally:
            self.lock.release()

def main():
    import paho.mqtt.client as mqtt
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    ready = threading.Event()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="ota_sender")
    sender = OtaSender(client.publish)
    client.on_connect = lambda c, *a: c.subscribe("plant/ota/ack", qos=1)
    client.on_subscribe = lambda *a: ready.set()
    client.on_message = lambda c, u, m: sender.handle_ack(json.loads(m.payload))
    client.connect("localhost", 1883, 60)
    client.loop_start()
    ok = ready.wait(5) and sender.send(sys.argv[1])
    client.loop_stop()
    client.disconnect()
    sys.exit(0 if ok else 1)

if __name__ == "__main__":
    main()
