# 🌱 Smart Plant Care
 
**Hệ thống giám sát và chăm sóc cây trồng thông minh ứng dụng IoT và TinyML**
 
Trường Đại học Bách Khoa, ĐHQG-HCM

Bài tập lớn môn **Internet of Things (CO3037)** 

Giảng viên hướng dẫn: TS. Lê Trọng Nhân · Lớp L01

Sinh viên thực hiện: **Nguyễn Tâm Như – 2412545**
 
| | |
|---|---|
| Kho mã nguồn | https://github.com/MinieNguyen/YOLOUNO_Smart_plant_care |
| Video demo | https://drive.google.com/file/d/1t0Oqn7cPOE6huOMP_0v2rDAi3we171N5/view?usp=sharing |
| Dashboard CoreIoT (public) | https://app.coreiot.io/dashboard/2e203860-dda2-11f1-a7e4-cd6165f9dcd0?publicId=7364bc10-d14b-11f1-9298-f795494fee72 |
 
---
 
## Mục lục
 
1. [Giới thiệu](#1-giới-thiệu)
2. [Tính năng](#2-tính-năng)
3. [Kiến trúc hệ thống](#3-kiến-trúc-hệ-thống)
4. [Cấu trúc thư mục](#4-cấu-trúc-thư-mục)
5. [Yêu cầu](#5-yêu-cầu)
6. [Cài đặt và cấu hình](#6-cài-đặt-và-cấu-hình)
7. [Chạy hệ thống](#7-chạy-hệ-thống)
8. [Giao thức MQTT và CoreIoT](#8-giao-thức-mqtt-và-coreiot)
9. [Tham số điều khiển](#9-tham-số-điều-khiển)
10. [Cập nhật firmware OTA](#10-cập-nhật-firmware-ota)
11. [Huấn luyện mô hình AI](#11-huấn-luyện-mô-hình-ai)
12. [Chạy mô phỏng khi không có phần cứng](#12-chạy-mô-phỏng-khi-không-có-phần-cứng)
13. [Xử lý sự cố](#13-xử-lý-sự-cố)
14. [Giới hạn của đề tài](#14-giới-hạn-của-đề-tài)
 
---
 
## 1. Giới thiệu
 
Smart Plant Care đo **nhiệt độ, độ ẩm không khí và độ ẩm đất**, dự báo giá trị sau 2 phút bằng **TinyML** chạy ngay trên ESP32-S3, phát hiện dữ liệu bất thường bằng **Isolation Forest** trên Python Gateway, và cho phép giám sát, điều khiển máy bơm ở hai chế độ **AUTO / MANUAL** qua **WebServer** cục bộ hoặc **CoreIoT**. Hệ thống có cảnh báo bằng RuleChain (notification, email, đèn LED) và cập nhật firmware từ xa (**OTA**).
 
## 2. Tính năng
 
- **Thu thập dữ liệu:** DHT20 (I2C) và cảm biến độ ẩm đất (ADC), chu kỳ 5 giây, đổi độ ẩm đất thô sang %.
- **TinyML trên thiết bị:** mạng nơ-ron 9 → 16 → 8 → 3, dùng 24 mẫu gần nhất (2 phút) để dự đoán nhiệt độ, độ ẩm không khí, độ ẩm đất sau 2 phút.
- **IoT Gateway (Python):** tổng hợp dữ liệu, chạy Isolation Forest, gửi telemetry lên CoreIoT, nhận RPC và phân phối lệnh cho thiết bị.
- **Điều khiển bơm:** AUTO (theo ngưỡng độ ẩm đất) và MANUAL (nút WATERING). Gateway là nơi duy nhất quyết định chế độ và lệnh bơm nên web và CoreIoT luôn đồng bộ.
- **WebServer trên ESP32-S3:** hiển thị dữ liệu, dự đoán, biểu đồ 30 mẫu gần nhất, cảnh báo; điều khiển chế độ và bơm.
- **CoreIoT:** dashboard giám sát/điều khiển, RuleChain bốn điều kiện cảnh báo, notification và email.
- **Cảnh báo tại thiết bị:** NeoPixel (v1.0.1) hoặc NeoPixel + 4 LED RGB qua 74HC595 (v1.0.2).
- **OTA:** CoreIoT → Gateway → ESP32 qua MQTT, có kiểm tra checksum/MD5 và xác nhận từng khối.
 
## 3. Kiến trúc hệ thống
 
```mermaid
flowchart TB
    CoreIoT["CoreIoT<br/>Dashboard · RuleChain · Notification · OTA"]
    GW["Python Gateway (PC)<br/>Isolation Forest · điều khiển tưới · cầu nối OTA"]
    MQ[("Mosquitto :1883")]
    ESP["ESP32-S3 (YoloUNO)<br/>TinyML · WebServer · điều khiển bơm"]
    S["DHT20 · cảm biến độ ẩm đất"]
    A["Bơm mini · NeoPixel · LED RGB (74HC595) · LCD"]
    B["Trình duyệt"]
 
    CoreIoT <-->|MQTT| GW
    GW <--> MQ
    MQ <-->|MQTT| ESP
    ESP --- S
    ESP --- A
    B -->|HTTP| ESP
```
 
Lệnh từ web và từ CoreIoT đều đi qua Gateway: ESP32 chỉ gửi *yêu cầu*, Gateway quyết định rồi mới gửi lệnh xuống bơm.
 
## 4. Cấu trúc thư mục
 
```
YOLOUNO_Smart_plant_care/
├── dataset/              # dữ liệu huấn luyện
├── gateway/              # IoT Gateway (Python)
│   ├── .env              # thông tin CoreIoT (KHÔNG đưa lên GitHub)
│   ├── all_mqtt.py       # điều phối chính
│   ├── auto_pump.py      # bộ điều khiển tưới AUTO/MANUAL
│   ├── model_gateway.py  # Isolation Forest (huấn luyện + suy luận)
│   ├── mqtt_coreiot.py   # kết nối CoreIoT, RPC, tải firmware
│   ├── mqtt_firmware.py  # kết nối Mosquitto cục bộ
│   └── ota_sender.py     # gửi firmware xuống ESP32
├── include/              # header firmware (TinyML.h, scaler.h, credential.h, ...)
├── lib/                  # DHT20, LCD, PUMP, SOIL
├── models/               # mô hình đã huấn luyện (plant_anomaly.pkl, ...)
├── simulate/             # chương trình mô phỏng
├── src/                  # firmware ESP32-S3
|   ├── global.cpp                   
|   ├── main.cpp
|   ├── mainserver.cpp
|   ├── sensor_monitor.cpp
|   ├── TinyML.cpp
├── tinyml/               # chuỗi công cụ dữ liệu và huấn luyện TinyML
├── docs/                 # hình ảnh, tài liệu
├── platformio.ini
├── .gitignore
└── README.md
```
 
## 5. Yêu cầu
 
**Phần cứng**
 
- Bo mạch YOLO UNO (ESP32-S3)
- Cảm biến DHT20 và cảm biến độ ẩm đất
- Máy bơm mini 5 V và module đóng ngắt 2 kênh
- IC 74HC595 và LED RGB (tùy chọn, cho phiên bản v1.0.2)
- LCD I2C (tùy chọn)
- Máy tính chạy Gateway và Mosquitto, cùng mạng Wi-Fi với ESP32
 
**Phần mềm**
 
- Visual Studio Code + PlatformIO IDE (nền tảng `espressif32`, board `yolo_uno`, Arduino Framework)
- Python 3.10 trở lên (khuyến nghị)
- Eclipse Mosquitto 2.x
- Tài khoản CoreIoT
 
**Sơ đồ chân (theo mã nguồn)**
 
| Thành phần | Chân |
|---|---|
| Module bơm, kênh 1 / kênh 2 | GPIO7 / GPIO6 |
| 74HC595 (SER / SRCLK / RCLK) | GPIO8 / GPIO9 / GPIO10 |
| NeoPixel trên board | GPIO45 |
| DHT20, LCD | I2C |
| Cảm biến độ ẩm đất | ADC, xem `lib/SOIL/soil_sensor.h` |
 
## 6. Cài đặt và cấu hình
 
### Bước 1. Tải mã nguồn
 
```bash
git clone https://github.com/MinieNguyen/YOLOUNO_Smart_plant_care
cd YOLOUNO_Smart_plant_care
```
 
### Bước 2. Cấu hình Wi-Fi và địa chỉ MQTT cho firmware
 
Sao chép `include/credential.example.h` thành `include/credential.h` rồi điền thông tin:
 
```cpp
#pragma once
#define WIFI_SSID     "ten_wifi"
#define WIFI_PASSWORD "mat_khau_wifi"
#define MQTT_SERVER   "192.168.1.10"   // IP máy tính chạy Mosquitto và Gateway
```
 
### Bước 3. Cấu hình CoreIoT cho Gateway
 
1. Trên CoreIoT, tạo thiết bị (ví dụ `Smart_plant_care`) và đặt xác thực **MQTT Basic** (Client ID, User Name, Password).
2. Sao chép `gateway/.env.example` thành `gateway/.env` rồi điền:
 
```ini
CLIENTID=<client id>
USERNAME=<user name của MQTT Basic>
PASSWORD=<password>
CLOUD_BROKER=<địa chỉ MQTT broker của CoreIoT>
CLOUD_PORT=1883
```
 
> Giữ nguyên tên biến `USERNAME`. Windows có sẵn biến môi trường cùng tên, Gateway dùng `load_dotenv(override=True)` để giá trị trong `.env` được ưu tiên.
 
3. Import dashboard và RuleChain từ thư mục `coreiot/` (xem mục [8](#8-giao-thức-mqtt-và-coreiot)), rồi gắn lại vào đúng thiết bị.
 
### Bước 5. Cấu hình Mosquitto
 
Mosquitto 2.x mặc định chỉ nhận kết nối từ chính máy chạy broker, nên cần cho phép ESP32 kết nối. Tạo `mosquitto.conf`:
 
```
listener 1883
allow_anonymous true
```
 
```bash
mosquitto -c mosquitto.conf -v
```
 
> ⚠️ Cấu hình này không có xác thực, chỉ dùng trong mạng LAN tin cậy.
 
## 7. Chạy hệ thống
 
Thứ tự khởi động:
 
**1. Biên dịch và nạp firmware** (kết nối YOLO UNO qua USB):
 
```bash
pio run -t upload          # thêm -e <tên_env> nếu platformio.ini có nhiều môi trường
pio device monitor -b 115200
```
 
**2. Chạy Mosquitto** (xem Bước 5).
 
**3. Chạy Gateway** (tại thư mục gốc dự án):
 
```bash
py -m gateway.all_mqtt     # Linux/macOS: python -m gateway.all_mqtt
```
 
**4. Kiểm tra:**
 
- Serial Monitor hiện banner phiên bản firmware, `[MQTT] connected` và địa chỉ WebServer.
- Mở `http://<IP của ESP32>` để xem WebServer.
- Dashboard CoreIoT cập nhật dữ liệu mỗi 5 giây.
- Chuyển AUTO/MANUAL ở web, CoreIoT đổi theo (và ngược lại).
- Dự đoán TinyML xuất hiện sau khoảng 2 phút (đủ 24 mẫu).
 
## 8. Giao thức MQTT và CoreIoT
 
**Mạng cục bộ (Mosquitto, cổng 1883)**
 
| Topic | Hướng | Nội dung |
|---|---|---|
| `plant/sensor` | ESP32 → Gateway | Dữ liệu cảm biến và dự đoán, mỗi 5 giây |
| `plant/ai` | Gateway → ứng dụng cục bộ | Kết quả AI kèm dữ liệu cảm biến |
| `plant/pump/cmd` | Gateway → ESP32 | Lệnh bơm `{request_id, pump}` |
| `plant/pump/ack` | ESP32 → Gateway | Xác nhận `{request_id, success, pump}` |
| `plant/pump/mode/cmd` | Web (ESP32) → Gateway | Yêu cầu đổi chế độ `{mode}` |
| `plant/pump/mode/status` | Gateway → ESP32 | Chế độ hiện tại (retained) |
| `plant/pump/web_cmd` | Web (ESP32) → Gateway | Yêu cầu bơm từ web `{pump}` |
| `plant/alarm/status` | Gateway → ESP32 | Mảng 4 bool `[AI, SOIL, TEMP, HUM]` |
| `plant/ota/start`, `chunk`, `end` | Gateway → ESP32 | Truyền firmware |
| `plant/ota/ack` | ESP32 → Gateway | Xác nhận từng bước OTA |
 
**CoreIoT**
 
- **Telemetry:** `temperature`, `humidity`, `soil_raw`, `soil_percent`, các khóa `predicted_*`, `ai_status`, `anomaly_score`, `suspicious_features`, `pump_auto`, `pump_mode`, `pump_state`, `pump_status`, `fw_state`.
- **RPC (CoreIoT → Gateway):**
  - `getAutoPump` – đọc chế độ hiện tại.
  - `setAutoPump` – tham số boolean, đổi chế độ.
  - `setPump` – tham số boolean, bật/tắt bơm (chỉ ở MANUAL).
  - `updateAlarmStatus` – `{alarm_index, active, cycle_id}`, do RuleChain gửi.
- **RuleChain:** bốn điều kiện cảnh báo
  - AI báo bất thường (`ai_status = ANOMALY`)
  - Độ ẩm đất < 30 %
  - Nhiệt độ > 35 °C
  - Độ ẩm không khí < 40 %
- **Dashboard:** công tắc AUTO/MANUAL đọc `pump_auto` theo **time series** (không dùng RPC `getAutoPump` làm nguồn cập nhật) và gửi RPC `setAutoPump`; nút WATERING gửi `setPump`.
 
## 9. Tham số điều khiển
 
| Tham số | Giá trị | Ý nghĩa |
|---|---|---|
| Ngưỡng tưới tự động | 50 % | Độ ẩm đất ≤ ngưỡng thì bật bơm (AUTO) |
| Tưới thủ công | 5 giây | Tự tắt sau khi bấm WATERING |
| Thời gian tối đa ở AUTO | 30 giây | Cắt bơm dù chưa đạt ngưỡng |
| Chờ ACK | 5 giây | Quá hạn thì Gateway gửi lệnh tắt |
| Chờ cảnh báo của RuleChain | 2 giây | Mỗi chu kỳ cảm biến |
| Giới hạn an toàn trên ESP32 | 35 giây | Bơm tự tắt kể cả khi không nhận lệnh |
 
Quy tắc: chuyển từ AUTO sang MANUAL sẽ dừng bơm đang chạy; lệnh bơm bị từ chối khi đang AUTO hoặc đang OTA.
 
## 10. Cập nhật firmware OTA
 
1. Tăng `FIRMWARE_VERSION` trong `src/main.cpp`, rồi build bằng PlatformIO.
2. Lấy tệp `.pio/build/<env>/firmware.bin`.
3. Trên CoreIoT, vào *Packages repository*, tạo gói **Firmware** (tiêu đề, phiên bản trùng `FIRMWARE_VERSION`, tải tệp lên).
4. Gán gói cho thiết bị (*Assigned firmware*).
5. Gateway tự tải về, kiểm tra checksum, rồi gửi xuống ESP32 theo từng khối 1024 byte (mỗi khối có ACK). ESP32 kiểm tra MD5, ghi flash và khởi động lại.
6. Trạng thái `fw_state` (`DOWNLOADING` → `DOWNLOADED` → `VERIFIED` → `UPDATING` → `UPDATED` hoặc `FAILED`) hiện trên CoreIoT.
 
> Gateway **bỏ qua phiên bản đã tải và xác minh trước đó**, nên mỗi lần thử OTA cần một số phiên bản mới. Thiết bị chưa tự quay về bản cũ nếu firmware mới lỗi, khi đó cần nạp lại qua USB.
 
## 11. Huấn luyện mô hình AI
 
Dữ liệu huấn luyện trong dự án là **dữ liệu mô phỏng** (10.000 mẫu, chu kỳ 5 giây), xem mục [14](#14-giới-hạn-của-đề-tài).
 
**TinyML (thư mục `tinyml/`):** sinh/làm sạch dữ liệu → tạo đặc trưng và chuẩn hóa → huấn luyện → xuất `TinyML.h` (mô hình) và `scaler.h` (tham số chuẩn hóa) vào `include/`. Dữ liệu chia theo thời gian 70/15/15, kết quả đánh giá bằng MAE và RMSE. Chạy các tệp `data_*.py` và `model.py` theo thứ tự trên, tại thư mục gốc dự án.
 
**Isolation Forest (Gateway):**
 
```bash
py -m gateway.model_gateway
```
 
Lệnh này đọc `dataset/plant_cleaned.csv` (các cột `soil_percent`, `temperature`, `humidity`) và lưu `models/plant_anomaly.pkl`. Gateway nạp tệp này một lần khi khởi động.
 
## 12. Xử lý sự cố
 
| Hiện tượng | Nguyên nhân thường gặp và cách xử lý |
|---|---|
| Gateway báo `Thieu CoreIoT Access Token trong file .env` | Chưa tạo `gateway/.env` hoặc thiếu biến `USERNAME` |
| ESP32 không kết nối được MQTT | Mosquitto chưa cho phép kết nối từ xa (xem Bước 5), sai `MQTT_SERVER`, hoặc tường lửa chặn cổng 1883 |
| Nút trên web đổi nhưng công tắc CoreIoT đứng yên | Widget đang lấy trạng thái bằng RPC. Đổi *Initial state* sang đọc time series `pump_auto` |
| Bơm ấm lên nhưng không đẩy nước | Ngâm hẳn thân bơm, đuổi bọt khí; cấp nguồn từ củ sạc 5 V đủ dòng |
| Bơm không chạy khi bấm nút | Kiểm tra chân `PUMP_CH1_PIN` / `PUMP_CH2_PIN` trong `lib/PUMP/pump_control.cpp` và cổng cắm của module |
| LED bật theo bơm | Nhiễu và sụt áp khi bơm chạy: cấp nguồn bơm riêng, thêm tụ lọc gần VCC của 74HC595, nối chân SRCLR lên 3,3 V và OE xuống GND |
| OTA không chạy lại | Cần đặt số phiên bản mới trên CoreIoT |
| `AI status` luôn là `ANOMALY` | Dữ liệu thực nằm ngoài vùng của dữ liệu huấn luyện (ví dụ độ ẩm không khí). Huấn luyện lại bằng dữ liệu phù hợp môi trường |
 
## 13. Giới hạn của đề tài
 
- **Dữ liệu huấn luyện là dữ liệu mô phỏng**, do đó kết quả của TinyML và Isolation Forest chưa phản ánh độ chính xác trên môi trường thật.
- Hệ thống có **một node ESP32-S3**, chưa mở rộng thành nhiều node.
- **Chưa thực hiện** giao diện giám sát trên Gateway (T10) và đồng bộ Gateway CoreIoT với Gateway local (T15).
- Kết nối MQTT cục bộ **chưa xác thực**; OTA **chưa có cơ chế quay về bản cũ**.
- Các kết quả thử nghiệm mang tính quan sát, chưa phải đo kiểm chính thức (xem Chương 4 của báo cáo).
 
---
 
_Dự án phục vụ mục đích học tập._
 