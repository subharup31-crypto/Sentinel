"use client";
import { Incident } from "@/lib/api";

interface Props {
  incident: Incident;
  onResolve?: (id: string) => void;
}

const SEVERITY_LABELS = ["", "Minor", "Moderate", "Major", "Critical", "Mass Casualty"];
const SEVERITY_COLORS = ["", "#4a6a8a", "#00d4ff", "#ffcc00", "#ff9500", "#ff2d55"];
const UNIT_ICONS: Record<string, string> = {
  ambulance: "🚑",
  fire:      "🚒",
  police:    "🚔",
};

export function IncidentCard({ incident, onResolve }: Props) {
  const sev     = incident.severity;
  const color   = SEVERITY_COLORS[sev] || "var(--muted)";
  const label   = SEVERITY_LABELS[sev] || "Unknown";
  const assigned = incident.dispatch?.assigned ?? [];
  const coverage = incident.dispatch?.coverage ?? null;

  return (
    <div
      className={`animate-fade-in severity-${sev}`}
      style={{
        background:   "var(--surface)",
        border:       "1px solid var(--border)",
        borderRadius: 6,
        overflow:     "hidden",
        marginBottom: 8,
      }}
    >
      {/* Header */}
      <div style={{
        display: "flex", justifyContent: "space-between", alignItems: "center",
        padding: "8px 12px",
        background: `${color}0d`,
        borderBottom: "1px solid var(--border-dim)",
      }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <span className="mono" style={{ fontSize: 11, fontWeight: 700, color }}>
            {incident.id}
          </span>
          <span className="badge badge-active">{incident.status}</span>
          <span style={{
            fontSize: 9, padding: "2px 6px", borderRadius: 4,
            background: `${color}20`, color, border: `1px solid ${color}44`,
            fontWeight: 700,
          }}>
            SEV {sev} — {label}
          </span>
        </div>
        <span style={{ fontSize: 9, color: "var(--muted)" }}>
          {new Date(incident.created_at).toLocaleTimeString()}
        </span>
      </div>

      {/* Body */}
      <div style={{ padding: "10px 12px", display: "flex", flexDirection: "column", gap: 8 }}>
        <div>
          <div className="label" style={{ marginBottom: 2 }}>Location</div>
          <div style={{ fontSize: 12, fontWeight: 600 }}>{incident.location_name}</div>
          <div style={{ fontSize: 10, color: "var(--muted)" }}>{incident.description}</div>
        </div>

        {/* Assigned units */}
        {assigned.length > 0 && (
          <div>
            <div className="label" style={{ marginBottom: 4 }}>Dispatched Units</div>
            <div style={{ display: "flex", flexDirection: "column", gap: 3 }}>
              {assigned.map((unit) => (
                <div key={unit.unit_id} style={{
                  display: "flex", justifyContent: "space-between", alignItems: "center",
                  padding: "4px 8px", background: "var(--surface-2)",
                  borderRadius: 4, border: "1px solid var(--border-dim)",
                }}>
                  <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                    <span>{UNIT_ICONS[unit.unit_type] || "🚗"}</span>
                    <span style={{ fontSize: 11 }}>{unit.unit_name}</span>
                    <span style={{
                      fontSize: 8, padding: "1px 5px", borderRadius: 3,
                      background: unit.priority === "IMMEDIATE" ? "rgba(255,45,85,0.2)" : "rgba(0,212,255,0.1)",
                      color: unit.priority === "IMMEDIATE" ? "var(--red)" : "var(--cyan)",
                      fontWeight: 700,
                    }}>
                      {unit.priority}
                    </span>
                  </div>
                  <span className="mono" style={{ fontSize: 10, color: "var(--muted)" }}>
                    {unit.eta_minutes}m ETA
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Metrics row */}
        <div style={{ display: "flex", gap: 8 }}>
          {coverage !== null && (
            <div style={{ flex: 1, background: "var(--surface-2)", borderRadius: 4, padding: "6px 8px", border: "1px solid var(--border-dim)" }}>
              <div className="label" style={{ marginBottom: 2 }}>Coverage</div>
              <div className="mono" style={{ fontSize: 14, color: coverage > 0.8 ? "var(--green)" : "var(--amber)" }}>
                {Math.round(coverage * 100)}%
              </div>
            </div>
          )}
          {incident.dispatch?.solve_time_ms !== undefined && (
            <div style={{ flex: 1, background: "var(--surface-2)", borderRadius: 4, padding: "6px 8px", border: "1px solid var(--border-dim)" }}>
              <div className="label" style={{ marginBottom: 2 }}>Dispatch Time</div>
              <div className="mono" style={{ fontSize: 14, color: "var(--green)" }}>
                {incident.dispatch.solve_time_ms}ms
              </div>
            </div>
          )}
          {incident.qml?.emergency_probability !== undefined && (
            <div style={{ flex: 1, background: "var(--surface-2)", borderRadius: 4, padding: "6px 8px", border: "1px solid var(--border-dim)" }}>
              <div className="label label-cyan" style={{ marginBottom: 2 }}>QML Prob</div>
              <div className="mono" style={{ fontSize: 14, color: "var(--cyan)" }}>
                {Math.round(incident.qml.emergency_probability * 100)}%
              </div>
            </div>
          )}
        </div>

        {/* PQC signature preview */}
        {incident.crypto && (
          <div style={{
            background: "rgba(0,212,255,0.04)",
            border: "1px solid rgba(0,212,255,0.15)",
            borderRadius: 4, padding: "6px 8px",
          }}>
            <div style={{ display: "flex", alignItems: "center", gap: 4, marginBottom: 4 }}>
              <span style={{ fontSize: 10 }}>🔐</span>
              <span className="label label-cyan">PQC Signed</span>
            </div>
            <div className="crypto-sig">{incident.crypto.signature_preview as string}</div>
          </div>
        )}

        {/* Actions */}
        {onResolve && incident.status === "ACTIVE" && (
          <button
            onClick={() => onResolve(incident.id)}
            className="btn-secondary"
            style={{ marginTop: 2, alignSelf: "flex-start" }}
          >
            ✓ Mark Resolved
          </button>
        )}
      </div>
    </div>
  );
}
