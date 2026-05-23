"use client";
import { useState, useEffect, useCallback, useRef } from "react";
import { api, Incident, SignalData, QmlResult, Responder } from "@/lib/api";
import { QMLInsights }        from "@/components/QMLInsights";
import { SignalMonitor }       from "@/components/SignalMonitor";
import { AgentActivityFeed }   from "@/components/AgentActivityFeed";
import { IncidentCard }        from "@/components/IncidentCard";
import { CryptoVerifier }      from "@/components/CryptoVerifier";
import { MCPConnectorStatus }  from "@/components/MCPConnectorStatus";
import { MapView }             from "@/components/MapView";
import { CommanderFeed }       from "@/components/CommanderFeed";

// ── Types ──────────────────────────────────────────────────────────────────

interface Activity {
  id:        string;
  agent:     "Sentinel" | "Triage" | "Dispatch" | "Coordinator" | "Commander";
  event:     string;
  timestamp: string;
  status:    "thinking" | "done" | "error";
}

interface ResponderPosition {
  id:         string;
  name:       string;
  type:       string;
  lat:        number;
  lng:        number;
  target_lat: number;
  target_lng: number;
  active:     boolean;
}

type Tab = "map" | "incidents" | "crypto" | "fleet";

// ── Utility ────────────────────────────────────────────────────────────────

const uid = () => Math.random().toString(36).slice(2, 9);
const now = () => new Date().toISOString();

function addActivity(
  prev: Activity[],
  agent: Activity["agent"],
  event: string,
  status: Activity["status"] = "done"
): Activity[] {
  return [
    ...prev.slice(-49),
    { id: uid(), agent, event, timestamp: now(), status },
  ];
}

// ─────────────────────────────────────────────────────────────────────────────

