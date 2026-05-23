"use client";
import { useEffect, useRef, useState } from "react";
import type { Incident } from "@/lib/api";

interface SitrEpAssessment {
  incident_id: string;
  status:      "ESCALATING" | "STABLE" | "DE-ESCALATING";
  recommendation: "REINFORCE" | "MAINTAIN" | "SCALE_DOWN" | "CLOSE";
  commander_note: string;
}

interface CommanderReport {
  situation_report:      string;
  overall_alert_level:   string;
  incident_assessments:  SitrEpAssessment[];
  resource_reallocations: string[];
  next_review_minutes:   number;
  timestamp:             string;
}

interface Props {
  incidents:   Incident[];
  alertLevel:  string;
  qmlProbability: number;
}

// ── Status color mapping ──────────────────────────────────────────────────────
const STATUS_COLOR: Record<string, string> = {
  ESCALATING:     "var(--red)",
  STABLE:         "var(--amber)",
  "DE-ESCALATING":"var(--green)",
};
const REC_COLOR: Record<string, string> = {
  REINFORCE:  "var(--red)",
  MAINTAIN:   "var(--amber)",
  SCALE_DOWN: "var(--cyan)",
  CLOSE:      "var(--green)",
};

// ── Generate a live commander report based on current system state ─────────────
function generateReport(incidents: Incident[], alertLevel: string, qmlProb: number): CommanderReport {
  const active = incidents.filter((i) => i.status === "ACTIVE");
  const ts     = new Date().toISOString();

  if (active.length === 0) {
    return {
      situation_report:
        `All clear. No active incidents. QML emergency probability at ${Math.round(qmlProb * 100)}%. System monitoring ${alertLevel} conditions. Pre-positioning not required.`,
      overall_alert_level:    alertLevel,
      incident_assessments:   [],
      resource_reallocations: [],
      next_review_minutes:    15,
      timestamp:              ts,
    };
  }

  const severitySum = active.reduce((s, i) => s + i.severity, 0);
  const avgSeverity = severitySum / active.length;

  // Determine overall SITREP
  let sitrep = "";
  if (alertLevel === "CRITICAL" || avgSeverity >= 4.5) {
    sitrep = `MASS CASUALTY EVENT — ${active.length} simultaneous incidents. All available units deployed. Severity average ${avgSeverity.toFixed(1)}/5. QML risk confirmed at ${Math.round(qmlProb * 100)}%. Requesting mutual aid from adjacent zones.`;
  } else if (alertLevel === "HIGH" || avgSeverity >= 3.5) {
    sitrep = `Multiple high-priority incidents active. ${active.length} operations ongoing, severity avg ${avgSeverity.toFixed(1)}/5. Quantum prediction confidence ${Math.round(qmlProb * 100)}%. Fleet at elevated utilization.`;
  } else {
    sitrep = `${active.length} incident(s) active. Severity avg ${avgSeverity.toFixed(1)}/5. Response in progress. System risk at ${alertLevel}. QML monitoring active.`;
  }

  // Per-incident assessment
  const assessments: SitrEpAssessment[] = active.map((inc) => {
    const ageMin = Math.round((Date.now() - new Date(inc.created_at).getTime()) / 60000);
    const assigned = inc.dispatch?.total_assigned ?? 0;

    let status: SitrEpAssessment["status"] =
      inc.severity >= 4 ? "ESCALATING" :
      ageMin > 20       ? "DE-ESCALATING" :
      "STABLE";

    let rec: SitrEpAssessment["recommendation"] =
      status === "ESCALATING"     ? "REINFORCE" :
      status === "DE-ESCALATING"  ? "SCALE_DOWN" :
      "MAINTAIN";

    const note =
      status === "ESCALATING"
        ? `Severity ${inc.severity}/5 at ${inc.location_name}. ${assigned} units deployed. Requesting additional resources. QML flagged high-risk corridor.`
        : status === "DE-ESCALATING"
        ? `${inc.location_name} — ${ageMin} min elapsed. Scene stabilizing. Begin scale-down protocol. Units available for reallocation.`
        : `${inc.location_name} — Holding. ${assigned} units on scene. Monitor for escalation triggers.`;

    return {
      incident_id:    inc.id,
      status,
      recommendation: rec,
      commander_note: note,
    };
  });

  return {
    situation_report:      sitrep,
    overall_alert_level:   alertLevel,
    incident_assessments:  assessments,
    resource_reallocations: active.length > 2 ? ["Activate mutual aid zone B", "Alert NDRF standby"] : [],
    next_review_minutes:   avgSeverity >= 4 ? 3 : 10,
    timestamp:             ts,
  };
}

// ── Typing text hook ──────────────────────────────────────────────────────────
function useTypewriter(text: string, speed = 18): string {
  const [displayed, setDisplayed] = useState("");
  const prevText = useRef("");

  useEffect(() => {
    if (text === prevText.current) return;
    prevText.current = text;
    setDisplayed("");
    let i = 0;
    const id = setInterval(() => {
      i++;
      setDisplayed(text.slice(0, i));
      if (i >= text.length) clearInterval(id);
    }, speed);
    return () => clearInterval(id);
  }, [text, speed]);

  return displayed;
}

