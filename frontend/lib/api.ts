/**
 * SENTINEL — Backend API Client
 * Typed wrappers around all FastAPI endpoints.
 */

const BACKEND = process.env.NEXT_PUBLIC_BACKEND_URL || "http://localhost:8000";

async function apiFetch<T>(path: string, opts?: RequestInit): Promise<T> {
  const res = await fetch(`${BACKEND}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText);
    throw new Error(`API ${path} → ${res.status}: ${text}`);
  }
  return res.json() as Promise<T>;
}

// ── Types ─────────────────────────────────────────────────────────────────

export interface QmlResult {
  emergency_predicted:   boolean;
  emergency_probability: number;
  confidence:            number;
  rf_probability:        number;
  rf_prediction:         number;
  rf_available:          boolean;
  vqc_probability:       number;
  vqc_prediction:        number;
  vqc_confidence:        number;
  vqc_raw:               number;
  model_info:            Record<string, string>;
  input_features:        Record<string, number>;
  circuit_info:          Record<string, unknown>;
}

export interface SignalData {
  weather_risk:     number;
  seismic_risk:     number;
  traffic_anomaly:  number;
  social_score:     number;
  time_of_day:      number;
  historical_rate:  number;
  composite_risk:   number;
  alert_level:      "NORMAL" | "ELEVATED" | "HIGH" | "CRITICAL";
  city:             string;
  timestamp:        string;
  sources:          Record<string, string>;
  weather_detail:   Record<string, unknown>;
  seismic_detail:   Record<string, unknown>;
}

export interface Responder {
  id:        string;
  name:      string;
  type:      "ambulance" | "fire" | "police";
  lat:       number;
  lng:       number;
  available: number;
}

export interface DispatchAssignment {
  unit_id:     string;
  unit_name:   string;
  unit_type:   string;
  distance_m:  number;
  eta_minutes: number;
  priority:    "IMMEDIATE" | "URGENT" | "ROUTINE";
}

export interface DispatchResult {
  solver:        string;
  incident_id:   string;
  assigned:      DispatchAssignment[];
  total_assigned: number;
  unmet_demand:  Record<string, number>;
  reasoning:     string[];
  solve_time_ms: number;
  coverage:      number;
}

export interface Incident {
  id:            string;
  lat:           number;
  lng:           number;
  severity:      number;
  description:   string;
  location_name: string;
  status:        string;
  created_at:    string;
  dispatch:      DispatchResult | null;
  qml:           QmlResult | null;
  crypto:        Record<string, unknown> | null;
}

export interface AuditRecord {
  id:          string;
  timestamp:   string;
  event_type:  string;
  agent_name:  string;
  decision:    string;
  reasoning:   string;
  signature:   string;
  incident_id: string | null;
}

// ── API calls ─────────────────────────────────────────────────────────────

export const api = {
  // Signals
  getSignals: () =>
    apiFetch<{ signals: SignalData; qml_prediction: QmlResult }>("/signals"),

  // QML
  qmlPredict: (data: Record<string, number>) =>
    apiFetch<QmlResult>("/qml/predict", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  getModelInfo: () =>
    apiFetch<Record<string, unknown>>("/qml/model-info"),

  // Incidents
  getIncidents: () =>
    apiFetch<Incident[]>("/incidents"),

  createIncident: (data: {
    lat: number; lng: number; severity: number;
    description: string; location_name: string;
    required_units: Record<string, number>;
  }) =>
    apiFetch<Incident>("/incidents", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  updateIncidentStatus: (id: string, status: string) =>
    apiFetch<{ ok: boolean }>(`/incidents/${id}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    }),

  // Responders
  getResponders: () =>
    apiFetch<Responder[]>("/responders"),

  // Crypto
  getCryptoInfo: () =>
    apiFetch<Record<string, unknown>>("/crypto/system-info"),

  signMessage: (message: string) =>
    apiFetch<Record<string, unknown>>("/crypto/sign", {
      method: "POST",
      body: JSON.stringify({ message }),
    }),

  verifyMessage: (message: string, signature: string, public_key: string) =>
    apiFetch<{ valid: boolean }>("/crypto/verify", {
      method: "POST",
      body: JSON.stringify({ message, signature, public_key }),
    }),

  // Audit
  getAuditLog: (incidentId?: string) =>
    apiFetch<AuditRecord[]>(
      `/audit${incidentId ? `?incident_id=${incidentId}` : ""}`
    ),

  checkIntegrity: () =>
    apiFetch<Record<string, unknown>>("/audit/integrity"),

  // Demo
  triggerMassCasualty: () =>
    apiFetch<{ triggered: number; incidents: Incident[] }>(
      "/demo/mass-casualty",
      { method: "POST" }
    ),

  // Health
  health: () => apiFetch<Record<string, unknown>>("/health"),
};
