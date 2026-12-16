"""
Sinh dữ liệu mô phỏng cho dự án TinyML (YoloUNO ESP32-S3):
  timestamp, temperature, air_humidity, soil_raw

Chạy:  python generate_plant_data.py
Kết quả: plant_data.csv
"""
import csv
import math
import random
from datetime import datetime, timedelta

# ============== CẤU HÌNH (chỉnh ở đây) ==============
N_SAMPLES       = 10000
SAMPLE_INTERVAL = 5                 # giây giữa 2 mẫu (mô phỏng, thực tế là 300s)
START_TIME      = datetime(2026, 1, 1, 0, 0, 0)   # đổi thành datetime.now() nếu muốn
SEED            = 42                # đổi/bỏ để mỗi lần chạy ra dữ liệu khác

# Chu kỳ ngày đêm: thực tế 5 phút/mẫu => 1 ngày = 288 mẫu.
# Mô phỏng 5s/mẫu (nhanh gấp 60 lần) => "1 ngày" = 24 phút = 288 mẫu.
# Giữ 288 để tỉ lệ (dự đoán trước 24 mẫu) giống hệt thực tế.
DAY_PERIOD_SAMPLES = 288

TEMP_MIN, TEMP_MAX = 25.0, 35.0
HUM_MIN,  HUM_MAX  = 60.0, 90.0

# Độ ẩm đất (giá trị ADC thô). Mặc định: số CÀNG CAO = CÀNG ẨM
# (tưới nước -> tăng đột ngột, khô dần -> giảm).
# Nếu cảm biến thật của bạn ngược lại / khác dải, chỉ cần đổi các số dưới đây.
SOIL_MIN, SOIL_MAX = 0, 3000        # giới hạn cứng của dữ liệu
SOIL_START         = 2400           # giá trị ban đầu
SOIL_DRY_RATE      = 0.9            # mức giảm trung bình mỗi mẫu (đơn vị raw)
SOIL_WATER_BELOW   = 900            # dưới ngưỡng này thì dễ có "tưới"
SOIL_WATER_PROB    = 0.01           # xác suất tưới/mẫu khi đất đã khô
SOIL_RANDOM_PROB   = 0.0008         # xác suất tưới ngẫu nhiên (mưa, tưới tay...)
SOIL_WATER_TO      = (2200, 2900)   # khoảng giá trị đỉnh sau khi tưới
# ====================================================

random.seed(SEED)


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


def generate():
    rows = []
    t_noise = 0.0
    h_noise = 0.0
    soil = float(SOIL_START)
    soil_target = soil            # giá trị đích khi đang thấm nước
    t_mid, t_amp = (TEMP_MAX + TEMP_MIN) / 2, (TEMP_MAX - TEMP_MIN) / 2
    h_mid, h_amp = (HUM_MAX + HUM_MIN) / 2, (HUM_MAX - HUM_MIN) / 2

    for i in range(N_SAMPLES):
        ts = START_TIME + timedelta(seconds=i * SAMPLE_INTERVAL)

        # Pha trong ngày: 0..1 (0 = nửa đêm, 0.5 = trưa)
        phase = (i % DAY_PERIOD_SAMPLES) / DAY_PERIOD_SAMPLES
        # Nhiệt độ đạt đỉnh ~14h (phase 0.58), thấp nhất ~2h
        day_wave = math.sin(2 * math.pi * (phase - 0.58) + math.pi / 2)  # -1..1

        # Nhiễu có tính tương quan (mượt, không nhảy loạn)
        t_noise = 0.95 * t_noise + random.gauss(0, 0.08)
        h_noise = 0.95 * h_noise + random.gauss(0, 0.25)

        # Nhiệt độ: cao ban ngày
        temp = t_mid + t_amp * 0.9 * day_wave + t_noise
        # Độ ẩm không khí: ngược pha nhiệt độ
        hum = h_mid - h_amp * 0.9 * day_wave + h_noise

        temp = clamp(temp, TEMP_MIN, TEMP_MAX)
        hum = clamp(hum, HUM_MIN, HUM_MAX)

        # ----- Độ ẩm đất -----
        # Nóng -> khô nhanh hơn (0.6x .. 1.4x)
        heat_factor = 0.6 + 0.8 * (temp - TEMP_MIN) / (TEMP_MAX - TEMP_MIN)
        # Càng ẩm càng bay hơi nhanh, càng khô càng chậm lại
        moisture_factor = 0.4 + 0.6 * (soil - SOIL_MIN) / (SOIL_MAX - SOIL_MIN)
        soil -= SOIL_DRY_RATE * heat_factor * moisture_factor + random.gauss(0, 0.3)

        # Sự kiện tưới nước
        if soil_target > soil:
            # nước thấm xuống: tăng rất nhanh (vài mẫu) về giá trị đích
            soil += (soil_target - soil) * 0.5
            if soil_target - soil < 5:
                soil_target = soil
        else:
            dry = soil < SOIL_WATER_BELOW and random.random() < SOIL_WATER_PROB
            lucky = random.random() < SOIL_RANDOM_PROB
            if dry or lucky:
                soil_target = random.uniform(*SOIL_WATER_TO)

        soil = clamp(soil, SOIL_MIN, SOIL_MAX)
        soil_noisy = clamp(soil + random.gauss(0, 3), SOIL_MIN, SOIL_MAX)  # nhiễu ADC

        rows.append((
            ts.strftime("%Y-%m-%d %H:%M:%S"),
            int(round(soil_noisy)),
            round(temp, 2),
            round(hum, 2),
        ))
    return rows


if __name__ == "__main__":
    data = generate()
    with open("dataset/plant_data.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["timestamp", "soil_raw", "temperature", "air_humidity"])
        w.writerows(data)

    soils = [r[1] for r in data]
    temps = [r[2] for r in data]
    hums = [r[3] for r in data]
    print(f"soil_raw    : {min(soils)} .. {max(soils)}")
    print(f"Da tao {len(data)} mau -> plant_data.csv")
    print(f"temperature : {min(temps)} .. {max(temps)}")
    print(f"air_humidity: {min(hums)} .. {max(hums)}")

