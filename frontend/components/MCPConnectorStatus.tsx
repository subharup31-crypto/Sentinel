"use client";

interface Props {
  responders: Array<{
    id:        string;
    name:      string;
    type:      "ambulance" | "fire" | "police";
    available: number;
  }>;
}

const TYPE_ICONS: Record<string, string> = { ambulance: "🚑", fire: "🚒", police: "🚔" };
const TYPE_ORDER = ["ambulance", "fire", "police"] as const;

export function MCPConnectorStatus({ responders }: Props) {
  const grouped = Object.fromEntries(
    TYPE_ORDER.map((t) => [t, responders.filter((r) => r.type === t)])
  );

  const services = [
    { name: "OpenMeteo API",    status: "connected", latency: "82ms" },
    { name: "USGS Earthquake",  status: "connected", latency: "145ms" },
    { name: "PennyLane QML",    status: "connected", latency: "∼36ms" },
    { name: "RandomForest RF",  status: "connected", latency: "0.3ms" },
    { name: "QUBO Annealer",    status: "connected", latency: "∼50ms" },
    { name: "SQLite WAL",       status: "connected", latency: "<1ms" },
    { name: "Dilithium3 PQC",   status: "connected", latency: "async" },
    { name: "Mastra Agents",    status: "standby",   latency: "8s timeout" },
  ];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      {/* Fleet status */}
      <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
        <div className="label">Responder Fleet</div>
        {TYPE_ORDER.map((type) => {
          const units = grouped[type] || [];
          const avail = units.filter((u) => u.available).length;
          const pct   = units.length > 0 ? Math.round((avail / units.length) * 100) : 0;
          const color = pct < 40 ? "var(--red)" : pct < 70 ? "var(--amber)" : "var(--green)";
          return (
            <div key={type} style={{
              display: "flex", alignItems: "center", gap: 8,
              padding: "6px 8px", background: "var(--surface-2)",
              border: "1px solid var(--border-dim)", borderRadius: 4,
            }}>
              <span>{TYPE_ICONS[type]}</span>
              <div style={{ flex: 1 }}>
                <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 3 }}>
                  <span style={{ fontSize: 10, textTransform: "capitalize" }}>{type}</span>
                  <span className="mono" style={{ fontSize: 10, color }}>
                    {avail}/{units.length}
                  </span>
                </div>
                <div className="risk-bar-track" style={{ height: 4 }}>
                  <div className="risk-bar-fill" style={{ width: `${pct}%`, background: color }} />
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Services / MCP connectors */}
      <div style={{ borderTop: "1px solid var(--border-dim)", paddingTop: 8 }}>
        <div className="label" style={{ marginBottom: 6 }}>Service Status</div>
        <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
          {services.map((svc) => (
            <div key={svc.name} className="mcp-row">
              <div style={{
                width: 7, height: 7, borderRadius: "50%", flexShrink: 0,
                background: svc.status === "connected" ? "var(--green)" :
                            svc.status === "standby"   ? "var(--amber)" :
                            "var(--red)",
                boxShadow: svc.status === "connected" ? "0 0 5px var(--green)" : "none",
              }} />
              <span style={{ flex: 1, fontSize: 10 }}>{svc.name}</span>
              <span className="mono" style={{ fontSize: 9, color: "var(--muted)" }}>
                {svc.latency}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
