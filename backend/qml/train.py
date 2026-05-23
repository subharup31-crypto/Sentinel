"""
SENTINEL — Dual-Path ML Training Script

Trains both:
  1. RandomForestClassifier — deterministic, production-grade primary trigger
  2. Variational Quantum Classifier (VQC) — experimental quantum validation layer

Run before starting the server:
  cd backend && python qml/train.py
"""

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import numpy as np
import json, time, joblib
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score, precision_score, recall_score,
    f1_score, roc_auc_score, confusion_matrix,
)
from sklearn.model_selection import train_test_split

import pennylane as qml
from pennylane import numpy as pnp

from qml.model import quantum_circuit, WEIGHT_SHAPE, N_QUBITS, N_LAYERS, random_weights
from qml.data.generate_training_data import generate_training_dataset

SAVE_DIR = os.path.join(os.path.dirname(__file__), "saved")
WEIGHTS_PATH = os.path.join(SAVE_DIR, "weights.npy")
RF_PATH      = os.path.join(SAVE_DIR, "rf_model.pkl")
HISTORY_PATH = os.path.join(SAVE_DIR, "training_history.json")

os.makedirs(SAVE_DIR, exist_ok=True)


# ─────────────────────────────────────────────────────────────────────────────
# 1. Classical RandomForest — Primary Production Model
# ─────────────────────────────────────────────────────────────────────────────

def train_random_forest(X_train, y_train, X_test, y_test):
    print("\n" + "="*50)
    print("Phase 1: Classical RandomForest (Primary Model)")
    print("="*50)

    rf = RandomForestClassifier(
        n_estimators=200,
        max_depth=12,
        min_samples_leaf=2,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1,
    )
    rf.fit(X_train, y_train)

    y_pred = rf.predict(X_test)
    y_prob = rf.predict_proba(X_test)[:, 1]

    metrics = {
        "accuracy":  round(accuracy_score(y_test, y_pred), 4),
        "precision": round(precision_score(y_test, y_pred, zero_division=0), 4),
        "recall":    round(recall_score(y_test, y_pred, zero_division=0), 4),
        "f1":        round(f1_score(y_test, y_pred, zero_division=0), 4),
        "roc_auc":   round(roc_auc_score(y_test, y_prob), 4),
        "confusion_matrix": confusion_matrix(y_test, y_pred).tolist(),
    }

    print(f"  Accuracy  : {metrics['accuracy']:.3f}")
    print(f"  Precision : {metrics['precision']:.3f}")
    print(f"  Recall    : {metrics['recall']:.3f}")
    print(f"  F1-Score  : {metrics['f1']:.3f}")
    print(f"  ROC-AUC   : {metrics['roc_auc']:.3f}")

    joblib.dump(rf, RF_PATH)
    print(f"\n  RF model saved → {RF_PATH}")
    return rf, metrics


# ─────────────────────────────────────────────────────────────────────────────
# 2. VQC — Quantum Validation Layer
# ─────────────────────────────────────────────────────────────────────────────

def binary_cross_entropy(weights, X, y, batch_size=16):
    idx = np.random.choice(len(X), min(batch_size, len(X)), replace=False)
    X_b, y_b = X[idx], y[idx]
    loss = pnp.array(0.0, requires_grad=False)
    for feat, label in zip(X_b, y_b):
        raw  = quantum_circuit(pnp.array(feat, requires_grad=False), weights)
        prob = (raw + 1) / 2
        prob = pnp.clip(prob, 1e-7, 1 - 1e-7)
        loss = loss + (-label * pnp.log(prob) - (1 - label) * pnp.log(1 - prob))
    return loss / len(X_b)


