import json
import time
import hashlib
from pathlib import Path
import paho.mqtt.client as mqtt
import os
from dotenv import load_dotenv

ENV_FILE = Path(__file__).resolve().parent / ".env"
load_dotenv(ENV_FILE, override=True)

CLIENTID = os.getenv("CLIENTID")
USERNAME = os.getenv("USERNAME")
PASSWORD = os.getenv("PASSWORD")
CLOUD_BROKER = os.getenv("CLOUD_BROKER")
CLOUD_PORT = int(os.getenv("CLOUD_PORT", "1883"))

if not USERNAME:
    raise ValueError("Thieu CoreIoT Access Token trong file .env")

print("CoreIoT configuration:")
print("Broker:", CLOUD_BROKER)
print("Port:", CLOUD_PORT)
print("Client ID:", CLIENTID or "(empty)")
print("Username loaded:", bool(USERNAME))
print("Username length:", len(USERNAME))

CHILD_DEVICE = "Smart_plant_care"

# OTA configuration
OTA_CHUNK_SIZE = 4096
OTA_DIR = Path(__file__).resolve().parent / "ota_firmware"
OTA_STATE_FILE = OTA_DIR / "ota_state.json"

OTA_ATTR_RESPONSE = "v1/devices/me/attributes/response/+"
OTA_ATTR_UPDATE = "v1/devices/me/attributes"
OTA_CHUNK_RESPONSE = "v2/fw/response/+/chunk/+"

OTA_ATTR_REQUEST_ID = 9001

