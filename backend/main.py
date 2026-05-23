"""
SENTINEL — FastAPI Backend v2.1
Autonomous Emergency Intelligence Platform

Architecture:
  - Dual-path ML: RF (primary) + VQC (quantum validation)
  - Tiered dispatch: Greedy Haversine (primary) + QUBO SA (validation)
  - PQC: Dilithium3 signatures + Kyber768 KEM (with graceful fallback)
  - SQLite persistence: responders, incidents, audit log
  - WebSocket: live signal + QML predictions + responder positions
  - Async PQC signing: never blocks the event loop
  - Responder simulation: units animate toward active incidents on map
"""

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import List, Optional, Dict
import asyncio, json, uuid, os, math
from datetime import datetime

# ── Internal modules ──────────────────────────────────────────────────────────
import db
from pqc.crypto import pqc
from pqc.audit import audit
from optimization.dispatch import optimize_dispatch, Responder, Incident
from signals.monitor import aggregate_signals
from qml.predict import run_prediction
from agents.orchestrator import run_master_agent


# ── Responder position simulation ─────────────────────────────────────────────
# Tracks live (simulated) positions of responders moving toward incidents
_responder_positions: Dict[str, Dict] = {}  # id → {lat, lng, target_lat, target_lng, speed}
_MOVE_STEP = 0.0004  # ~44m per tick at 5s interval = ~32 km/h

# ── App ───────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="SENTINEL Emergency Intelligence Platform",
    version="2.0.0",
    description="Quantum ML + PQC + AI Agents for autonomous emergency dispatch",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Generate system keys once at startup ─────────────────────────────────────
print("\n[SENTINEL] Generating PQC system keys...")
SENTINEL_KEM_KEYS = pqc.generate_kem_keypair()
SENTINEL_SIG_KEYS = pqc.generate_sig_keypair()
print(f"[SENTINEL] KEM: {SENTINEL_KEM_KEYS['algorithm']}")
print(f"[SENTINEL] SIG: {SENTINEL_SIG_KEYS['algorithm']}\n")

# ── WebSocket connection manager ──────────────────────────────────────────────
_active_ws: List[WebSocket] = []


async def _broadcast(message: dict):
    dead = []
    for ws in _active_ws:
        try:
            await ws.send_json(message)
        except Exception:
            dead.append(ws)
    for ws in dead:
        try:
            _active_ws.remove(ws)
        except ValueError:
            pass


# ─────────────────────────────────────────────────────────────────────────────
# WebSocket — live signal + QML feed
# ─────────────────────────────────────────────────────────────────────────────

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    _active_ws.append(websocket)
    try:
        while True:
            signals = await aggregate_signals()

            # Build QML feature vector from live signals
            signal_features = {
                "weather_risk":       signals.get("weather_risk", 0.1),
                "social_score":       signals.get("social_score", 0.1),
                "traffic_anomaly":    signals.get("traffic_anomaly", 0.1),
                "time_of_day":        signals.get("time_of_day", 0.5),
                "historical_rate":    signals.get("historical_rate", 0.28),
                "signal_correlation": signals.get("signal_correlation", 0.1),
            }
            qml_result = run_prediction(signal_features)

            # Advance responder positions toward their targets
            _tick_responder_positions()

            await websocket.send_json({
                "type":               "signals",
                "data":               signals,
                "qml_prediction":     qml_result,
                "responder_positions": list(_responder_positions.values()),
                "timestamp":          datetime.utcnow().isoformat(),
            })
            await asyncio.sleep(5)

    except WebSocketDisconnect:
        try:
            _active_ws.remove(websocket)
        except ValueError:
            pass


def _tick_responder_positions():
    """Move each tracked responder one step toward their target incident."""
    done = []
    for rid, pos in _responder_positions.items():
        if not pos.get("active"):
            continue
        dlat = pos["target_lat"] - pos["lat"]
        dlng = pos["target_lng"] - pos["lng"]
        dist = math.sqrt(dlat**2 + dlng**2)
        if dist < _MOVE_STEP * 0.5:
            # Arrived
            pos["lat"] = pos["target_lat"]
            pos["lng"] = pos["target_lng"]
            pos["active"] = False
            done.append(rid)
        else:
            step = _MOVE_STEP / dist
            pos["lat"] = round(pos["lat"] + dlat * step, 6)
            pos["lng"] = round(pos["lng"] + dlng * step, 6)


