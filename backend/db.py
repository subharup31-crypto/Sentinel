"""
SENTINEL — Database Handler (Supabase)
Thread-safe persistent storage for responders, incidents, and audit log.
Migrated from local SQLite to cloud-native PostgreSQL.
"""

import os
import json
import uuid
import logging
from datetime import datetime
from typing import Optional, List, Dict
from dotenv import load_dotenv

# Optional: Supabase client
try:
    from supabase import create_client, Client
    HAS_SUPABASE = True
except ImportError:
    HAS_SUPABASE = False

load_dotenv()

# We try to use Supabase, but if credentials aren't set, we log a warning.
# The user needs to manually run the supabase_schema.sql first.
SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", os.getenv("SUPABASE_KEY", ""))

client: Optional['Client'] = None
if HAS_SUPABASE and SUPABASE_URL and SUPABASE_KEY:
    try:
        client = create_client(SUPABASE_URL, SUPABASE_KEY)
        logging.info("Connected to Supabase")
    except Exception as e:
        logging.error(f"Failed to connect to Supabase: {e}")
else:
    logging.warning("Supabase credentials missing or supabase-py not installed. Ensure .env has SUPABASE_URL and SUPABASE_KEY.")

def _get_client():
    if not client:
        raise RuntimeError("Supabase client is not initialized.")
    return client

# ─── Responders ──────────────────────────────────────────────────────────────

def get_all_responders() -> List[Dict]:
    c = _get_client()
    resp = c.table("responders").select("*").execute()
    return resp.data

def get_available_responders(unit_type: Optional[str] = None) -> List[Dict]:
    c = _get_client()
    q = c.table("responders").select("*").eq("available", True)
    if unit_type:
        q = q.eq("type", unit_type)
    resp = q.execute()
    return resp.data

def set_responder_availability(responder_id: str, available: bool):
    c = _get_client()
    now = datetime.utcnow().isoformat()
    c.table("responders").update({"available": available, "last_updated": now}).eq("id", responder_id).execute()

def upsert_responder(data: Dict):
    c = _get_client()
    data["last_updated"] = datetime.utcnow().isoformat()
    c.table("responders").upsert(data, on_conflict="id").execute()

# ─── Incidents ────────────────────────────────────────────────────────────────

def save_incident(incident: Dict):
    c = _get_client()
    data = {
        "id": incident["id"],
        "lat": incident["lat"],
        "lng": incident["lng"],
        "severity": incident["severity"],
        "description": incident["description"],
        "location_name": incident["location_name"],
        "status": incident.get("status", "ACTIVE"),
        "created_at": incident.get("created_at", datetime.utcnow().isoformat()),
        "dispatch_json": incident.get("dispatch"),
        "qml_json": incident.get("qml"),
        "crypto_json": incident.get("crypto"),
    }
    c.table("incidents").insert(data).execute()

def get_all_incidents() -> List[Dict]:
    c = _get_client()
    resp = c.table("incidents").select("*").order("created_at", desc=True).execute()
    result = []
    for d in resp.data:
        # Re-map JSON fields back to expected dict shape
        d["dispatch"] = d.pop("dispatch_json", None)
        d["qml"] = d.pop("qml_json", None)
        d["crypto"] = d.pop("crypto_json", None)
        result.append(d)
    return result

def update_incident_status(incident_id: str, status: str):
    c = _get_client()
    c.table("incidents").update({"status": status}).eq("id", incident_id).execute()

# ─── Audit Log ───────────────────────────────────────────────────────────────

def log_audit(
    event_type: str,
    agent_name: str,
    decision: str,
    reasoning: str = "",
    signature: str = "",
    public_key: str = "",
    incident_id: Optional[str] = None,
):
    import hashlib
    c = _get_client()
    record_id = str(uuid.uuid4())
    ts = datetime.utcnow().isoformat()

    # Canonical payload for tamper detection (matches pqc/audit.py format)
    payload = json.dumps({
        "id": record_id,
        "timestamp": ts,
        "agent": agent_name,
        "event_type": event_type,
        "decision": decision,
        "incident_id": incident_id,
    }, sort_keys=True)
    digest = hashlib.sha3_256(payload.encode()).hexdigest()

    data = {
        "id": record_id,
        "timestamp": ts,
        "event_type": event_type,
        "agent_name": agent_name,
        "decision": decision,
        "reasoning": reasoning,
        "signature": signature,
        "public_key": public_key,
        "digest": digest,
        "incident_id": incident_id,
    }
    c.table("audit_log").insert(data).execute()

def get_audit_log(incident_id: Optional[str] = None) -> List[Dict]:
    c = _get_client()
    q = c.table("audit_log").select("*")
    if incident_id:
        q = q.eq("incident_id", incident_id)
    resp = q.order("timestamp", desc=True).limit(100).execute()
    return resp.data

# ─── Agent Semantic Memory ───────────────────────────────────────────────────

def store_incident_embedding(incident_id: str, embedding: List[float]):
    """Update the incident with its semantic embedding vector."""
    c = _get_client()
    c.table("incidents").update({"context_embedding": embedding}).eq("id", incident_id).execute()

def search_similar_incidents(query_embedding: List[float], threshold: float = 0.5, count: int = 5) -> List[Dict]:
    """Search for past incidents using the custom match_incidents RPC function."""
    c = _get_client()
    resp = c.rpc("match_incidents", {
        "query_embedding": query_embedding,
        "match_threshold": threshold,
        "match_count": count
    }).execute()
    return resp.data
