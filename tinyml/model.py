import os
import random
from pathlib import Path

import numpy as np
import pandas as pd
import tensorflow as tf
import joblib
from sklearn.metrics import mean_absolute_error, mean_squared_error

# Tái lập kết quả
SEED = 42
os.environ["PYTHONHASHSEED"] = str(SEED)
random.seed(SEED)
np.random.seed(SEED)
tf.keras.utils.set_random_seed(SEED)

# Đường dẫn và đặc trưng
PREFIX = "TinyML"
Path("models").mkdir(exist_ok=True)
Path("include").mkdir(exist_ok=True)

data = pd.read_csv("dataset/plant_dataset.csv")

feature_columns = [
    "soil_raw_mean", "soil_raw_last", "soil_raw_diff",
    "temperature_mean", "temperature_last", "temperature_diff",
    "air_humidity_mean", "air_humidity_last", "air_humidity_diff"
]

target_columns = ["target_soil", "target_temperature", "target_air_humidity"]

# Kiểm tra dữ liệu
required_columns = (feature_columns + target_columns + ["split"])
missing = [col for col in required_columns
           if col not in data.columns]
if missing:
    raise ValueError(f"Thiếu các cột: {missing}")

# Tách dữ liệu theo split đã tạo ở bước preprocessing
train = data[data["split"] == "train"]
val = data[data["split"] == "validation"]
test = data[data["split"] == "test"]

if len(train) == 0 or len(val) == 0 or len(test) == 0:
    raise ValueError("Train, validation hoặc test đang rỗng.")

# Input features
X_train = train[feature_columns].to_numpy(dtype=np.float32)
X_val = val[feature_columns].to_numpy(dtype=np.float32)
X_test = test[feature_columns].to_numpy(dtype=np.float32)

# 3 output targets
y_train = train[target_columns].to_numpy(dtype=np.float32)
y_val = val[target_columns].to_numpy(dtype=np.float32)
y_test = test[target_columns].to_numpy(dtype=np.float32)

preprocessing = joblib.load("models/preprocessing.pkl")

saved_features = preprocessing["feature_columns"]
saved_targets = preprocessing["target_columns"]

if saved_features != feature_columns:
    raise ValueError("Feature order không khớp preprocessing.pkl")

if saved_targets != target_columns:
    raise ValueError("Target order không khớp preprocessing.pkl")

if preprocessing["horizon"] != 24:
    raise ValueError("Horizon không phải 24 mẫu (2 phút nếu lấy mẫu 5 giây).")

x_scaler = preprocessing["x_scaler"]
y_scaler = preprocessing["y_scaler"]

# Mô hình hồi quy
model = tf.keras.Sequential([
    tf.keras.layers.Input(shape=(len(feature_columns),)),
    tf.keras.layers.Dense(16, activation='relu'),
    tf.keras.layers.Dense(8, activation="relu"),
    tf.keras.layers.Dense(3)
])

model.compile(optimizer="adam", loss="mse", metrics=["mae"])
model.summary()

'''
- Nếu không cải thiện trong 15 epochs liên tiếp, mô hình sẽ dừng 
và khôi phục trọng số.
- EarlyStopping giúp hạn chế huấn luyện quá mức và tiết kiệm thời gian.
'''
early_stop = tf.keras.callbacks.EarlyStopping(
    monitor="val_loss",
    patience=15,
    restore_best_weights=True
)

history = model.fit(
    X_train, y_train,
    validation_data=(X_val, y_val),
    epochs=200,
    batch_size=16,
    callbacks=[early_stop],
    shuffle=True,
    verbose=1
)

# Đánh giá trên tập test
predictions_scaled = model.predict(X_test, verbose=0)
predictions = y_scaler.inverse_transform(predictions_scaled)

y_test_original = y_scaler.inverse_transform(y_test)

mae = mean_absolute_error(y_test_original, predictions,
                          multioutput="raw_values")
rmse = np.sqrt(mean_squared_error(y_test_original, predictions,
                                  multioutput="raw_values"))
print("\n========== TEST RESULTS ==========")

for i, name in enumerate(target_columns):
    print(f"\n{name}")
    print(f"MAE:  {mae[i]:.4f}")
    print(f"RMSE: {rmse[i]:.4f}")

print("\nOutput order:")
print("0: soil_raw")
print("1: temperature (°C)")
print("2: air_humidity (%)")

# Lưu mô hình Keras
model.save(f"models/{PREFIX}.keras")

# Chuyển sang TFLite
converter = tf.lite.TFLiteConverter.from_keras_model(model)
converter.optimizations = [tf.lite.Optimize.DEFAULT]
tflite_model = converter.convert()

tflite_path = f"models/{PREFIX}.tflite"
with open(tflite_path, "wb") as f:
    f.write(tflite_model)

print("TFLite size:", len(tflite_model), "bytes")

# Chuyển TFLite thành header C để nhúng vào firmware
header_path = f"include/{PREFIX}.h"
hex_data = ",\n  ".join(
    ", ".join(f"0x{b:02x}" for b in tflite_model[i:i + 12])
    for i in range(0, len(tflite_model), 12)
)

with open(header_path, "w") as f:
    f.write("#pragma once\n")
    f.write("#include <cstdint>\n\n")
    f.write("const unsigned char model[] = {\n  ")
    f.write(hex_data)
    f.write("\n};\n")
    f.write(f"const unsigned int model_len = {len(tflite_model)};\n")

print("Saved:", header_path)