def _dispatch_responder_to_incident(unit_id: str, unit_name: str, unit_type: str,
                                    from_lat: float, from_lng: float,
                                    to_lat: float, to_lng: float):
    """Register a responder for animated movement on the map."""
    _responder_positions[unit_id] = {
        "id":         unit_id,
        "name":       unit_name,
        "type":       unit_type,
        "lat":        from_lat,
        "lng":        from_lng,
        "target_lat": to_lat,
        "target_lng": to_lng,
        "active":     True,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Pydantic models
# ─────────────────────────────────────────────────────────────────────────────

class IncidentCreate(BaseModel):
    lat:            float
    lng:            float
    severity:       int = Field(..., ge=1, le=5)
    description:    str
    location_name:  str
    required_units: Dict[str, int] = Field(
        default={"ambulance": 1, "fire": 1, "police": 1}
    )


class ResponderCreate(BaseModel):
    name:      str
    type:      str
    lat:       float
    lng:       float
    available: bool = True


# ─────────────────────────────────────────────────────────────────────────────
# Incidents
# ─────────────────────────────────────────────────────────────────────────────

async def _run_llm_agents(incident_data: dict, qml_probability: float):
    """Run the OpenRouter LLM Agents in the background via the Master Orchestrator."""
    loop = asyncio.get_running_loop()
    
    def on_event(agent: str, event: str, status: str):
        msg = {
            "id": str(uuid.uuid4()),
            "type": "agent_activity",
            "agent": agent,
            "event": event,
            "status": status,
            "timestamp": datetime.utcnow().isoformat() + "Z",
        }
        asyncio.run_coroutine_threadsafe(_broadcast(msg), loop)

    await asyncio.to_thread(run_master_agent, incident_data, qml_probability, on_event)


@app.post("/incidents")
async def create_incident(data: IncidentCreate, background_tasks: BackgroundTasks):
    incident_id = str(uuid.uuid4())[:8].upper()

    # ── Step 1: Deterministic dispatch (sub-millisecond) ─────────────────────
    responder_rows = db.get_available_responders()
    responders = [
        Responder(
            id=r["id"], name=r["name"], type=r["type"],
            lat=r["lat"], lng=r["lng"], available=bool(r["available"])
        )
        for r in responder_rows
    ]
    incident_obj = Incident(
        id=incident_id, lat=data.lat, lng=data.lng,
        severity=data.severity, required_units=data.required_units
    )
    dispatch_result = optimize_dispatch(responders, incident_obj, run_qubo=True)

    # Mark dispatched units as unavailable + register for map animation
    for unit in dispatch_result.get("assigned", []):
        db.set_responder_availability(unit["unit_id"], False)
        # Find responder's current lat/lng for animation
        r_match = next((r for r in responders if r.id == unit["unit_id"]), None)
        if r_match:
            _dispatch_responder_to_incident(
                unit["unit_id"], unit.get("unit_name", unit["unit_id"]),
                unit.get("unit_type", "unknown"),
                r_match.lat, r_match.lng,
                data.lat, data.lng,
            )

    # ── Step 2: QML prediction for this incident ──────────────────────────────
    qml_result = run_prediction({
        "weather_risk":       0.6,
        "social_score":       data.severity / 5,
        "traffic_anomaly":    0.5,
        "time_of_day":        datetime.now().hour / 24,
        "historical_rate":    0.4,
        "signal_correlation": data.severity / 5,
    })

    # ── Step 3: PQC sign the decision (async — never blocks) ─────────────────
    decision_text = (
        f"INCIDENT {incident_id}: Dispatching "
        f"{dispatch_result['total_assigned']} units to {data.location_name} "
        f"[severity={data.severity}/5]"
    )
    signed = await asyncio.to_thread(
        pqc.sign_message, decision_text, SENTINEL_SIG_KEYS["secret_key"]
    )

    # ── Step 4: Audit log ─────────────────────────────────────────────────────
    audit.log_decision(
        agent_name="DispatchOptimizer",
        event_type="DISPATCH",
        decision=decision_text,
        reasoning=" | ".join(dispatch_result.get("reasoning", [])),
        incident_id=incident_id,
        signature=signed["signature"],
    )

    # ── Step 5: Persist ───────────────────────────────────────────────────────
    incident_record = {
        "id":            incident_id,
        "lat":           data.lat,
        "lng":           data.lng,
        "severity":      data.severity,
        "description":   data.description,
        "location_name": data.location_name,
        "status":        "ACTIVE",
        "created_at":    datetime.utcnow().isoformat(),
        "dispatch":      dispatch_result,
        "qml":           qml_result,
        "crypto": {
            "algorithm":        signed["algorithm"],
            "signature_preview": signed["signature"][:48] + "...",
            "digest":           signed["digest"],
            "timestamp":        signed["timestamp"],
        },
    }
    db.save_incident(incident_record)

    # ── Step 6: Trigger LLM Agents ────────────────────────────────────────────
    background_tasks.add_task(_run_llm_agents, incident_record, qml_result.get("emergency_probability", 0.0))

    # ── Step 7: Broadcast to all WebSocket clients ────────────────────────────
    await _broadcast({"type": "new_incident", "data": incident_record})

    return incident_record



@app.get("/incidents")
async def get_incidents():
    return db.get_all_incidents()


@app.patch("/incidents/{incident_id}/status")
async def update_incident_status(incident_id: str, body: dict):
    status = body.get("status", "RESOLVED")
    db.update_incident_status(incident_id, status)

    # Release responders when incident is resolved
    if status in ("RESOLVED", "CLOSED"):
        incident_list = db.get_all_incidents()
        for inc in incident_list:
            if inc["id"] == incident_id and inc.get("dispatch"):
                for unit in inc["dispatch"].get("assigned", []):
                    db.set_responder_availability(unit["unit_id"], True)

    await _broadcast({"type": "incident_updated", "incident_id": incident_id, "status": status})
    return {"ok": True, "incident_id": incident_id, "status": status}


# ─────────────────────────────────────────────────────────────────────────────
# Responders
# ─────────────────────────────────────────────────────────────────────────────

@app.get("/responders")
async def get_responders():
    return db.get_all_responders()


@app.post("/responders")
async def add_responder(data: ResponderCreate):
    rid = f"{data.type[:3]}-{str(uuid.uuid4())[:4]}"
    db.upsert_responder({
        "id": rid, "name": data.name, "type": data.type,
        "lat": data.lat, "lng": data.lng, "available": data.available,
    })
    return {"ok": True, "id": rid}


@app.patch("/responders/{responder_id}/availability")
async def set_availability(responder_id: str, body: dict):
    db.set_responder_availability(responder_id, bool(body.get("available", True)))
    return {"ok": True}


# ─────────────────────────────────────────────────────────────────────────────
# QML endpoints
# ─────────────────────────────────────────────────────────────────────────────

@app.post("/qml/predict")
async def qml_predict(data: dict):
    """Run QML prediction on arbitrary signal data."""
    result = run_prediction(data)
    # Sign the QML prediction result
    signed = await asyncio.to_thread(
        pqc.sign_message,
        f"QML_PREDICTION:{result['emergency_probability']}",
        SENTINEL_SIG_KEYS["secret_key"],
    )
    result["pqc_signature_preview"] = signed["signature"][:48] + "..."
    result["signed_by"] = signed["algorithm"]
    return result


@app.get("/qml/model-info")
async def qml_model_info():
    """Return training metrics and model architecture."""
    import json as _json
    history_path = os.path.join(
        os.path.dirname(__file__), "qml", "saved", "training_history.json"
    )
    history = {}
    if os.path.exists(history_path):
        with open(history_path) as f:
            history = _json.load(f)

    weights_exist = os.path.exists(
        os.path.join(os.path.dirname(__file__), "qml", "saved", "weights.npy")
    )
    rf_exists = os.path.exists(
        os.path.join(os.path.dirname(__file__), "qml", "saved", "rf_model.pkl")
    )

    return {
        "vqc": {
            "model_type":       "Variational Quantum Classifier",
            "framework":        "PennyLane",
            "backend":          "default.qubit (quantum simulator)",
            "n_qubits":         6,
            "n_layers":         3,
            "n_parameters":     36,
            "embedding":        "AngleEmbedding (Y)",
            "entanglement":     "circular CNOT",
            "gradient":         "parameter-shift rule",
            "trained":          weights_exist,
            "best_val_f1":      history.get("best_val_f1"),
            "vqc_test_f1":      history.get("vqc_test_f1"),
        },
        "random_forest": {
            "model_type":       "RandomForestClassifier",
            "n_estimators":     200,
            "max_depth":        12,
            "trained":          rf_exists,
            "metrics":          history.get("rf_metrics"),
        },
        "ensemble": {
            "strategy":         "weighted 70% RF + 30% VQC",
            "primary":          "RandomForest (dispatch decision)",
            "secondary":        "VQC (quantum validation)",
        },
        "features": [
            "weather_risk", "social_score", "traffic_anomaly",
            "time_of_day", "historical_rate", "signal_correlation",
        ],
        "training_history": history.get("history", []),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Signals
# ─────────────────────────────────────────────────────────────────────────────

@app.get("/signals")
async def get_signals():
    """REST fallback for clients that can't use WebSocket."""
    signals = await aggregate_signals()
    qml_result = run_prediction({
        "weather_risk":       signals.get("weather_risk", 0.1),
        "social_score":       signals.get("social_score", 0.1),
        "traffic_anomaly":    signals.get("traffic_anomaly", 0.1),
        "time_of_day":        signals.get("time_of_day", 0.5),
        "historical_rate":    signals.get("historical_rate", 0.28),
        "signal_correlation": signals.get("signal_correlation", 0.1),
    })
    return {"signals": signals, "qml_prediction": qml_result}


# ─────────────────────────────────────────────────────────────────────────────
# Cryptography
# ─────────────────────────────────────────────────────────────────────────────

@app.get("/crypto/system-info")
async def crypto_system_info():
    return {
        **pqc.system_info(),
        "kem_public_key_preview":  SENTINEL_KEM_KEYS["public_key"][:64] + "...",
        "sig_public_key_preview":  SENTINEL_SIG_KEYS["public_key"][:64] + "...",
        "kem_key_size_pk": SENTINEL_KEM_KEYS.get("key_size_pk"),
        "sig_key_size_pk": SENTINEL_SIG_KEYS.get("key_size_pk"),
    }


@app.post("/crypto/sign")
async def sign_message(body: dict):
    message = body.get("message", "")
    signed = await asyncio.to_thread(
        pqc.sign_message, message, SENTINEL_SIG_KEYS["secret_key"]
    )
    return signed


@app.post("/crypto/verify")
async def verify_message(body: dict):
    return pqc.verify_signature(
        body.get("message", ""),
        body.get("signature", ""),
        body.get("public_key", SENTINEL_SIG_KEYS["public_key"]),
    )


# ─────────────────────────────────────────────────────────────────────────────
# Audit
# ─────────────────────────────────────────────────────────────────────────────

@app.get("/audit")
async def get_audit(incident_id: Optional[str] = None):
    records = audit.get_audit_log(incident_id)
    # Truncate signatures for display
    for r in records:
        if r.get("signature") and len(r["signature"]) > 64:
            r["signature"] = r["signature"][:64] + "..."
    return records


@app.get("/audit/integrity")
async def check_integrity():
    return audit.verify_chain_integrity()


# ─────────────────────────────────────────────────────────────────────────────
# Demo — Mass Casualty Scenario
# ─────────────────────────────────────────────────────────────────────────────

@app.post("/demo/mass-casualty")
async def trigger_mass_casualty(background_tasks: BackgroundTasks):
    """Trigger 3 simultaneous incidents for demo purposes."""
    scenarios = [
        {
            "lat": 12.9279, "lng": 77.6271, "severity": 5,
            "description": "Mass casualty — building collapse with structural fire",
            "location_name": "Koramangala 5th Block",
            "required_units": {"ambulance": 3, "fire": 2, "police": 2},
        },
        {
            "lat": 12.9698, "lng": 77.7499, "severity": 4,
            "description": "Multi-vehicle pile-up — highway obstruction",
            "location_name": "Whitefield Main Road",
            "required_units": {"ambulance": 2, "fire": 1, "police": 2},
        },
        {
            "lat": 12.8399, "lng": 77.6770, "severity": 3,
            "description": "Flash flood — residential area inundation",
            "location_name": "Electronic City Phase 1",
            "required_units": {"ambulance": 1, "fire": 2, "police": 1},
        },
    ]
    results = []
    for scenario in scenarios:
        result = await create_incident(IncidentCreate(**scenario), background_tasks)
        results.append(result)
        await asyncio.sleep(0.8)

    return {
        "triggered":     len(results),
        "incidents":     results,
        "demo_message":  "MASS CASUALTY SCENARIO ACTIVE — All units dispatched",
    }


# ─────────────────────────────────────────────────────────────────────────────
# Health
# ─────────────────────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {
        "status":  "operational",
        "version": "2.0.0",
        "crypto":  pqc.system_info(),
        "timestamp": datetime.utcnow().isoformat(),
    }


@app.get("/")
async def root():
    return {
        "name":    "SENTINEL Emergency Intelligence Platform",
        "version": "2.0.0",
        "docs":    "/docs",
        "health":  "/health",
    }