class CoreIoTMQTT:
    def __init__(self, on_rpc, on_ready=None):
        self.on_rpc = on_rpc
        self.on_ready = on_ready
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=CLIENTID)
        self.client.username_pw_set(username=USERNAME, password=PASSWORD)
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message
        self.client.on_publish = self._on_publish
        self.client.on_subscribe = self._on_subscribe

        # OTA state
        self.fw_info = None
        self.ota_file = None
        self.ota_received = 0
        self.ota_chunk_index = 0
        self.ota_request_id = None
        self.ota_downloading = False
        self.ota_hash = None
        self.last_downloaded_version = None
        self.on_firmware_ready = None

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            print("Gateway da ket noi CoreIoT!")
            client.subscribe("v1/devices/me/rpc/request/+", qos=1)
            client.subscribe(OTA_ATTR_RESPONSE, qos=1)
            client.subscribe(OTA_ATTR_UPDATE, qos=1)
            client.subscribe(OTA_CHUNK_RESPONSE, qos=1)
            print("Da subscribe RPC va OTA topics")

            self.request_firmware_attributes()
            if self.on_ready:
                self.on_ready()
        else:
            print("Loi ket noi CoreIoT:", reason_code)

    def _on_message(self, client, userdata, msg):
        topic = msg.topic

        # 1. RPC
        if topic.startswith("v1/devices/me/rpc/request/"):
            try:
                request_id = topic.split("/")[-1]
                data = json.loads(msg.payload.decode("utf-8"))
                print("\n========== COREIOT RPC ==========")
                print("Request ID:", request_id)
                print("Method:", data.get("method"))
                print("Payload:", data)
                self.on_rpc(request_id, data)
            except (ValueError, TypeError) as e:
                print("RPC payload khong hop le:", e)
            return

        # 2. OTA attributes response/update
        if (topic.startswith("v1/devices/me/attributes/response/")
            or topic == OTA_ATTR_UPDATE):
            try:
                data = json.loads(msg.payload.decode("utf-8"))
                self.handle_ota_attributes(data)
            except (ValueError, TypeError) as e:
                print("[OTA] Attribute JSON error:", e)
            return

        # 3. OTA binary chunk
        if topic.startswith("v2/fw/response/"):
            self.handle_firmware_chunk(topic, msg.payload)
            return

    def request_firmware_attributes(self):
        topic = ("v1/devices/me/attributes/request/" + str(OTA_ATTR_REQUEST_ID))
        payload = {"sharedKeys": ("fw_title,fw_version,fw_size,"
                                  "fw_checksum,fw_checksum_algorithm")}
        self.client.publish(topic, json.dumps(payload), qos=1)
        print("[OTA] Requested firmware attributes")

    def load_ota_state(self):
        try:
            if OTA_STATE_FILE.exists():
                with open(OTA_STATE_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
        except Exception as e:
            print("[OTA] Khong doc duoc OTA state:", e)

        return {}


    def save_ota_state(self):
        state = {
            "fw_title": self.fw_info["fw_title"],
            "fw_version": self.fw_info["fw_version"],
            "fw_size": self.fw_info["fw_size"],
            "verified": True
        }

        OTA_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)

        with open(OTA_STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=4)

    def start_firmware_download(self):
        try:
            self.ota_downloading = True
            self.ota_received = 0
            self.ota_chunk_index = 0
            self.ota_request_id = int(time.time() * 1000)

            OTA_DIR.mkdir(parents=True, exist_ok=True)

            safe_title = "".join(c if c.isalnum() or c in "_-" else "_"
                                 for c in self.fw_info["fw_title"])
            filename = (safe_title + "_" + self.fw_info["fw_version"] + ".bin")
            self.ota_file = open(OTA_DIR / filename, "wb")
            algorithm = self.fw_info["fw_checksum_algorithm"].lower()

            if algorithm not in ("sha256", "sha1", "md5"):
                raise ValueError("Checksum algorithm khong ho tro: " + algorithm)
            
            self.ota_hash = hashlib.new(algorithm)
            print("[OTA] Bat dau tai firmware...")
            self.publish_ota_state("DOWNLOADING")
            self.request_firmware_chunk()
        except Exception as e:
            self.fail_ota(str(e))

    def handle_ota_attributes(self, data):
        attrs = data.get("shared", data)

        title = attrs.get("fw_title")
        version = attrs.get("fw_version")

        if not title or not version:
            return

        if self.ota_downloading:
            if (self.fw_info
                    and self.fw_info.get("fw_title") == title
                    and self.fw_info.get("fw_version") == version):
                return

            print("[OTA] Dang tai firmware khac, bo qua thong bao moi")
            return

        try:
            size = int(attrs.get("fw_size", 0))
            checksum = attrs.get("fw_checksum")
            algorithm = str(
                attrs.get("fw_checksum_algorithm", "SHA256")
            ).upper()

            if size <= 0:
                print("[OTA] Firmware size khong hop le")
                return

            if not checksum:
                print("[OTA] Thieu firmware checksum")
                return

            if algorithm.lower() not in ("sha256", "sha1", "md5"):
                print("[OTA] Checksum algorithm khong ho tro:", algorithm)
                return

            # Kiem tra firmware da tai va xac minh truoc do
            state = self.load_ota_state()

            safe_title = "".join(
                c if c.isalnum() or c in "_-" else "_"
                for c in title
            )
            filename = safe_title + "_" + str(version) + ".bin"
            firmware_path = OTA_DIR / filename

            if (
                state.get("fw_title") == title
                and state.get("fw_version") == version
                and state.get("verified") is True
                and firmware_path.exists()
                and firmware_path.stat().st_size == size
            ):
                # Kiem tra lai checksum cua file da luu
                file_hash = hashlib.new(algorithm.lower())

                with open(firmware_path, "rb") as f:
                    for chunk in iter(lambda: f.read(65536), b""):
                        file_hash.update(chunk)

                if file_hash.hexdigest().lower() == str(checksum).lower():
                    print("[OTA] Firmware", version, "da tai va xac minh truoc do.")
                    print("[OTA] Bo qua tai lai firmware.")
                    self.last_downloaded_version = version
                    return

                print("[OTA] File firmware cu sai checksum, se tai lai.")

            self.fw_info = {
                "fw_title": title,
                "fw_version": version,
                "fw_size": size,
                "fw_checksum": str(checksum).lower(),
                "fw_checksum_algorithm": algorithm
            }

            print("\n========== COREIOT OTA ==========")
            print("Firmware title :", title)
            print("Firmware version:", version)
            print("Firmware size  :", size)
            print("Checksum       :", checksum)
            print("Algorithm      :", algorithm)

            self.start_firmware_download()

        except (ValueError, TypeError, OSError) as e:
            print("[OTA] Invalid firmware attributes:", e)

    def request_firmware_chunk(self):
        if not self.ota_downloading:
            return
        topic = ("v2/fw/request/" + str(self.ota_request_id)
                 + "/chunk/" + str(self.ota_chunk_index))
        self.client.publish(topic, str(OTA_CHUNK_SIZE), qos=1)

    def handle_firmware_chunk(self, topic, payload):
        if not self.ota_downloading:
            return
        parts = topic.split("/")
        if len(parts) != 6:
            return
        try:
            request_id = int(parts[3])
            chunk_index = int(parts[5])
        except ValueError:
            return
        if request_id != self.ota_request_id:
            return
        if chunk_index != self.ota_chunk_index:
            print("[OTA] Sai chunk index:", chunk_index)
            self.fail_ota("Unexpected chunk index")
            return
        if len(payload) == 0:
            self.finish_firmware_download()
            return
        try:
            new_size = self.ota_received + len(payload)
            if new_size > self.fw_info["fw_size"]:
                self.fail_ota("Received size exceeds expected size")
                return
            self.ota_file.write(payload)
            self.ota_hash.update(payload)
            self.ota_received = new_size
            progress = (self.ota_received * 100 / self.fw_info["fw_size"])
            print("[OTA] Chunk", chunk_index, "| Received:", self.ota_received,
                "/", self.fw_info["fw_size"], "| Progress:", round(progress, 2), "%")
            self.ota_chunk_index += 1
            self.request_firmware_chunk()
        except Exception as e:
            self.fail_ota(str(e))

    def finish_firmware_download(self):
        try:
            path = self.ota_file.name
            self.ota_file.flush()
            self.ota_file.close()
            self.ota_file = None
            if self.ota_received != self.fw_info["fw_size"]:
                raise ValueError("Firmware size mismatch: " + str(self.ota_received)
                                 + "/" + str(self.fw_info["fw_size"]))
            print("[OTA] Download completed")
            self.publish_ota_state("DOWNLOADED")
            calculated = self.ota_hash.hexdigest().lower()
            expected = self.fw_info["fw_checksum"]
            print("[OTA] Expected checksum:", expected)
            print("[OTA] Calculated checksum:", calculated)
            if calculated != expected:
                raise ValueError("Firmware checksum mismatch")
            print("[OTA] SHA/MD5 verification: PASSED")
            self.publish_ota_state("VERIFIED")
            self.save_ota_state()
            if self.on_firmware_ready:
                self.on_firmware_ready(path, self.fw_info["fw_version"])
            self.last_downloaded_version = (self.fw_info["fw_version"])
            print("[OTA] Firmware saved successfully!")
            print("[OTA] Gateway da nhan firmware thanh cong.")
            self.ota_downloading = False
            self.ota_hash = None
        except Exception as e:
            self.fail_ota(str(e))

    def publish_ota_state(self, state, error=None):
        data = {"fw_state": state}
        if self.fw_info:
            data["fw_title"] = self.fw_info["fw_title"]
            data["fw_version"] = self.fw_info["fw_version"]
        if error:
            data["fw_error"] = str(error)
        self.publish_telemetry(data)
        print("[OTA] Report state:", state)

    def fail_ota(self, error):
        print("[OTA ERROR]", error)
        if self.ota_file:
            try:
                self.ota_file.close()
            except Exception:
                pass
            self.ota_file = None
        self.ota_downloading = False
        self.ota_hash = None
        self.publish_ota_state("FAILED", error)

    def _on_subscribe(self, client, userdata, mid, reason_code_list, properties):
        print("========== COREIOT SUBACK ==========")
        print("MID:", mid)
        print("Reason codes:", reason_code_list)

    def publish_telemetry(self, data):
        message = json.dumps(data)
        result = self.client.publish("v1/devices/me/telemetry", message, qos=1)
        return result

    def publish_rpc_response(self, request_id, result):
        topic = f"v1/devices/me/rpc/response/{request_id}"
        info = self.client.publish(topic, json.dumps(result), qos=1)
        print("Da gui RPC response:", result)
        print("Response topic:", topic)
        print("Message ID:", info.mid)

    def _on_publish(self, client, userdata, mid, reason_code, properties):
        print("CoreIoT MQTT PUBACK:", "MID =", mid, "| Reason =", reason_code)
    
    def connect(self):
        self.client.connect(CLOUD_BROKER, CLOUD_PORT, 60)
        self.client.loop_start()
