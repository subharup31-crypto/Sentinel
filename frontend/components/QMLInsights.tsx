"use client";
import { useEffect, useRef, useState } from "react";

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

const FEATURE_LABELS: Record<string, string> = {
  weather_risk:        "Weather Risk",
  social_score:        "Social Signal",
  traffic_anomaly:     "Traffic Anomaly",
  time_of_day:         "Time of Day",
  historical_rate:     "Historical Rate",
  signal_correlation:  "Signal Correlation",
};

export function QMLInsights({ qml }: Props) {
  const [mounted, setMounted] = useState(false);
  const prevProb = useRef(0);

  useEffect(() => { setMounted(true); }, []);

  const prob       = qml?.emergency_probability ?? 0;
  const rfProb     = qml?.rf_probability ?? 0;
  const vqcProb    = qml?.vqc_probability ?? 0;
  const confidence = qml?.confidence ?? 0;
  const features   = qml?.input_features ?? {};

  const isEmergency = prob > 0.75;
  const isElevated  = prob > 0.5;

  const barColor = isEmergency
    ? "linear-gradient(90deg, #ff2d55, #ff6b6b)"
    : isElevated
    ? "linear-gradient(90deg, #ff9500, #ffcc44)"
    : "linear-gradient(90deg, #00d4ff, #00ff9d)";

  const alertLabel = isEmergency ? "EMERGENCY PREDICTED" : isElevated ? "ELEVATED RISK" : "LOW RISK";
  const alertClass = isEmergency ? "label-red animate-pulse-red" : isElevated ? "label-amber" : "label-green";

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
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
          <span className="mono" style={{ fontSize: 16, fontWeight: 700, color: isEmergency ? "var(--red)" : isElevated ? "var(--amber)" : "var(--cyan)" }}>
            {Math.round(prob * 100)}%
          </span>
        </div>
        <div className="qml-bar-track">
          <div
            className="qml-bar-fill"
            style={{
              width:      mounted ? `${Math.round(prob * 100)}%` : "0%",
              background: barColor,
            }}
          />
        </div>
      </div>

      {/* RF vs VQC */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
        <div style={{ background: "var(--surface-2)", borderRadius: 6, padding: "8px 10px", border: "1px solid var(--border)" }}>
          <div className="label" style={{ marginBottom: 4 }}>Classical RF</div>
          <div className="mono" style={{ fontSize: 18, fontWeight: 700, color: "var(--green)" }}>
            {Math.round(rfProb * 100)}%
          </div>
          <div style={{ fontSize: 9, color: "var(--muted)", marginTop: 2 }}>
            {qml?.rf_available ? "✓ Primary trigger" : "⚠ Not trained"}
          </div>
        </div>
        <div style={{ background: "var(--surface-2)", borderRadius: 6, padding: "8px 10px", border: "1px solid var(--border)" }}>
          <div className="label label-cyan" style={{ marginBottom: 4 }}>Quantum VQC</div>
          <div className="mono" style={{ fontSize: 18, fontWeight: 700, color: "var(--cyan)" }}>
            {Math.round(vqcProb * 100)}%
          </div>
          <div style={{ fontSize: 9, color: "var(--muted)", marginTop: 2 }}>Quantum validation</div>
        </div>
      </div>

      {/* Feature bars */}
      <div style={{ display: "flex", flexDirection: "column", gap: 5 }}>
        <div className="label" style={{ marginBottom: 2 }}>Input Signal Features</div>
        {Object.entries(features).map(([key, val]) => {
          const pct    = Math.round((val as number) * 100);
          const fcolor = pct > 65 ? "var(--red)" : pct > 40 ? "var(--amber)" : "var(--cyan-dim)";
          return (
            <div key={key} style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <span style={{ width: 110, fontSize: 10, color: "var(--muted)", flexShrink: 0 }}>
                {FEATURE_LABELS[key] || key}
              </span>
              <div className="risk-bar-track" style={{ flex: 1, height: 4 }}>
                <div
                  className="risk-bar-fill"
                  style={{ width: `${pct}%`, background: fcolor }}
                />
              </div>
              <span className="mono" style={{ width: 30, fontSize: 10, textAlign: "right", color: "var(--muted)" }}>
                {pct}%
              </span>
            </div>
          );
        })}
      </div>

      {/* Circuit info */}
      <div style={{ background: "var(--surface-2)", borderRadius: 4, padding: "8px 10px", border: "1px solid var(--border-dim)" }}>
        <div className="label" style={{ marginBottom: 6 }}>Circuit Architecture</div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
          {[
            ["6 Qubits", "var(--cyan)"],
            ["3 Layers", "var(--cyan)"],
            ["36 Params", "var(--cyan)"],
            ["AngleEmbed", "var(--muted)"],
            ["CNOT Ring", "var(--muted)"],
            ["Param-Shift ∇", "var(--green)"],
          ].map(([label, color]) => (
            <span
              key={label}
              className="mono"
              style={{
                fontSize: 9, padding: "2px 6px",
                background: "var(--surface)", border: "1px solid var(--border)",
                borderRadius: 4, color,
              }}
            >
              {label}
            </span>
          ))}
        </div>
        <div style={{ marginTop: 6, fontSize: 9, color: "var(--muted-2)" }}>
          Confidence: {Math.round(confidence * 100)}% | Ensemble: 70% RF + 30% VQC
        </div>
      </div>
    </div>
  );
}