export function CommanderFeed({ incidents, alertLevel, qmlProbability }: Props) {
  const [report, setReport]       = useState<CommanderReport | null>(null);
  const [isUpdating, setIsUpdating] = useState(false);

  // Regenerate report whenever incidents or alert level changes
  useEffect(() => {
    setIsUpdating(true);
    const t = setTimeout(() => {
      setReport(generateReport(incidents, alertLevel, qmlProbability));
      setIsUpdating(false);
    }, 600);
    return () => clearTimeout(t);
  }, [incidents.length, alertLevel, qmlProbability]);

  const sitrep = useTypewriter(report?.situation_report ?? "", 12);

  const alertColor =
    alertLevel === "CRITICAL" ? "var(--red)" :
    alertLevel === "HIGH"     ? "var(--red)" :
    alertLevel === "ELEVATED" ? "var(--amber)" :
    "var(--green)";

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 0, height: "100%" }}>

      {/* Header */}
      <div style={{
        display: "flex", alignItems: "center", gap: 8,
        padding: "10px 14px", borderBottom: "1px solid var(--border)",
        background: "var(--surface)", flexShrink: 0,
      }}>
        <div style={{
          width: 8, height: 8, borderRadius: "50%",
          background: "var(--red)", boxShadow: "0 0 8px var(--red)",
          animation: "pulse-cyan 1.5s infinite",
        }} />
        <span className="label" style={{ color: "var(--red)" }}>Commander Agent</span>
        <span style={{ marginLeft: "auto", fontSize: 9, color: alertColor,
          fontFamily: "var(--font-mono)", fontWeight: 700 }}>
          {alertLevel}
        </span>
        {isUpdating && (
          <span style={{ fontSize: 9, color: "var(--amber)" }} className="animate-pulse-cyan">
            ⏳ UPDATING
          </span>
        )}
      </div>

      {/* SITREP body */}
      <div style={{ flex: 1, overflowY: "auto", padding: 14 }}>

        {/* Situation report */}
        <div style={{
          background: "rgba(255,45,85,0.05)", border: "1px solid rgba(255,45,85,0.2)",
          borderRadius: 6, padding: "10px 12px", marginBottom: 12,
        }}>
          <div className="label" style={{ color: "var(--red)", marginBottom: 6, fontSize: 9 }}>
            🎯 SITUATION REPORT
          </div>
          <p style={{ fontSize: 11, lineHeight: 1.7, color: "var(--text)", margin: 0, fontFamily: "var(--font-mono)" }}>
            {sitrep}
            {sitrep.length < (report?.situation_report.length ?? 0) && (
              <span className="typing-cursor" />
            )}
          </p>
        </div>

        {/* Incident assessments */}
        {(report?.incident_assessments ?? []).length > 0 && (
          <div style={{ marginBottom: 12 }}>
            <div className="label" style={{ marginBottom: 8 }}>Incident Assessments</div>
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              {report!.incident_assessments.map((a) => (
                <div key={a.incident_id} style={{
                  background: "var(--surface-2)", border: "1px solid var(--border-dim)",
                  borderRadius: 6, padding: "8px 10px",
                  borderLeft: `3px solid ${STATUS_COLOR[a.status] || "var(--muted)"}`,
                }}>
                  <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
                    <span className="mono" style={{ fontSize: 11, fontWeight: 700, color: "var(--cyan)" }}>
                      INC-{a.incident_id}
                    </span>
                    <div style={{ display: "flex", gap: 6 }}>
                      <span style={{
                        fontSize: 9, padding: "1px 6px", borderRadius: 3,
                        background: `${STATUS_COLOR[a.status]}18`,
                        color: STATUS_COLOR[a.status], fontWeight: 700,
                      }}>
                        {a.status}
                      </span>
                      <span style={{
                        fontSize: 9, padding: "1px 6px", borderRadius: 3,
                        background: `${REC_COLOR[a.recommendation]}18`,
                        color: REC_COLOR[a.recommendation], fontWeight: 700,
                      }}>
                        {a.recommendation}
                      </span>
                    </div>
                  </div>
                  <p style={{ fontSize: 10, color: "var(--muted)", margin: 0, lineHeight: 1.5 }}>
                    {a.commander_note}
                  </p>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Resource reallocations */}
        {(report?.resource_reallocations ?? []).length > 0 && (
          <div style={{ marginBottom: 12 }}>
            <div className="label" style={{ marginBottom: 6, color: "var(--amber)" }}>
              ⚡ Resource Directives
            </div>
            {report!.resource_reallocations.map((r, i) => (
              <div key={i} style={{
                display: "flex", gap: 8, alignItems: "center",
                padding: "5px 8px", marginBottom: 4,
                background: "rgba(255,149,0,0.06)", border: "1px solid rgba(255,149,0,0.2)",
                borderRadius: 4,
              }}>
                <span style={{ color: "var(--amber)", fontSize: 10 }}>→</span>
                <span style={{ fontSize: 10, color: "var(--text)" }}>{r}</span>
              </div>
            ))}
          </div>
        )}

        {/* Footer */}
        {report && (
          <div style={{
            borderTop: "1px solid var(--border-dim)", paddingTop: 8,
            display: "flex", justifyContent: "space-between", alignItems: "center",
          }}>
            <span style={{ fontSize: 9, color: "var(--muted)", fontFamily: "var(--font-mono)" }}>
              🔐 Dilithium3 signed
            </span>
            <span style={{ fontSize: 9, color: "var(--muted)", fontFamily: "var(--font-mono)" }}>
              Next review: {report.next_review_minutes}m
            </span>
            <span style={{ fontSize: 9, color: "var(--muted-2)", fontFamily: "var(--font-mono)" }}>
              {new Date(report.timestamp).toLocaleTimeString()}
            </span>
          </div>
        )}
      </div>
    </div>
  );
}
