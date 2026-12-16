import serial
import csv
import time
import math
from datetime import datetime
from pathlib import Path

def log_data(port="COM5", baudrate=115200, duration=3600):
    raw_path = Path("dataset/plant_data.csv")
    clean_path = Path("dataset/plant_cleaned.csv")
    raw_path.parent.mkdir(parents=True, exist_ok=True)

    headers = ["timestamp", "soil_raw", "temperature", "air_humidity"]    

    with serial.Serial(port, baudrate, timeout=1) as ser, \
        open(raw_path, "a", newline="") as raw_f, \
        open(clean_path, "a", newline="") as clean_f:

        raw = csv.writer(raw_f)
        clean = csv.writer(clean_f)

        if raw_path.stat().st_size == 0:
            raw.writerow(headers)
        if clean_path.stat().st_size == 0:
            clean.writerow(headers)

        start = __import__("time").time()

        while __import__("time").time() - start < duration:
            line = ser.readline().decode(errors="ignore").strip()
            values = line.split(",")

            if len(values) != 3:
                continue

            try:
                soil = int(values[0])
                temp = float(values[1])
                humidity = float(values[2])
            except ValueError:
                continue

            row = [datetime.now().isoformat(), soil, temp, humidity]

            raw.writerow(row)
            raw_f.flush()

            if all(math.isfinite(x) for x in [soil, temp, humidity]):
                clean.writerow(row)
                clean_f.flush()

log_data()