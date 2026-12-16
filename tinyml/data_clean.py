from pathlib import Path

import numpy as np
import pandas as pd

# ============== CẤU HÌNH ==============
INPUT_PATH  = "dataset/plant_data.csv"
OUTPUT_PATH = "dataset/plant_cleaned.csv"

# Giới hạn hợp lệ của cảm biến thật (ngoài khoảng này coi là lỗi đọc)
VALID_RANGE = {
    "temperature":  (0.0, 60.0),
    "air_humidity": (0.0, 100.0),
    "soil_raw":     (0, 4095),     # ADC 12-bit của ESP32-S3; đổi theo cảm biến
}

# Ngưỡng nhảy giữa 2 mẫu liên tiếp để coi là "gai" nhiễu
SPIKE_THRESHOLD = {
    "temperature":  3.0,    # °C
    "air_humidity": 10.0,   # %
    "soil_raw":     400,    # raw (nhỏ hơn mức nhảy khi tưới nước ~1000+)
}

MAX_INTERP_GAP = 12   # nội suy tối đa 12 mẫu liên tiếp (12*5s = 1 phút). Dài hơn thì bỏ.

# Tên cột khác có thể gặp -> tên chuẩn
ALIASES = {
    "time": "timestamp", "datetime": "timestamp", "date": "timestamp",
    "temp": "temperature", "temperature_c": "temperature",
    "humidity": "air_humidity", "air_hum": "air_humidity", "hum": "air_humidity",
    "soil": "soil_raw", "soil_moisture": "soil_raw", "soil_adc": "soil_raw",
}
# ======================================

SENSOR_COLS = ["soil_raw", "temperature", "air_humidity"]
OUT_COLS = ["timestamp"] + SENSOR_COLS


def load(path):
    df = pd.read_csv(path, encoding="utf-8-sig", sep=None, engine="python")
    df.columns = [str(c).strip().lower() for c in df.columns]
    df = df.rename(columns=ALIASES)
    missing = [c for c in OUT_COLS if c not in df.columns]
    if missing:
        raise SystemExit(
            f"Thiếu cột {missing}. Các cột hiện có: {df.columns.tolist()}"
        )
    return df[OUT_COLS].copy()


def remove_spikes(s, thr):
    """Gai 1 mẫu: nhảy mạnh so với mẫu trước VÀ mẫu sau, nhưng mẫu trước/sau gần nhau."""
    prev, nxt = s.shift(1), s.shift(-1)
    glitch = (
        ((s - prev).abs() > thr)
        & ((s - nxt).abs() > thr)
        & ((prev - nxt).abs() < thr / 2)
    )
    return s.mask(glitch), int(glitch.sum())


def main():
    report = {}

    df = load(INPUT_PATH)
    report["Số dòng ban đầu"] = len(df)

    # --- timestamp ---
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
    bad_ts = int(df["timestamp"].isna().sum())
    df = df.dropna(subset=["timestamp"]).sort_values("timestamp")
    report["Dòng timestamp lỗi (đã bỏ)"] = bad_ts

    dup = int(df["timestamp"].duplicated().sum())
    df = df.drop_duplicates(subset="timestamp", keep="last").reset_index(drop=True)
    report["Dòng trùng timestamp (đã bỏ)"] = dup

    # --- ép kiểu số + giới hạn vật lý ---
    for col in SENSOR_COLS:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    report["Giá trị không phải số"] = int(df[SENSOR_COLS].isna().sum().sum())

    out_of_range = 0
    for col, (lo, hi) in VALID_RANGE.items():
        bad = (df[col] < lo) | (df[col] > hi)
        out_of_range += int(bad.sum())
        df.loc[bad, col] = np.nan
    report["Giá trị ngoài giới hạn"] = out_of_range

    # --- gai nhiễu ---
    spikes = 0
    for col in SENSOR_COLS:
        df[col], n = remove_spikes(df[col], SPIKE_THRESHOLD[col])
        spikes += n
    report["Gai nhiễu bị loại"] = spikes

    # --- lưới thời gian đều + nội suy lỗ ngắn ---
    step = df["timestamp"].diff().median()
    full_index = pd.date_range(df["timestamp"].iloc[0], df["timestamp"].iloc[-1], freq=step)
    df = df.set_index("timestamp").reindex(full_index)
    df.index.name = "timestamp"
    report["Chu kỳ lấy mẫu phát hiện"] = str(step)
    report["Mẫu thiếu (trước nội suy)"] = int(df[SENSOR_COLS].isna().any(axis=1).sum())

    df[SENSOR_COLS] = df[SENSOR_COLS].interpolate(
        method="time", limit=MAX_INTERP_GAP, limit_area="inside"
    )
    before = len(df)
    df = df.dropna(subset=SENSOR_COLS)
    report["Mẫu bỏ vì lỗ hổng quá dài"] = before - len(df)

    # --- ghi file ---
    df = df.reset_index()
    df["soil_raw"] = df["soil_raw"].round().astype(int)
    df["temperature"] = df["temperature"].round(2)
    df["air_humidity"] = df["air_humidity"].round(2)
    df = df[OUT_COLS]

    Path(OUTPUT_PATH).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUTPUT_PATH, index=False)
    report["Số dòng sau làm sạch"] = len(df)

    # cảnh báo nếu còn khoảng trống thời gian (ảnh hưởng cửa sổ 24 mẫu)
    gaps = int((df["timestamp"].diff() > step * 1.5).sum())
    report["Số chỗ đứt quãng còn lại"] = gaps

    print("===== BÁO CÁO LÀM SẠCH =====")
    for k, v in report.items():
        print(f"{k:35s}: {v}")
    print(f"\nĐã ghi {OUTPUT_PATH}")
    if gaps:
        print("Lưu ý: còn chỗ đứt quãng, các cửa sổ 24 mẫu đi qua đó sẽ kém chính xác.")


if __name__ == "__main__":
    main()