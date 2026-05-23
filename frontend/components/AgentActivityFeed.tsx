"use client";
import { useEffect, useRef } from "react";

interface Activity {
  id:        string;
  agent:     "Sentinel" | "Triage" | "Dispatch" | "Coordinator" | "Commander";
  event:     string;
  timestamp: string;
  status:    "thinking" | "done" | "error";
}

interface Props { activities: Activity[]; }

function relativeTime(iso: string): string {
  const diff = Math.floor((Date.now() - new Date(iso).getTime()) / 1000);
  if (diff < 5)  return "just now";
  if (diff < 60) return `${diff}s ago`;
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
  return `${Math.floor(diff / 86400)}d ago`;
}

const AGENT_COLORS: Record<string, string> = {
  Sentinel:    "var(--cyan)",
  Triage:      "var(--amber)",
  Dispatch:    "var(--green)",
  Coordinator: "#aa77ff",
  Commander:   "var(--red)",
};

const AGENT_ICONS: Record<string, string> = {
  Sentinel:    "⚡",
  Triage:      "🏥",
  Dispatch:    "🚨",
  Coordinator: "📡",
  Commander:   "🎯",
};

export function AgentActivityFeed({ activities }: Props) {
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [activities]);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 0 }}>
      {/* Agent roster */}
      <div style={{ display: "flex", gap: 4, padding: "8px 12px", borderBottom: "1px solid var(--border-dim)", flexWrap: "wrap" }}>
        {Object.entries(AGENT_COLORS).map(([name, color]) => {
          const isActive = activities.some(
            (a) => a.agent === name && a.status === "thinking"
          );
          return (
            <div
              key={name}
              style={{
                display: "flex", alignItems: "center", gap: 4,
                padding: "2px 8px", borderRadius: 20,
                background: isActive ? `${color}18` : "var(--surface-2)",
                border: `1px solid ${isActive ? color : "var(--border)"}`,
                transition: "all 0.3s ease",
              }}
            >
              <span style={{
                width: 6, height: 6, borderRadius: "50%",
                background: color,
                boxShadow: isActive ? `0 0 6px ${color}` : "none",
                animation: isActive ? "pulse-cyan 1s infinite" : "none",
              }} />
              <span style={{ fontSize: 10, fontWeight: 600, color: isActive ? color : "var(--muted)" }}>
                {name}
              </span>
            </div>
          );
        })}
      </div>

      {/* Feed */}
      <div
        ref={scrollRef}
        style={{ overflowY: "auto", maxHeight: 280, padding: "0 4px" }}
      >
        {activities.length === 0 && (
          <div style={{ textAlign: "center", padding: 24, color: "var(--muted)" }}>
            <div style={{ fontSize: 24, marginBottom: 8 }}>🤖</div>
            <div className="label">Awaiting incidents…</div>
            <div style={{ fontSize: 10, marginTop: 4, color: "var(--muted-2)" }}>
              Agent swarm on standby
            </div>
          </div>
        )}

        {activities.map((a, i) => {
          const color = AGENT_COLORS[a.agent] || "var(--muted)";
          return (
            <div
              key={a.id}
              className="animate-fade-in"
              style={{
                display: "flex", gap: 8, alignItems: "flex-start",
                padding: "8px 12px",
                borderBottom: i < activities.length - 1 ? "1px solid var(--border-dim)" : "none",
              }}
            >
              <div style={{
                width: 24, height: 24, borderRadius: "50%", flexShrink: 0,
                background: `${color}18`, border: `1px solid ${color}44`,
                display: "flex", alignItems: "center", justifyContent: "center",
                fontSize: 12,
              }}>
                {AGENT_ICONS[a.agent] || "•"}
              </div>
              <div style={{ flex: 1 }}>
                <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 2 }}>
                  <span style={{ fontWeight: 600, fontSize: 11, color }}>{a.agent}</span>
                  <span style={{ fontSize: 9, color: "var(--muted)" }}>
                    {relativeTime(a.timestamp)}
                  </span>
                </div>
                <div style={{
                  fontSize: 11, color:
                    a.status === "error"    ? "var(--red)" :
                    a.status === "thinking" ? "var(--amber)" :
                    "var(--text)",
                  lineHeight: 1.4,
                }}>
                  {a.status === "thinking" && (
                    <span style={{ marginRight: 4 }} className="animate-pulse-cyan">⏳</span>
                  )}
                  {a.event}
                  {a.status === "thinking" && (
                    <span className="typing-cursor" style={{ marginLeft: 2 }} />
                  )}
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