export default function SentinelDashboard() {
  // ── State ──────────────────────────────────────────────────────────────────
  const [signals,           setSignals]           = useState<SignalData | null>(null);
  const [qml,               setQml]               = useState<QmlResult | null>(null);
  const [incidents,         setIncidents]         = useState<Incident[]>([]);
  const [responders,        setResponders]        = useState<Responder[]>([]);
  const [responderPositions,setResponderPositions] = useState<ResponderPosition[]>([]);
  const [activities,        setActivities]        = useState<Activity[]>([]);
  const [activeTab,         setActiveTab]         = useState<Tab>("map");
  const [creating,          setCreating]          = useState(false);
  const [massCasualty,      setMassCasualty]      = useState(false);
  const [wsStatus,          setWsStatus]          = useState<"connecting" | "live" | "fallback">("connecting");
  const [backendOk,         setBackendOk]         = useState(false);

  const wsRef = useRef<WebSocket | null>(null);

  // ── Health check ───────────────────────────────────────────────────────────
  useEffect(() => {
    api.health()
      .then(() => setBackendOk(true))
      .catch(() => setBackendOk(false));
  }, []);

  // ── Load initial data ─────────────────────────────────────────────────────
  useEffect(() => {
    api.getIncidents().then(setIncidents).catch(() => {});
    api.getResponders().then(setResponders).catch(() => {});

    setActivities((prev) => addActivity(prev, "Sentinel", "Quantum brain initialized — 6-qubit VQC online", "done"));
    setActivities((prev) => addActivity(prev, "Commander", "SENTINEL v2.0 — All systems nominal. Monitoring active.", "done"));
  }, []);

  // ── WebSocket live signal feed ────────────────────────────────────────────
  useEffect(() => {
    let destroyed = false;
    // Deduplication: track message IDs we've already processed
    // This prevents double-firing when React StrictMode creates 2 WS connections
    const seenIds = new Set<string>();

    function connect() {
      if (destroyed) return;
      const ws = new WebSocket("ws://localhost:8000/ws");
      wsRef.current = ws;

      ws.onopen  = () => setWsStatus("live");
      ws.onerror = () => setWsStatus("fallback");
      ws.onclose = () => {
        setWsStatus("fallback");
        if (!destroyed) setTimeout(connect, 10_000);
      };

      ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data);

          // Deduplicate by message id — drops duplicates from double WS connections
          const msgId = msg.id ?? `${msg.type}:${msg.timestamp}`;
          if (seenIds.has(msgId)) return;
          seenIds.add(msgId);
          if (seenIds.size > 200) {
            // Prevent unbounded growth
            const first = seenIds.values().next().value;
            if (first) seenIds.delete(first);
          }

          if (msg.type === "signals") {
            setSignals(msg.data);
            setQml(msg.qml_prediction);
            if (msg.responder_positions) {
              setResponderPositions(msg.responder_positions);
            }
          }
          if (msg.type === "new_incident") {
            setIncidents((prev) => [msg.data, ...prev].slice(0, 20));
          }
          if (msg.type === "agent_activity") {
            setActivities((prev) => {
              if (msg.status === "thinking") {
                return [...prev, { id: msg.id || uid(), agent: msg.agent, event: msg.event, timestamp: msg.timestamp, status: msg.status }].slice(-49);
              } else {
                const updated = [...prev];
                // Find and UPDATE the matching "thinking" entry instead of adding a new one
                const lastIdx = updated.findLastIndex((a) => a.agent === msg.agent && a.status === "thinking");
                if (lastIdx !== -1) {
                  updated[lastIdx] = { ...updated[lastIdx], status: msg.status, event: msg.event };
                } else {
                  updated.push({ id: msg.id || uid(), agent: msg.agent, event: msg.event, timestamp: msg.timestamp, status: msg.status });
                }
                return updated.slice(-49);
              }
            });
          }
        } catch {}
      };
    }

    connect();

    // REST fallback poll if WS unavailable
    const fallbackPoll = setInterval(async () => {
      if (wsStatus === "fallback") {
        try {
          const resp = await api.getSignals();
          setSignals(resp.signals);
          setQml(resp.qml_prediction);
        } catch {}
      }
    }, 10_000);

    return () => {
      destroyed = true;
      clearInterval(fallbackPoll);
      wsRef.current?.close();
    };
  }, []);


  // ── Create incident ───────────────────────────────────────────────────────
  const handleTriggerIncident = useCallback(async () => {
    if (creating) return;
    setCreating(true);

    const scenarios = [
      {
        lat: 12.9279, lng: 77.6271, severity: 4 as const,
        description: "Multi-vehicle pile-up — 3 critical casualties",
        location_name: "Koramangala 5th Block",
        required_units: { ambulance: 2, fire: 1, police: 2 },
      },
      {
        lat: 12.9698, lng: 77.7499, severity: 5 as const,
        description: "Building collapse — structural fire, multiple trapped",
        location_name: "Whitefield Tech Park",
        required_units: { ambulance: 3, fire: 2, police: 2 },
      },
      {
        lat: 12.8399, lng: 77.6770, severity: 3 as const,
        description: "Flash flood — residential area inundated",
        location_name: "Electronic City Phase 1",
        required_units: { ambulance: 1, fire: 2, police: 1 },
      },
    ];
    const scenario = scenarios[incidents.length % scenarios.length];

    try {
      const incident = await api.createIncident(scenario);
      setIncidents((prev) => [incident, ...prev].slice(0, 20));
      setResponders(await api.getResponders());
      // NOTE: Agent activity notifications come from the backend via WebSocket — no need to add them here
    } catch (err) {
      setActivities((prev) => addActivity(prev, "Sentinel", `Dispatch failed: ${String(err)}`, "error"));
    } finally {
      setCreating(false);
    }
  }, [creating, incidents.length]);

  // ── Mass casualty demo ────────────────────────────────────────────────────
  const handleMassCasualty = useCallback(async () => {
    if (massCasualty) return;
    setMassCasualty(true);
    setActivities((prev) => addActivity(prev, "Commander", "⚠️ MASS CASUALTY EVENT — Activating full swarm protocol", "thinking"));

    try {
      const result = await api.triggerMassCasualty();
      for (const inc of result.incidents) {
        setIncidents((prev) => [inc, ...prev].slice(0, 20));
      }
      setResponders(await api.getResponders());
      setActivities((prev) => addActivity(prev, "Commander", `${result.triggered} incidents active — all units deployed`, "done"));
    } catch {
      setActivities((prev) => addActivity(prev, "Commander", "Mass casualty trigger failed — check backend", "error"));
    } finally {
      setMassCasualty(false);
    }
  }, [massCasualty]);

  // ── Resolve incident ──────────────────────────────────────────────────────
  const handleResolve = useCallback(async (id: string) => {
    await api.updateIncidentStatus(id, "RESOLVED");
    setIncidents((prev) => prev.map((i) => i.id === id ? { ...i, status: "RESOLVED" } : i));
    setResponders(await api.getResponders());
    setActivities((prev) => addActivity(prev, "Coordinator", `INC-${id} resolved — units released`, "done"));
  }, []);

  // ── Derived stats ─────────────────────────────────────────────────────────
  const activeIncidents  = incidents.filter((i) => i.status === "ACTIVE").length;
  const availResponders  = responders.filter((r) => r.available).length;
  const alertLevel       = signals?.alert_level ?? "NORMAL";
  const alertColor =
    alertLevel === "CRITICAL" ? "var(--red)" :
    alertLevel === "HIGH"     ? "var(--red)" :
    alertLevel === "ELEVATED" ? "var(--amber)" :
    "var(--green)";

  // ─────────────────────────────────────────────────────────────────────────
  // Render
  // ─────────────────────────────────────────────────────────────────────────
  return (
    <div style={{ display: "grid", gridTemplateRows: "48px 1fr", height: "100vh", background: "var(--bg)", overflow: "hidden" }}>

      {/* ─── Top Nav Bar ─────────────────────────────────────────────────── */}
      <header style={{
        display: "flex", alignItems: "center", gap: 12,
        padding: "0 16px", background: "var(--surface)",
        borderBottom: "1px solid var(--border)",
        position: "relative", overflow: "hidden",
      }}>
        <div className="scan-line" />

        {/* Logo */}
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <div style={{
            width: 28, height: 28, borderRadius: 6,
            background: "linear-gradient(135deg, #00d4ff, #0088aa)",
            display: "flex", alignItems: "center", justifyContent: "center",
            fontSize: 14, fontWeight: 700, fontFamily: "var(--font-mono)",
          }}>S</div>
          <div>
            <div style={{ fontSize: 13, fontWeight: 700, letterSpacing: "0.06em", fontFamily: "var(--font-mono)" }}>
              SENTINEL
            </div>
            <div style={{ fontSize: 8, color: "var(--muted)", letterSpacing: "0.1em" }}>
              EMERGENCY INTELLIGENCE v2.0
            </div>
          </div>
        </div>

        {/* Alert level */}
        <div style={{
          marginLeft: 12, padding: "4px 12px",
          background: `${alertColor}18`, border: `1px solid ${alertColor}44`,
          borderRadius: 20,
        }}>
          <span className="mono" style={{ fontSize: 10, fontWeight: 700, color: alertColor }}>
            {alertLevel}
          </span>
        </div>

        {/* Live stats */}
        <div style={{ display: "flex", gap: 16, marginLeft: 16 }}>
          {[
            [`${activeIncidents}`, "Active Incidents", "var(--red)"],
            [`${availResponders}`, "Units Available", "var(--green)"],
            [`${Math.round((signals?.composite_risk ?? 0) * 100)}%`, "Risk Index", alertColor],
            [`${Math.round((qml?.emergency_probability ?? 0) * 100)}%`, "QML Probability", "var(--cyan)"],
          ].map(([val, label, color]) => (
            <div key={label} style={{ textAlign: "center" }}>
              <div className="mono" style={{ fontSize: 16, fontWeight: 700, color, lineHeight: 1 }}>{val}</div>
              <div style={{ fontSize: 8, color: "var(--muted)", marginTop: 1 }}>{label}</div>
            </div>
          ))}
        </div>

        {/* Status indicators */}
        <div style={{ marginLeft: "auto", display: "flex", alignItems: "center", gap: 10 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 5 }}>
            <div style={{
              width: 7, height: 7, borderRadius: "50%",
              background: backendOk ? "var(--green)" : "var(--red)",
              boxShadow: backendOk ? "0 0 5px var(--green)" : "none",
            }} />
            <span style={{ fontSize: 9, color: "var(--muted)" }}>
              {backendOk ? "BACKEND OK" : "BACKEND DOWN"}
            </span>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 5 }}>
            <div style={{
              width: 7, height: 7, borderRadius: "50%",
              background: wsStatus === "live" ? "var(--cyan)" : "var(--amber)",
              animation: wsStatus === "live" ? "pulse-cyan 1.5s infinite" : "none",
            }} />
            <span style={{ fontSize: 9, color: "var(--muted)" }}>
              {wsStatus === "live" ? "WS LIVE" : "WS FALLBACK"}
            </span>
          </div>
          <span className="mono" style={{ fontSize: 9, color: "var(--muted)" }}>
            🔐 PQC ACTIVE
          </span>
        </div>
      </header>

      {/* ─── Main Body ───────────────────────────────────────────────────── */}
      <div style={{ display: "grid", gridTemplateColumns: "260px 1fr 270px", overflow: "hidden" }}>

        {/* ─── LEFT PANEL ──────────────────────────────────────────────── */}
        <div style={{
          background: "var(--surface)", borderRight: "1px solid var(--border)",
          display: "flex", flexDirection: "column", overflow: "hidden",
        }}>
          {/* QML */}
          <div style={{ padding: 12, borderBottom: "1px solid var(--border)" }}>
            <div className="panel-header" style={{ padding: "0 0 8px", border: "none", background: "none" }}>
              <div className="dot dot-cyan animate-pulse-cyan" />
              <span className="label label-cyan">Quantum ML</span>
            </div>
            <QMLInsights qml={qml} />
          </div>

          {/* Signal Monitor */}
          <div style={{ padding: 12, flex: 1, overflowY: "auto" }}>
            <div className="panel-header" style={{ padding: "0 0 8px", border: "none", background: "none" }}>
              <div className="dot dot-amber" />
              <span className="label">Live Signals</span>
            </div>
            <SignalMonitor signals={signals} />
          </div>
        </div>

        {/* ─── CENTER PANEL ────────────────────────────────────────────── */}
        <div style={{
          display: "flex", flexDirection: "column", overflow: "hidden",
          background: "var(--bg)",
        }}>
          {/* Center toolbar */}
          <div style={{
            display: "flex", alignItems: "center", gap: 8, padding: "10px 16px",
            borderBottom: "1px solid var(--border)", background: "var(--surface)",
            flexShrink: 0,
          }}>
            {/* Tabs */}
            {(["map", "incidents", "crypto", "fleet"] as Tab[]).map((tab) => (
              <button
                key={tab}
                onClick={() => setActiveTab(tab)}
                style={{
                  padding: "5px 14px", borderRadius: 4, border: "none",
                  background:  activeTab === tab ? "rgba(0,212,255,0.15)" : "transparent",
                  color:       activeTab === tab ? "var(--cyan)"           : "var(--muted)",
                  fontSize:    11, fontWeight: 600, cursor: "pointer",
                  borderBottom: activeTab === tab ? "2px solid var(--cyan)" : "2px solid transparent",
                  transition:  "all 0.2s ease", textTransform: "uppercase", letterSpacing: "0.06em",
                }}
              >
                {tab === "map"       ? "🗺 Live Map"                        :
                 tab === "incidents" ? `Incidents (${activeIncidents})`     :
                 tab === "crypto"    ? "🔐 PQC"                             :
                                      `Fleet (${availResponders}/${responders.length})`}
              </button>
            ))}

            <div style={{ marginLeft: "auto", display: "flex", gap: 8 }}>
              <button
                id="btn-mass-casualty"
                onClick={handleMassCasualty}
                disabled={massCasualty || !backendOk}
                className="btn-secondary"
              >
                {massCasualty ? "Triggering…" : "🚨 Mass Casualty Demo"}
              </button>
              <button
                id="btn-trigger-incident"
                onClick={handleTriggerIncident}
                disabled={creating || !backendOk}
                className="btn-trigger"
              >
                {creating ? "Dispatching…" : "⚡ Trigger Incident"}
              </button>
            </div>
          </div>

          {/* Tab content */}
          <div style={{ flex: 1, overflowY: "auto", padding: activeTab === "map" ? 0 : 16 }}>

            {/* ── MAP TAB ── */}
            {activeTab === "map" && (
              <div style={{ height: "100%", display: "flex", flexDirection: "column" }}>
                {/* Live tactical map */}
                <div style={{ flex: 1, minHeight: 0 }}>
                  <MapView
                    incidents={incidents}
                    responders={responders}
                    responderPositions={responderPositions}
                    alertLevel={alertLevel}
                  />
                </div>
                {/* Commander feed below map */}
                <div style={{
                  height: 260, borderTop: "1px solid var(--border)",
                  background: "var(--surface)", flexShrink: 0, overflowY: "auto",
                }}>
                  <CommanderFeed
                    incidents={incidents}
                    alertLevel={alertLevel}
                    qmlProbability={qml?.emergency_probability ?? 0}
                  />
                </div>
              </div>
            )}
            {/* ── INCIDENTS TAB ── */}
            {activeTab === "incidents" && (
              <>
                {incidents.length === 0 && (
                  <div style={{
                    display: "flex", flexDirection: "column", alignItems: "center",
                    justifyContent: "center", height: "100%", gap: 12,
                    color: "var(--muted)",
                  }}>
                    <div style={{ fontSize: 48 }}>🛰</div>
                    <div className="label">No Active Incidents</div>
                    <div style={{ fontSize: 12 }}>System is monitoring. Click Trigger Incident to run a demo.</div>
                    {!backendOk && (
                      <div style={{
                        marginTop: 16, padding: "12px 16px",
                        background: "rgba(255,45,85,0.1)", border: "1px solid rgba(255,45,85,0.3)",
                        borderRadius: 6, fontSize: 12, color: "var(--red)", textAlign: "center",
                      }}>
                        ⚠️ Backend offline<br/>
                        <span style={{ fontSize: 10, color: "var(--muted)" }}>
                          Run: <code style={{ fontFamily: "var(--font-mono)" }}>cd backend && uvicorn main:app --port 8000</code>
                        </span>
                      </div>
                    )}
                  </div>
                )}
                {incidents.map((incident) => (
                  <IncidentCard
                    key={incident.id}
                    incident={incident}
                    onResolve={incident.status === "ACTIVE" ? handleResolve : undefined}
                  />
                ))}
              </>
            )}

            {activeTab === "crypto" && (
              <div>
                <div style={{ marginBottom: 16 }}>
                  <h2 style={{ fontSize: 14, fontWeight: 700, marginBottom: 4, fontFamily: "var(--font-mono)" }}>
                    Post-Quantum Cryptography
                  </h2>
                  <p style={{ fontSize: 11, color: "var(--muted)", lineHeight: 1.6 }}>
                    Every agent decision is cryptographically signed using CRYSTALS-Dilithium3 (NIST FIPS 204).
                    Key exchange uses CRYSTALS-Kyber768 (NIST FIPS 203). Both are resistant to quantum computer attacks.
                  </p>
                </div>
                <CryptoVerifier />
              </div>
            )}

            {activeTab === "fleet" && (
              <div>
                <div style={{ marginBottom: 12 }}>
                  <h2 style={{ fontSize: 14, fontWeight: 700, marginBottom: 4, fontFamily: "var(--font-mono)" }}>
                    Responder Fleet
                  </h2>
                </div>
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                  {responders.map((r) => (
                    <div key={r.id} style={{
                      background: "var(--surface)", border: "1px solid var(--border)",
                      borderRadius: 6, padding: "10px 12px",
                      borderLeft: `3px solid ${r.available ? "var(--green)" : "var(--red)"}`,
                    }}>
                      <div style={{ display: "flex", justifyContent: "space-between" }}>
                        <span style={{ fontSize: 12, fontWeight: 600 }}>{r.name}</span>
                        <span style={{
                          fontSize: 9, padding: "2px 6px", borderRadius: 3,
                          background: r.available ? "rgba(0,255,157,0.12)" : "rgba(255,45,85,0.12)",
                          color: r.available ? "var(--green)" : "var(--red)",
                          fontWeight: 700,
                        }}>
                          {r.available ? "AVAILABLE" : "DEPLOYED"}
                        </span>
                      </div>
                      <div style={{ fontSize: 9, color: "var(--muted)", marginTop: 4 }}>
                        {r.type.toUpperCase()} · {r.id}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>

        {/* ─── RIGHT PANEL ─────────────────────────────────────────────── */}
        <div style={{
          background: "var(--surface)", borderLeft: "1px solid var(--border)",
          display: "flex", flexDirection: "column", overflow: "hidden",
        }}>
          {/* Agent Feed */}
          <div style={{ borderBottom: "1px solid var(--border)", flexShrink: 0 }}>
            <div className="panel-header">
              <div className="dot dot-amber animate-pulse-cyan" />
              <span className="label">Agent Swarm</span>
              <span style={{ marginLeft: "auto", fontSize: 9, color: "var(--muted)" }}>5 agents</span>
            </div>
            <AgentActivityFeed activities={activities} />
          </div>

          {/* MCP / Fleet status */}
          <div style={{ flex: 1, overflowY: "auto" }}>
            <div className="panel-header">
              <div className="dot dot-green" />
              <span className="label">Fleet & Services</span>
            </div>
            <div style={{ padding: 12 }}>
              <MCPConnectorStatus responders={responders} />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
