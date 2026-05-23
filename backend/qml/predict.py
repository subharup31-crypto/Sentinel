"""
SENTINEL — Dual-Path Prediction Engine

Primary:    RandomForestClassifier (deterministic, sub-millisecond)
Secondary:  Variational Quantum Classifier (experimental quantum validation)

The RF model determines emergency_predicted (the safety-critical Boolean).
The VQC runs in parallel and provides quantum_probability for display/audit.
"""

import os
import numpy as np

# ── Paths ─────────────────────────────────────────────────────────────────────
_BASE = os.path.dirname(__file__)
WEIGHTS_PATH = os.path.join(_BASE, "saved", "weights.npy")
RF_PATH      = os.path.join(_BASE, "saved", "rf_model.pkl")

# ── Feature names (for display) ───────────────────────────────────────────────
FEATURE_NAMES = [
    "weather_risk",
    "social_score",
    "traffic_anomaly",
    "time_of_day",
    "historical_rate",
    "signal_correlation",
]


def _load_rf():
    """Load the RandomForest model. Returns None if not yet trained."""
    try:
        import joblib
        if os.path.exists(RF_PATH):
            return joblib.load(RF_PATH)
    except Exception as e:
        print(f"[QML] RF model load failed: {e}")
    return None


def _load_vqc_weights():
    """Load trained VQC weights. Returns random weights if not yet trained."""
    if os.path.exists(WEIGHTS_PATH):
        return np.load(WEIGHTS_PATH)
    print("[QML] WARNING: No trained weights found. Using random VQC weights.")
    print("[QML] Run: python qml/train.py")
    from qml.model import random_weights
    return random_weights()


# Load models once at import time (module-level singleton)
_rf      = _load_rf()
_weights = _load_vqc_weights()


def run_prediction(signal_data: dict) -> dict:
    """
    Run dual-path prediction on incoming signal data.

    Args:
        signal_data: dict with keys matching FEATURE_NAMES

    Returns:
        Combined prediction dict with both RF and VQC outputs.
        emergency_predicted is always driven by the RF model.
    """
    features = np.array([
        float(signal_data.get("weather_risk",        0.0)),
        float(signal_data.get("social_score",         0.0)),
        float(signal_data.get("traffic_anomaly",      0.0)),
        float(signal_data.get("time_of_day",          0.5)),
        float(signal_data.get("historical_rate",      0.3)),
        float(signal_data.get("signal_correlation",   0.0)),
    ], dtype=np.float64)
    features = np.clip(features, 0.0, 1.0)

    # ── Path 1: Classical RF (primary, always runs) ───────────────────────────
    rf_result = _run_rf(features)

    # ── Path 2: Quantum VQC (secondary, validation) ───────────────────────────
    vqc_result = _run_vqc(features)

    # ── Combine ───────────────────────────────────────────────────────────────
    # RF is authoritative for dispatch decisions
    emergency_predicted = rf_result["rf_prediction"] == 1

    # Ensemble probability (weighted average: RF 70%, VQC 30%)
    ensemble_prob = round(
        0.70 * rf_result["rf_probability"] + 0.30 * vqc_result["vqc_probability"], 4
    )

    return {
        # Primary output (dispatch-critical)
        "emergency_predicted":  emergency_predicted,
        "emergency_probability": ensemble_prob,
        "confidence":           round(abs(ensemble_prob - 0.5) * 2, 4),

        # Classical path
        "rf_probability":  rf_result["rf_probability"],
        "rf_prediction":   rf_result["rf_prediction"],
        "rf_available":    rf_result["rf_available"],

        # Quantum path
        "vqc_probability": vqc_result["vqc_probability"],
        "vqc_prediction":  vqc_result["vqc_prediction"],
        "vqc_confidence":  vqc_result["vqc_confidence"],
        "vqc_raw":         vqc_result["vqc_raw"],

        # Model metadata
        "model_info": {
            "primary":   "RandomForest (n=200, depth=12)",
            "secondary": "VQC (6 qubits, 3 layers, PennyLane)",
            "ensemble":  "weighted 70/30 RF/VQC",
        },
        "input_features": dict(zip(FEATURE_NAMES, features.tolist())),
        "circuit_info": {
            "n_qubits":    6,
            "n_layers":    3,
            "n_parameters": 36,
            "embedding":   "AngleEmbedding (Y)",
            "entanglement": "circular CNOT",
            "gradient":    "parameter-shift rule",
            "backend":     "PennyLane default.qubit",
        },
    }


def _run_rf(features: np.ndarray) -> dict:
    if _rf is None:
        # Graceful degradation: use heuristic if RF not trained yet
        score = float(np.mean(features[[0, 1, 2, 5]]))  # avg of risk-related features
        return {
            "rf_probability": round(score, 4),
            "rf_prediction":  int(score > 0.5),
            "rf_available":   False,
        }
    prob = float(_rf.predict_proba(features.reshape(1, -1))[0, 1])
    return {
        "rf_probability": round(prob, 4),
        "rf_prediction":  int(prob > 0.5),
        "rf_available":   True,
    }


def _run_vqc(features: np.ndarray) -> dict:
    try:
        from qml.model import quantum_circuit
        raw  = float(quantum_circuit(features, _weights))
        prob = (raw + 1.0) / 2.0
        return {
            "vqc_probability": round(prob, 4),
            "vqc_prediction":  int(prob > 0.5),
            "vqc_confidence":  round(abs(prob - 0.5) * 2.0, 4),
            "vqc_raw":         round(raw, 4),
        }
    except Exception as e:
        print(f"[QML] VQC inference failed: {e}")
        return {
            "vqc_probability": 0.0,
            "vqc_prediction":  0,
            "vqc_confidence":  0.0,
            "vqc_raw":         -1.0,
        }
