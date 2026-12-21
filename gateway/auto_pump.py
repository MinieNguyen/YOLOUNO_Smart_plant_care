import time
import uuid

class IrrigationController:
    def __init__(
        self,
        send_pump_command,
        threshold=50,
        max_pump_seconds=30
    ):
        self.send_pump_command = send_pump_command

        self.auto_mode = False
        self.pump_state = False
        self.pending_id = None

        self.threshold = threshold
        self.manual_seconds = 5
        self.max_pump_seconds = max_pump_seconds

        self.manual_watering = False
        self.stop_requested = False
        self.started_at = None
        self.stop_at = None

        self.ack_timeout = 5
        self.pending_since = None
        

    def set_mode(self, mode):
        was_auto = self.auto_mode
        self.auto_mode = mode
        if was_auto and not mode:
            # Rời AUTO: MANUAL đóng vai trò nút dừng bơm
            self.manual_watering = False
            self.stop_at = None
            self.stop_requested = True
        elif mode:
            self.stop_requested = False
        print("Irrigation mode:", self.auto_mode)

    def send_command(self, state, request_id=None):
        if self.pending_id is not None:
            return False

        if self.pump_state == state:
            return False

        request_id = str(request_id or uuid.uuid4())

        self.pending_id = request_id
        self.pending_since = time.monotonic()

        self.send_pump_command({
            "request_id": request_id,
            "pump": state
        })

        return True

    def manual_start(self, request_id):
        if self.auto_mode or self.manual_watering:
            return False

        if not self.send_command(True, request_id):
            return False

        self.manual_watering = True
        return True
    
    def update_sensor(self, data):        
        if not self.auto_mode:
            return

        soil = data.get("soil_percent")
        ai_status = data.get("ai_status")

        if not isinstance(soil, (int, float)):
            return

        if not self.pump_state and soil <= self.threshold:
            self.send_command(True)

        elif self.pump_state and soil > self.threshold:
            self.send_command(False)

    def handle_ack(self, data):
        request_id = str(data.get("request_id"))

        if request_id != self.pending_id:
            return False

        self.pending_id = None

        if not data.get("success") or not isinstance(data.get("pump"), bool):
            self.manual_watering = False
            self.stop_at = None
            return False

        self.pump_state = data["pump"]

        if self.pump_state:
            self.started_at = time.monotonic()

            if self.manual_watering:
                self.stop_at = (
                    self.started_at + self.manual_seconds
                )
        else:
            self.started_at = None
            self.stop_at = None
            self.manual_watering = False

        return True

    def check_timeout(self):
        now = time.monotonic()
        if self.stop_requested:
            if self.pending_id is None:
                if self.pump_state:
                    self.send_command(False)   # thử lại cho đến khi có ACK
                else:
                    self.stop_requested = False
            return

        # Tự tắt sau khi tưới MANUAL
        if self.manual_watering and self.stop_at is not None:
            if now >= self.stop_at:
                self.send_command(False)
                return

        # Giới hạn thời gian chạy AUTO
        if (
            self.auto_mode
            and self.pump_state
            and self.started_at is not None
            and now - self.started_at >= self.max_pump_seconds
        ):
            self.send_command(False)

    def check_ack_timeout(self):
        if self.pending_id is None:
            return None
        if time.monotonic() - self.pending_since < self.ack_timeout:
            return None

        expired_id = self.pending_id
        self.pending_id = None
        self.manual_watering = False
        self.stop_at = None

        # Không rõ bơm đang bật hay tắt: coi như đang bật và gửi OFF
        self.pump_state = True
        self.send_command(False)
        return expired_id