def train_vqc(X_train, X_val, y_train, y_val, n_epochs: int = 60, lr: float = 0.05):
    print("\n" + "="*50)
    print(f"Phase 2: Variational Quantum Classifier")
    print(f"  Architecture: {N_QUBITS} qubits | {N_LAYERS} layers | {N_LAYERS*N_QUBITS*2} params")
    print(f"  Backend: PennyLane default.qubit")
    print("="*50)

    weights = pnp.array(random_weights(), requires_grad=True)
    optimizer = qml.AdamOptimizer(stepsize=lr)

    best_f1 = 0.0
    best_weights = None
    history = []

    t0 = time.time()

    for epoch in range(n_epochs):
        weights, loss = optimizer.step_and_cost(
            lambda w: binary_cross_entropy(w, X_train, y_train), weights
        )

        if epoch % 5 == 0:
            preds, probs = [], []
            for feat, label in zip(X_val, y_val):
                raw  = float(quantum_circuit(feat, weights))
                prob = (raw + 1) / 2
                probs.append(prob)
                preds.append(int(prob > 0.5))

            val_acc = accuracy_score(y_val, preds)
            val_f1  = f1_score(y_val, preds, zero_division=0)
            history.append({
                "epoch": epoch,
                "loss": round(float(loss), 4),
                "val_acc": round(val_acc, 4),
                "val_f1": round(val_f1, 4),
            })
            print(f"  Epoch {epoch:3d} | Loss: {float(loss):.4f} | Val Acc: {val_acc:.3f} | Val F1: {val_f1:.3f}")

            if val_f1 > best_f1:
                best_f1 = val_f1
                best_weights = weights.numpy().copy()

    elapsed = round(time.time() - t0, 2)
    print(f"\n  Best Val F1: {best_f1:.3f} | Training time: {elapsed}s")
    return best_weights, best_f1, history, elapsed


# ─────────────────────────────────────────────────────────────────────────────
# Main
# ─────────────────────────────────────────────────────────────────────────────

def train(n_epochs: int = 60, vqc_epochs: int = 60):
    print("\n" + "█"*50)
    print("  SENTINEL — Dual-Path ML Training Pipeline")
    print("█"*50)

    print("\nGenerating training dataset...")
    X, y = generate_training_dataset(600)
    X_tv, X_test, y_tv, y_test = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
    X_train, X_val, y_train, y_val = train_test_split(X_tv, y_tv, test_size=0.2, random_state=42, stratify=y_tv)
    print(f"  Train: {len(X_train)} | Val: {len(X_val)} | Test: {len(X_test)}")

    # Phase 1 — Classical
    rf, rf_metrics = train_random_forest(X_train, y_train, X_test, y_test)

    # Phase 2 — Quantum
    best_weights, best_vqc_f1, history, elapsed = train_vqc(
        X_train, X_val, y_train, y_val, n_epochs=vqc_epochs
    )

    # VQC test metrics
    X_test_arr = np.array(X_test)
    y_test_arr = np.array(y_test)
    vqc_preds = []
    for feat in X_test_arr:
        raw  = float(quantum_circuit(feat, best_weights))
        vqc_preds.append(int((raw + 1) / 2 > 0.5))

    vqc_test_f1 = f1_score(y_test_arr, vqc_preds, zero_division=0)

    # Save
    np.save(WEIGHTS_PATH, best_weights)

    full_history = {
        "best_val_f1":          round(best_vqc_f1, 4),
        "vqc_test_f1":          round(vqc_test_f1, 4),
        "rf_metrics":           rf_metrics,
        "n_epochs":             vqc_epochs,
        "n_qubits":             N_QUBITS,
        "n_layers":             N_LAYERS,
        "n_parameters":         N_LAYERS * N_QUBITS * 2,
        "training_time_seconds": elapsed,
        "history":              history,
    }
    with open(HISTORY_PATH, "w") as f:
        json.dump(full_history, f, indent=2)

    print("\n" + "█"*50)
    print("  Training Complete")
    print(f"  RF F1:  {rf_metrics['f1']:.3f} (primary production model)")
    print(f"  VQC F1: {vqc_test_f1:.3f} (quantum validation layer)")
    print(f"  Weights → {WEIGHTS_PATH}")
    print(f"  RF      → {RF_PATH}")
    print("█"*50 + "\n")

    return best_weights


if __name__ == "__main__":
    train()
