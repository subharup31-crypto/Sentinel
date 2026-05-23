"use client";
import { useEffect, useState } from "react";

interface SignalData {
  weather_risk:     number;
  seismic_risk:     number;
  traffic_anomaly:  number;
  social_score:     number;
  composite_risk:   number;
  alert_level:      string;
  city:             string;
  timestamp:        string;
  sources?:         Record<string, string>;
}

interface Props { signals: SignalData | null; }

const CHANNELS = [
  { key: "weather_risk",    label: "Weather Risk",    icon: "🌤" },
  { key: "seismic_risk",    label: "Seismic Activity", icon: "🌍" },
  { key: "traffic_anomaly", label: "Traffic Anomaly",  icon: "🚗" },
  { key: "social_score",    label: "Social Signal",    icon: "📡" },
];

function RiskBar({ value }: { value: number }) {
  const pct = Math.round(value * 100);
  const color =
    pct > 70 ? "var(--red)" :
    pct > 45 ? "var(--amber)" :
    "var(--cyan)";
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
      <div className="risk-bar-track" style={{ flex: 1 }}>
        <div className="risk-bar-fill" style={{ width: `${pct}%`, background: color }} />
      </div>
      <span className="mono" style={{ fontSize: 11, width: 30, textAlign: "right", color }}>{pct}%</span>
    </div>
  );
}

export function SignalMonitor({ signals }: Props) {
  const [flash, setFlash] = useState(false);

  useEffect(() => {
    setFlash(true);
    const t = setTimeout(() => setFlash(false), 400);
    return () => clearTimeout(t);
  }, [signals?.timestamp]);

  const composite = signals?.composite_risk ?? 0;
  const alertLevel = signals?.alert_level ?? "NORMAL";
  const alertColor =
    alertLevel === "CRITICAL" ? "var(--red)" :
    alertLevel === "HIGH"     ? "var(--red)" :
    alertLevel === "ELEVATED" ? "var(--amber)" :
    "var(--green)";

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      {/* Composite risk */}
      <div
        style={{
          background: `rgba(${composite > 0.7 ? "255,45,85" : composite > 0.45 ? "255,149,0" : "0,212,255"}, 0.06)`,
          border: `1px solid ${alertColor}`,
          borderRadius: 6,
          padding: "10px 12px",
          transition: "all 0.4s ease",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <span className="label">Composite Risk</span>
          <span className="mono" style={{ fontSize: 22, fontWeight: 700, color: alertColor }}>
            {Math.round(composite * 100)}%
          </span>
        </div>
        <div className="risk-bar-track" style={{ marginTop: 6, height: 8 }}>
          <div
            className="risk-bar-fill"
            style={{
              width: `${Math.round(composite * 100)}%`,
              background: `linear-gradient(90deg, ${alertColor}aa, ${alertColor})`,
            }}
          />
        </div>
        <div style={{ marginTop: 6, display: "flex", justifyContent: "space-between" }}>
          <span className="label" style={{ color: alertColor }}>{alertLevel}</span>
          <span style={{ fontSize: 9, color: "var(--muted)" }}>
            {signals?.city || "Bengaluru"}
          </span>
        </div>
      </div>

      {/* Individual channels */}
      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        {CHANNELS.map(({ key, label, icon }) => {
          const val = signals ? (signals as Record<string, number>)[key] ?? 0 : 0;
          return (
            <div key={key}>
              <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
                <span style={{ fontSize: 11, color: "var(--muted)" }}>{icon} {label}</span>
              </div>
              <RiskBar value={val} />
            </div>
          );
        })}
      </div>

      {/* Source attribution */}
      {signals?.sources && (
        <div style={{ borderTop: "1px solid var(--border-dim)", paddingTop: 8 }}>
          <div className="label" style={{ marginBottom: 4 }}>Data Sources</div>
          {Object.entries(signals.sources).map(([k, v]) => (
            <div key={k} style={{ display: "flex", gap: 6, marginBottom: 2 }}>
              <span style={{ width: 14, height: 14, borderRadius: "50%", background: "var(--green)", flexShrink: 0, marginTop: 1 }} />
              <span style={{ fontSize: 9, color: "var(--muted)", lineHeight: 1.4 }}>{v}</span>
            </div>
          ))}
        </div>
      )}

      {/* Timestamp */}
      <div style={{ textAlign: "center" }}>
        <span className="mono" style={{ fontSize: 9, color: flash ? "var(--cyan)" : "var(--muted)", transition: "color 0.3s" }}>
          ● LIVE — {signals?.timestamp ? new Date(signals.timestamp).toLocaleTimeString() : "--:--:--"}
        </span>
      </div>
    </div>
  );
}
