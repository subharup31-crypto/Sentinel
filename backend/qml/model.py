"""
SENTINEL — Variational Quantum Classifier (VQC)

Real quantum machine learning using PennyLane.
Architecture: 6 qubits | 3 variational layers | AngleEmbedding + CNOT entanglement
Gradient: parameter-shift rule (quantum-native backpropagation)

Features (6):
  0: weather_risk_score      (0-1)
  1: social_signal_score     (0-1)  — panic keyword density
  2: traffic_anomaly_score   (0-1)  — congestion anomaly
  3: time_of_day_normalized  (0-1)  — 0=midnight, 0.5=noon
  4: historical_incident_rate(0-1)
  5: multi_signal_correlation(0-1)

Label: 0 = no emergency | 1 = emergency predicted within 30 min
"""

import pennylane as qml
import numpy as np
from pennylane import numpy as pnp

N_QUBITS = 6
N_LAYERS = 3
WEIGHT_SHAPE = (N_LAYERS, N_QUBITS, 2)  # [layer, qubit, (RY, RZ)]

dev = qml.device("default.qubit", wires=N_QUBITS)


@qml.qnode(dev)
def quantum_circuit(features, weights):
    """
    Variational quantum circuit for binary classification.

    1. AngleEmbedding: classical features → qubit rotation angles
    2. Variational layers: trainable RY/RZ rotations + circular CNOT entanglement
    3. Measurement: Pauli-Z expectation on qubit 0
    """
    # Encode classical features into quantum state
    qml.AngleEmbedding(features * np.pi, wires=range(N_QUBITS), rotation="Y")

    # Variational layers
    for layer in range(N_LAYERS):
        # Circular CNOT entanglement — captures cross-feature correlations
        for i in range(N_QUBITS - 1):
            qml.CNOT(wires=[i, i + 1])
        qml.CNOT(wires=[N_QUBITS - 1, 0])  # close the ring

        # Trainable rotations per qubit
        for i in range(N_QUBITS):
            qml.RY(weights[layer, i, 0], wires=i)
            qml.RZ(weights[layer, i, 1], wires=i)

    return qml.expval(qml.PauliZ(0))  # range: [-1, +1]


def vqc_predict(features: np.ndarray, weights: np.ndarray) -> dict:
    """
    Run inference on trained VQC weights.
    Returns probability and binary prediction.
    """
    features = np.clip(features, 0.0, 1.0)
    raw = float(quantum_circuit(features, weights))
    # Map [-1, 1] → [0, 1] probability
    probability = (raw + 1.0) / 2.0
    return {
        "emergency_probability": round(probability, 4),
        "prediction":            int(probability > 0.5),
        "confidence":            round(abs(probability - 0.5) * 2.0, 4),
        "raw_expectation":       round(raw, 4),
        "n_qubits":              N_QUBITS,
        "n_layers":              N_LAYERS,
        "n_parameters":          N_LAYERS * N_QUBITS * 2,
        "circuit_depth":         N_LAYERS * (N_QUBITS + 1),
        "backend":               "PennyLane default.qubit",
        "embedding":             "AngleEmbedding (Y)",
        "entanglement":          "circular CNOT",
        "gradient":              "parameter-shift rule",
    }


def get_circuit_diagram(features, weights) -> str:
    """Return a text diagram of the quantum circuit."""
    return qml.draw(quantum_circuit)(features, weights)


def random_weights() -> np.ndarray:
    return np.random.uniform(-np.pi, np.pi, WEIGHT_SHAPE)
