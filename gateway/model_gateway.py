import numpy as np
import pandas as pd
import joblib
from sklearn.ensemble import IsolationForest
from pathlib import Path

FEATURES = ["soil_percent", "temperature", "humidity"]

def train_model():
    df = pd.read_csv("dataset/plant_cleaned.csv")

    FEATURES = ["soil_percent", "temperature", "humidity"]

    # Chuyển các feature về kiểu số
    for feature in FEATURES:
        df[feature] = pd.to_numeric(df[feature], errors="coerce")

    # Loại bỏ dòng thiếu dữ liệu
    df = df.dropna(subset=FEATURES)    
    
    # ----- isolation forest -----
    X = df[FEATURES]
    model = IsolationForest(n_estimators=100, contamination=0.05, random_state=42)
    model.fit(X)

    model.feature_bounds_ = {
        feature: {"lower": float(X[feature].quantile(0.01)),
                  "upper": float(X[feature].quantile(0.99)),
                  "median": float(X[feature].median()),
                  "iqr": float(X[feature].quantile(0.75) - X[feature].quantile(0.25)),}
        for feature in FEATURES
    }

    # ----- save model -----
    joblib.dump(model, "models/plant_anomaly.pkl")

    print("Model đã được huấn luyện và lưu")
    print("Features:", model.feature_names_in_)

def load_model():
    return joblib.load("models/plant_anomaly.pkl")


def predict_model(data, model):
    X = pd.DataFrame([{
        "soil_percent": float(data["soil_percent"]),
        "temperature": float(data["temperature"]),
        "humidity": float(data["humidity"])
    }], columns=FEATURES)

    prediction = model.predict(X)[0]
    score = float(model.decision_function(X)[0])

    status = "ANOMALY" if prediction == -1 else "NORMAL"

    suspicious_features = []
    bounds = getattr(model, "feature_bounds_", {})

    for feature in FEATURES:
        value = float(X.iloc[0][feature])
        feature_bounds = bounds.get(feature)

        if not feature_bounds:
            continue

        lower = feature_bounds["lower"]
        upper = feature_bounds["upper"]

        if value < lower:
            reason = f"{feature} thap hon nguong binh thuong ({lower:.2f})"

        elif value > upper:
            reason = f"{feature} cao hon nguong binh thuong ({upper:.2f})"

        else:
            continue

        suspicious_features.append({
            "feature": feature,
            "value": value,
            "usual_range": [lower, upper],
            "reason": reason
        })

    return {
        "ai_status": status,
        "anomaly_score": score,
        "suspicious_features": suspicious_features
    }

if __name__ == "__main__":
    train_model()