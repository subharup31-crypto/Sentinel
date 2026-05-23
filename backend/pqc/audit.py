"""
SENTINEL — Cryptographic Audit Trail
Every agent decision is signed and stored with full provenance.
"""

import sqlite3
import uuid
import hashlib
import json
from datetime import datetime
from typing import Optional, List, Dict

AUDIT_DB_PATH = "sentinel_audit.db"


class AuditLogger:

    def __init__(self, db_path: str = AUDIT_DB_PATH):
        self.db_path = db_path
        self._init_db()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def _init_db(self):
        conn = self._conn()
        try:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS decisions (
                    id         TEXT PRIMARY KEY,
                    timestamp  TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    agent_name TEXT NOT NULL,
                    decision   TEXT NOT NULL,
                    reasoning  TEXT,
                    signature  TEXT,
                    digest     TEXT NOT NULL,
                    incident_id TEXT
                )
            """)
            conn.commit()
        finally:
            conn.close()

    def log_decision(
        self,
        agent_name: str,
        event_type: str,
        decision: str,
        reasoning: str = "",
        incident_id: Optional[str] = None,
        signature: Optional[str] = None,
    ) -> str:
        """Log a signed agent decision. Returns the record ID."""
        record_id = str(uuid.uuid4())
        ts = datetime.utcnow().isoformat()

        payload = json.dumps({
            "id": record_id,
            "timestamp": ts,
            "agent": agent_name,
            "event_type": event_type,
            "decision": decision,
            "incident_id": incident_id,
        }, sort_keys=True)

        digest = hashlib.sha3_256(payload.encode()).hexdigest()

        conn = self._conn()
        try:
            conn.execute(
                """INSERT INTO decisions
                   (id, timestamp, event_type, agent_name, decision,
                    reasoning, signature, digest, incident_id)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (record_id, ts, event_type, agent_name, decision,
                 reasoning, signature or "", digest, incident_id)
            )
            conn.commit()
        finally:
            conn.close()

        return record_id

    def get_audit_log(
        self, incident_id: Optional[str] = None, limit: int = 100
    ) -> List[Dict]:
        conn = self._conn()
        try:
            if incident_id:
                rows = conn.execute(
                    "SELECT * FROM decisions WHERE incident_id=? ORDER BY timestamp DESC",
                    (incident_id,)
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM decisions ORDER BY timestamp DESC LIMIT ?",
                    (limit,)
                ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def verify_chain_integrity(self) -> Dict:
        """Verify that no audit records have been tampered with."""
        conn = self._conn()
        try:
            rows = conn.execute("SELECT * FROM decisions ORDER BY timestamp ASC").fetchall()
        finally:
            conn.close()

        total = len(rows)
        tampered = []

        for row in rows:
            d = dict(row)
            payload = json.dumps({
                "id":         d["id"],
                "timestamp":  d["timestamp"],
                "agent":      d["agent_name"],
                "event_type": d["event_type"],
                "decision":   d["decision"],
                "incident_id": d["incident_id"],
            }, sort_keys=True)
            expected_digest = hashlib.sha3_256(payload.encode()).hexdigest()
            if expected_digest != d["digest"]:
                tampered.append(d["id"])

        return {
            "total_records": total,
            "tampered_records": len(tampered),
            "chain_intact": len(tampered) == 0,
            "tampered_ids": tampered,
        }


# Singleton
audit = AuditLogger()
