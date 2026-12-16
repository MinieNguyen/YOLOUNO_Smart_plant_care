import pandas as pd
import numpy as np
import joblib
from pathlib import Path
from sklearn.preprocessing import StandardScaler

Path("models").mkdir(exist_ok=True)
Path("include").mkdir(exist_ok=True)

# Đọc dữ liệu đã làm sạch
df = pd.read_csv("dataset/plant_cleaned.csv")
df["timestamp"] = pd.to_datetime(df["timestamp"])
df = df.sort_values("timestamp").reset_index(drop=True)

sensor_cols = ["soil_raw", "temperature", "air_humidity"]
df[sensor_cols] = df[sensor_cols].apply(pd.to_numeric, errors="coerce")
df = df.dropna(subset=sensor_cols)

target_cols = ["target_soil", "target_temperature", "target_air_humidity"]

# Tạo đặc trưng từ 24 mẫu gần nhất
WINDOW = 24
HORIZON = 24

features = pd.DataFrame(index=df.index)

for col in sensor_cols:
    rolling = df[col].rolling(WINDOW)
    features[f"{col}_mean"] = rolling.mean()
    features[f"{col}_last"] = df[col]
    features[f"{col}_diff"] = df[col] - rolling.mean()

features["timestamp"] = df["timestamp"]

# Mục tiêu: data sensor sau 24 mẫu 
features["target_soil"] = df["soil_raw"].shift(-HORIZON)
features["target_temperature"] = (df["temperature"].shift(-HORIZON))
features["target_air_humidity"] = (df["air_humidity"].shift(-HORIZON))

# Loại các dòng chưa đủ cửa sổ hoặc không có target
features = features.dropna().reset_index(drop=True)

feature_cols = ["soil_raw_mean", "soil_raw_last", "soil_raw_diff",
                "temperature_mean", "temperature_last", "temperature_diff",
                "air_humidity_mean", "air_humidity_last", "air_humidity_diff"]

# Kiểm tra thứ tự và sự tồn tại của cột
assert all(c in features.columns for c in feature_cols)
assert all(c in features.columns for c in target_cols)

# Chia theo thời gian: train 70%, validation 15%, test 15%
n = len(features)
train_end = int(n * 0.70)
val_end = int(n * 0.85)

train = features.iloc[:train_end].copy()
val = features.iloc[train_end:val_end].copy()
test = features.iloc[val_end:].copy()

# scale input features
x_scaler = StandardScaler()
train[feature_cols] = x_scaler.fit_transform(train[feature_cols])
val[feature_cols] = x_scaler.transform(val[feature_cols])
test[feature_cols] = x_scaler.transform(test[feature_cols])

# scale 3 y target 
y_scaler = StandardScaler()
train[target_cols] = y_scaler.fit_transform(train[target_cols])
val[target_cols] = y_scaler.transform(val[target_cols])
test[target_cols] = y_scaler.transform(test[target_cols])

train["split"] = "train"
val["split"] = "validation"
test["split"] = "test"

dataset = pd.concat([train, val, test], ignore_index=True)
dataset.to_csv("dataset/plant_dataset.csv", index=False)

# Lưu scaler và thứ tự feature để dùng lại khi dự đoán
joblib.dump({"x_scaler": x_scaler, "y_scaler": y_scaler,
             "feature_columns": feature_cols,
             "target_columns": target_cols,
             "window": WINDOW, "horizon": HORIZON},
    "models/preprocessing.pkl"
)

print("Đã tạo dataset:", len(dataset), "mẫu")
print("Train:", len(train), "| Validation:", len(val), "| Test:", len(test))

def to_cpp_array(name, values):
    values = ", ".join(f"{x:.9g}f" for x in values)
    return f"static const float {name}[9] = {{{values}}};\n"

with open("include/scaler.h", "w") as f:
    f.write("#pragma once\n\n")

    # 9 input features
    f.write(to_cpp_array("scaler_mean", x_scaler.mean_))
    f.write(to_cpp_array("scaler_scale", x_scaler.scale_))
    f.write("\n")

    # 3 output targets
    f.write(to_cpp_array("target_mean", y_scaler.mean_))
    f.write(to_cpp_array("target_scale", y_scaler.scale_))