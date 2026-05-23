"use client";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";

interface Props {
  qml: {
    emergency_probability: number;
    rf_probability:        number;
    vqc_probability:       number;
    rf_available:          boolean;
    confidence:            number;
    circuit_info?:         Record<string, unknown>;
    input_features?:       Record<string, number>;
  } | null;
}

interface ModelInfo {
  vqc?: { best_val_f1?: number; vqc_test_f1?: number; trained?: boolean };
  random_forest?: { metrics?: { accuracy?: number; f1?: number; roc_auc?: number }; trained?: boolean };
}

const FEATURE_LABELS: Record<string, string> = {
  weather_risk:       "Weather Risk",
  social_score:       "Social Signal",
  traffic_anomaly:    "Traffic Anomaly",
  time_of_day:        "Time of Day",
  historical_rate:    "Historical Rate",
  signal_correlation: "Correlation",
};

export function QMLInsights({ qml }: Props) {
  const [mounted,    setMounted]    = useState(false);
  const [modelInfo,  setModelInfo]  = useState<ModelInfo | null>(null);
  const [showBench,  setShowBench]  = useState(false);
  const prevProb = useRef(0);

  useEffect(() => { setMounted(true); }, []);

  // Fetch training benchmark metrics once
  useEffect(() => {
    api.getModelInfo()
      .then((d) => setModelInfo(d as ModelInfo))
      .catch(() => {});
  }, []);

  const prob       = qml?.emergency_probability ?? 0;
  const rfProb     = qml?.rf_probability        ?? 0;
  const vqcProb    = qml?.vqc_probability       ?? 0;
  const confidence = qml?.confidence            ?? 0;
  const features   = qml?.input_features        ?? {};

  const isEmergency = prob > 0.75;
  const isElevated  = prob > 0.5;

  const barColor = isEmergency
    ? "linear-gradient(90deg, #ff2d55, #ff6b6b)"
    : isElevated
    ? "linear-gradient(90deg, #ff9500, #ffcc44)"
    : "linear-gradient(90deg, #00d4ff, #00ff9d)";

  const alertLabel = isEmergency ? "EMERGENCY PREDICTED" : isElevated ? "ELEVATED RISK" : "LOW RISK";
  const alertClass = isEmergency ? "label-red animate-pulse-red" : isElevated ? "label-amber" : "label-green";

  const rfF1   = modelInfo?.random_forest?.metrics?.f1;
  const vqcF1  = modelInfo?.vqc?.vqc_test_f1;
  const rfAuc  = modelInfo?.random_forest?.metrics?.roc_auc;
  const rfAcc  = modelInfo?.random_forest?.metrics?.accuracy;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>

      {/* Header */}
      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
        <span className={`dot dot-cyan ${mounted ? "animate-pulse-cyan" : ""}`} />
        <span className="label label-cyan">Quantum Brain</span>
        <span style={{ marginLeft: "auto" }} className={`label ${alertClass}`}>{alertLabel}</span>
      </div>

      {/* Main probability bar */}
      <div>
        <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 6 }}>
          <span style={{ fontSize: 11, color: "var(--muted)" }}>Emergency Probability</span>
          <span className="mono" style={{ fontSize: 16, fontWeight: 700,
            color: isEmergency ? "var(--red)" : isElevated ? "var(--amber)" : "var(--cyan)" }}>
            {Math.round(prob * 100)}%
          </span>
        </div>
        <div className="qml-bar-track">
          <div className="qml-bar-fill" style={{
            width:      mounted ? `${Math.round(prob * 100)}%` : "0%",
            background: barColor,
          }} />
        </div>
      </div>

      {/* RF vs VQC live */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6 }}>
        <div style={{ background: "var(--surface-2)", borderRadius: 6, padding: "8px 10px", border: "1px solid var(--border)" }}>
          <div className="label" style={{ marginBottom: 4, fontSize: 9 }}>Classical RF</div>
          <div className="mono" style={{ fontSize: 18, fontWeight: 700, color: "var(--green)" }}>
            {Math.round(rfProb * 100)}%
          </div>
          <div style={{ fontSize: 9, color: "var(--muted)", marginTop: 2 }}>
            {qml?.rf_available ? "✓ Primary trigger" : "⚠ Not trained"}
          </div>
        </div>
        <div style={{ background: "var(--surface-2)", borderRadius: 6, padding: "8px 10px", border: "1px solid var(--border)" }}>
          <div className="label label-cyan" style={{ marginBottom: 4, fontSize: 9 }}>Quantum VQC</div>
          <div className="mono" style={{ fontSize: 18, fontWeight: 700, color: "var(--cyan)" }}>
            {Math.round(vqcProb * 100)}%
          </div>
          <div style={{ fontSize: 9, color: "var(--muted)", marginTop: 2 }}>Quantum validation</div>
        </div>
      </div>

      {/* Feature bars */}
      <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
        <div className="label" style={{ marginBottom: 2, fontSize: 9 }}>Input Signal Features</div>
        {Object.entries(features).map(([key, val]) => {
          const pct    = Math.round((val as number) * 100);
          const fcolor = pct > 65 ? "var(--red)" : pct > 40 ? "var(--amber)" : "var(--cyan-dim)";
          return (
            <div key={key} style={{ display: "flex", alignItems: "center", gap: 6 }}>
              <span style={{ width: 90, fontSize: 9, color: "var(--muted)", flexShrink: 0 }}>
                {FEATURE_LABELS[key] || key}
              </span>
              <div className="risk-bar-track" style={{ flex: 1, height: 3 }}>
                <div className="risk-bar-fill" style={{ width: `${pct}%`, background: fcolor }} />
              </div>
              <span className="mono" style={{ width: 28, fontSize: 9, textAlign: "right", color: "var(--muted)" }}>
                {pct}%
              </span>
            </div>
          );
        })}
      </div>

      {/* Benchmark toggle */}
      <button
        onClick={() => setShowBench(!showBench)}
        style={{
          background: "transparent", border: "1px solid var(--border-dim)",
          borderRadius: 4, padding: "4px 8px", cursor: "pointer",
          fontSize: 9, color: "var(--muted)", fontFamily: "var(--font-mono)",
          textAlign: "left", transition: "border-color 0.2s",
        }}
        onMouseEnter={(e) => (e.currentTarget.style.borderColor = "var(--cyan)")}
        onMouseLeave={(e) => (e.currentTarget.style.borderColor = "var(--border-dim)")}
      >
        {showBench ? "▲ Hide" : "▼ Show"} Training Benchmark
      </button>

      {/* Benchmark panel */}
      {showBench && (
        <div style={{
          background: "var(--surface-2)", borderRadius: 6, padding: "10px 12px",
          border: "1px solid var(--border-dim)",
          animation: "fadeIn 0.3s ease",
        }}>
          <div className="label" style={{ marginBottom: 8, color: "var(--cyan)", fontSize: 9 }}>
            RF vs VQC — Test Set Metrics
          </div>

          {/* Head-to-head comparison */}
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, marginBottom: 10 }}>
            {/* RF column */}
            <div>
              <div style={{ fontSize: 9, color: "var(--green)", fontWeight: 700, marginBottom: 6 }}>
                RandomForest (Primary)
              </div>
              {[
                { label: "F1 Score",  val: rfF1  != null ? rfF1.toFixed(3)  : "–" },
                { label: "ROC-AUC",   val: rfAuc  != null ? rfAuc.toFixed(3) : "–" },
                { label: "Accuracy",  val: rfAcc  != null ? rfAcc.toFixed(3) : "–" },
              ].map(({ label, val }) => (
                <div key={label} style={{ display: "flex", justifyContent: "space-between", marginBottom: 3 }}>
                  <span style={{ fontSize: 9, color: "var(--muted)" }}>{label}</span>
                  <span className="mono" style={{ fontSize: 9, color: "var(--green)", fontWeight: 700 }}>{val}</span>
                </div>
              ))}
            </div>

            {/* VQC column */}
            <div>
              <div style={{ fontSize: 9, color: "var(--cyan)", fontWeight: 700, marginBottom: 6 }}>
                VQC Quantum (Validation)
              </div>
              {[
                { label: "F1 Score", val: vqcF1 != null ? vqcF1.toFixed(3) : "–" },
                { label: "Qubits",   val: "6" },
                { label: "Params",   val: "36" },
              ].map(({ label, val }) => (
                <div key={label} style={{ display: "flex", justifyContent: "space-between", marginBottom: 3 }}>
                  <span style={{ fontSize: 9, color: "var(--muted)" }}>{label}</span>
                  <span className="mono" style={{ fontSize: 9, color: "var(--cyan)", fontWeight: 700 }}>{val}</span>
                </div>
              ))}
            </div>
          </div>

          {/* Visual F1 comparison bar */}
          {rfF1 != null && vqcF1 != null && (
            <div style={{ marginBottom: 8 }}>
              <div style={{ fontSize: 9, color: "var(--muted)", marginBottom: 4 }}>F1 Comparison</div>
              <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                  <span style={{ width: 24, fontSize: 9, color: "var(--green)" }}>RF</span>
                  <div className="risk-bar-track" style={{ flex: 1, height: 6 }}>
                    <div className="risk-bar-fill" style={{
                      width: `${Math.round(rfF1 * 100)}%`,
                      background: "var(--green)",
                    }} />
                  </div>
                  <span className="mono" style={{ fontSize: 9, color: "var(--green)", width: 32 }}>
                    {(rfF1 * 100).toFixed(1)}%
                  </span>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                  <span style={{ width: 24, fontSize: 9, color: "var(--cyan)" }}>VQC</span>
                  <div className="risk-bar-track" style={{ flex: 1, height: 6 }}>
                    <div className="risk-bar-fill" style={{
                      width: `${Math.round(vqcF1 * 100)}%`,
                      background: "var(--cyan)",
                    }} />
                  </div>
                  <span className="mono" style={{ fontSize: 9, color: "var(--cyan)", width: 32 }}>
                    {(vqcF1 * 100).toFixed(1)}%
                  </span>
                </div>
              </div>
            </div>
          )}

          <div style={{ fontSize: 9, color: "var(--muted-2)", lineHeight: 1.5, borderTop: "1px solid var(--border-dim)", paddingTop: 6 }}>
            RF is the primary dispatch trigger. VQC provides quantum validation.
            Trained on NASA EONET real events + synthetic baselines.
          </div>
        </div>
      )}

      {/* Circuit info */}
      <div style={{ background: "var(--surface-2)", borderRadius: 4, padding: "7px 10px", border: "1px solid var(--border-dim)" }}>
        <div className="label" style={{ marginBottom: 5, fontSize: 9 }}>Circuit Architecture</div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 4 }}>
          {[
            ["6 Qubits",      "var(--cyan)"],
            ["3 Layers",      "var(--cyan)"],
            ["36 Params",     "var(--cyan)"],
            ["AngleEmbed",    "var(--muted)"],
            ["CNOT Ring",     "var(--muted)"],
            ["Param-Shift ∇", "var(--green)"],
          ].map(([label, color]) => (
            <span key={label} className="mono" style={{
              fontSize: 9, padding: "2px 5px",
              background: "var(--surface)", border: "1px solid var(--border)",
              borderRadius: 3, color,
            }}>
              {label}
            </span>
          ))}
        </div>
        <div style={{ marginTop: 5, fontSize: 9, color: "var(--muted-2)" }}>
          Confidence: {Math.round(confidence * 100)}% · Ensemble: 70% RF + 30% VQC
        </div>
      </div>
    </div>
  );
}
