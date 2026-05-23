"""
Generate realistic synthetic training data for the QML model.
Features represent real-world emergency signal patterns.
"""

import numpy as np
import random


def generate_training_dataset(n_samples=500):
    """
    Generate synthetic emergency signal training data.

    Features (6 total — maps to 6 qubits):
    0: weather_risk_score      (0-1) — from weather API
    1: social_signal_score     (0-1) — panic keyword density
    2: traffic_anomaly_score   (0-1) — congestion anomaly
    3: time_of_day_normalized  (0-1) — 0=midnight, 0.5=noon
    4: historical_incident_rate(0-1) — zone historical risk
    5: multi_signal_correlation(0-1) — do signals align?

    Label:
    0 = no emergency in next 30 min
    1 = emergency in next 30 min
    """

    X = []
    y = []

    # Negative samples (no emergency) — 70%
    for _ in range(int(n_samples * 0.7)):
        features = [
            random.uniform(0, 0.4),    # low weather risk
            random.uniform(0, 0.3),    # low social signal
            random.uniform(0, 0.35),   # low traffic anomaly
            random.uniform(0, 1),      # any time of day
            random.uniform(0, 0.5),    # moderate historical rate
            random.uniform(0, 0.3),    # low correlation
        ]
        X.append(features)
        y.append(0)

    # Positive samples (emergency) — 30%
    for _ in range(int(n_samples * 0.3)):
        base_risk = random.uniform(0.5, 1.0)
        features = [
            min(1.0, base_risk + random.uniform(-0.2, 0.2)),
            min(1.0, base_risk + random.uniform(-0.15, 0.3)),
            min(1.0, base_risk + random.uniform(-0.25, 0.2)),
            random.uniform(0, 1),
            random.uniform(0.4, 1.0),
            min(1.0, base_risk + random.uniform(0, 0.3)),
        ]
        X.append(features)
        y.append(1)

    combined = list(zip(X, y))
    random.shuffle(combined)
    X, y = zip(*combined)

    return np.array(X), np.array(y)


if __name__ == "__main__":
    import os
    os.makedirs("data", exist_ok=True)
    X, y = generate_training_dataset(500)
    np.save("data/X_train.npy", X)
    np.save("data/y_train.npy", y)
    print(f"Generated {len(X)} samples — {int(sum(y))} positive, {len(y)-int(sum(y))} negative")
