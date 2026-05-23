"""
SENTINEL — SQLite Database Handler
Thread-safe persistent storage for responders, incidents, and audit log.
"""

import sqlite3
import threading
import uuid
from datetime import datetime
from typing import Optional, List, Dict

DB_PATH = "sentinel.db"
_lock = threading.Lock()


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")  # Write-Ahead Logging for concurrency
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    """Create all tables if they don't exist."""
    with _lock:
        conn = get_connection()
        try:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS responders (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    type TEXT NOT NULL CHECK(type IN ('ambulance','fire','police')),
                    lat REAL NOT NULL,
                    lng REAL NOT NULL,
                    available INTEGER NOT NULL DEFAULT 1,
                    last_updated TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS incidents (
                    id TEXT PRIMARY KEY,
                    lat REAL NOT NULL,
                    lng REAL NOT NULL,
                    severity INTEGER NOT NULL CHECK(severity BETWEEN 1 AND 5),
                    description TEXT NOT NULL,
                    location_name TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'ACTIVE',
                    created_at TEXT NOT NULL,
                    dispatch_json TEXT,
                    qml_json TEXT,
                    crypto_json TEXT
                );

                CREATE TABLE IF NOT EXISTS audit_log (
                    id TEXT PRIMARY KEY,
                    timestamp TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    agent_name TEXT NOT NULL,
                    decision TEXT NOT NULL,
                    reasoning TEXT,
                    signature TEXT,
                    public_key TEXT,
                    incident_id TEXT,
                    FOREIGN KEY (incident_id) REFERENCES incidents(id)
                );
            """)
            conn.commit()

            # Seed responders if table is empty
            count = conn.execute("SELECT COUNT(*) FROM responders").fetchone()[0]
            if count == 0:
                _seed_responders(conn)

        finally:
            conn.close()


def _seed_responders(conn: sqlite3.Connection):
    now = datetime.utcnow().isoformat()
    fleet = [
        ("amb-1", "Ambulance Alpha",   "ambulance", 12.9279, 77.6271, 1),
        ("amb-2", "Ambulance Bravo",   "ambulance", 12.9698, 77.7499, 1),
        ("amb-3", "Ambulance Charlie", "ambulance", 12.8399, 77.6770, 1),
        ("fire-1","Fire Unit Delta",   "fire",      13.0352, 77.5970, 1),
        ("fire-2","Fire Unit Echo",    "fire",      12.9591, 77.6974, 1),
        ("pol-1", "Police Foxtrot",    "police",    12.9716, 77.5946, 1),
        ("pol-2", "Police Golf",       "police",    12.9279, 77.6271, 1),
        ("pol-3", "Police Hotel",      "police",    12.9698, 77.7499, 0),
    ]
    conn.executemany(
        "INSERT INTO responders VALUES (?,?,?,?,?,?,?)",
        [(r[0], r[1], r[2], r[3], r[4], r[5], now) for r in fleet]
    )
    conn.commit()


# ─── Responders ──────────────────────────────────────────────────────────────

def get_all_responders() -> List[Dict]:
    with _lock:
        conn = get_connection()
        try:
            rows = conn.execute("SELECT * FROM responders").fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def get_available_responders(unit_type: Optional[str] = None) -> List[Dict]:
    with _lock:
        conn = get_connection()
        try:
            if unit_type:
                rows = conn.execute(
                    "SELECT * FROM responders WHERE available=1 AND type=?", (unit_type,)
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM responders WHERE available=1"
                ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def set_responder_availability(responder_id: str, available: bool):
    with _lock:
        conn = get_connection()
        try:
            conn.execute(
                "UPDATE responders SET available=?, last_updated=? WHERE id=?",
                (1 if available else 0, datetime.utcnow().isoformat(), responder_id)
            )
            conn.commit()
        finally:
            conn.close()


def upsert_responder(data: Dict):
    with _lock:
        conn = get_connection()
        try:
            conn.execute("""
                INSERT INTO responders (id, name, type, lat, lng, available, last_updated)
                VALUES (:id, :name, :type, :lat, :lng, :available, :last_updated)
                ON CONFLICT(id) DO UPDATE SET
                    name=excluded.name, lat=excluded.lat, lng=excluded.lng,
                    available=excluded.available, last_updated=excluded.last_updated
            """, {**data, "last_updated": datetime.utcnow().isoformat()})
            conn.commit()
        finally:
            conn.close()


# ─── Incidents ────────────────────────────────────────────────────────────────

def save_incident(incident: Dict):
    import json
    with _lock:
        conn = get_connection()
        try:
            conn.execute("""
                INSERT INTO incidents
                    (id, lat, lng, severity, description, location_name, status,
                     created_at, dispatch_json, qml_json, crypto_json)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)
            """, (
                incident["id"], incident["lat"], incident["lng"],
                incident["severity"], incident["description"],
                incident["location_name"], incident.get("status", "ACTIVE"),
                incident.get("created_at", datetime.utcnow().isoformat()),
                json.dumps(incident.get("dispatch")),
                json.dumps(incident.get("qml")),
                json.dumps(incident.get("crypto")),
            ))
            conn.commit()
        finally:
            conn.close()


def get_all_incidents() -> List[Dict]:
    import json
    with _lock:
        conn = get_connection()
        try:
            rows = conn.execute(
                "SELECT * FROM incidents ORDER BY created_at DESC"
            ).fetchall()
            result = []
            for r in rows:
                d = dict(r)
                d["dispatch"] = json.loads(d.pop("dispatch_json") or "null")
                d["qml"]      = json.loads(d.pop("qml_json") or "null")
                d["crypto"]   = json.loads(d.pop("crypto_json") or "null")
                result.append(d)
            return result
        finally:
            conn.close()


def update_incident_status(incident_id: str, status: str):
    with _lock:
        conn = get_connection()
        try:
            conn.execute(
                "UPDATE incidents SET status=? WHERE id=?", (status, incident_id)
            )
            conn.commit()
        finally:
            conn.close()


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
    with _lock:
        conn = get_connection()
        try:
            conn.execute(
                """INSERT INTO audit_log
                   (id, timestamp, event_type, agent_name, decision,
                    reasoning, signature, public_key, incident_id)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (
                    str(uuid.uuid4()),
                    datetime.utcnow().isoformat(),
                    event_type, agent_name, decision,
                    reasoning, signature, public_key, incident_id,
                ),
            )
            conn.commit()
        finally:
            conn.close()


def get_audit_log(incident_id: Optional[str] = None) -> List[Dict]:
    with _lock:
        conn = get_connection()
        try:
            if incident_id:
                rows = conn.execute(
                    "SELECT * FROM audit_log WHERE incident_id=? ORDER BY timestamp DESC",
                    (incident_id,)
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM audit_log ORDER BY timestamp DESC LIMIT 100"
                ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


# Initialize tables on module import
init_db()
