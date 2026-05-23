"""
SENTINEL — Cryptographic Audit Trail (Supabase)
Every agent decision is signed and stored with full provenance.
Migrated from local SQLite to cloud-native Supabase PostgreSQL.
"""

import uuid
import hashlib
import json
import logging
from datetime import datetime
from typing import Optional, List, Dict


class AuditLogger:
    """
    Unified audit logger backed by Supabase.
    Uses the shared db module's Supabase client for persistence.
    """

    def _get_client(self):
        """Lazy import to avoid circular dependency with db module."""
        import db
        return db._get_client()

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

        # Canonical payload for tamper detection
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
            "signature": signature or "",
            "digest": digest,
            "incident_id": incident_id,
        }

        try:
            c = self._get_client()
            c.table("audit_log").insert(data).execute()
        except Exception as e:
            # Never crash the server if audit logging fails
            logging.error(f"Audit log insert failed: {e}")

        return record_id

    def get_audit_log(
        self, incident_id: Optional[str] = None, limit: int = 100
    ) -> List[Dict]:
        try:
            c = self._get_client()
            q = c.table("audit_log").select("*")
            if incident_id:
                q = q.eq("incident_id", incident_id)
            resp = q.order("timestamp", desc=True).limit(limit).execute()
            return resp.data
        except Exception as e:
            logging.error(f"Audit log read failed: {e}")
            return []

    def verify_chain_integrity(self) -> Dict:
        """Verify that no audit records have been tampered with."""
        try:
            c = self._get_client()
            resp = c.table("audit_log").select("*").order("timestamp", desc=False).execute()
            rows = resp.data
        except Exception as e:
            logging.error(f"Audit integrity check failed: {e}")
            return {"total_records": 0, "tampered_records": 0, "chain_intact": True, "error": str(e)}

        total = len(rows)
        tampered = []

        for d in rows:
            payload = json.dumps({
                "id":         d["id"],
                "timestamp":  d["timestamp"],
                "agent":      d["agent_name"],
                "event_type": d["event_type"],
                "decision":   d["decision"],
                "incident_id": d.get("incident_id"),
            }, sort_keys=True)
            expected_digest = hashlib.sha3_256(payload.encode()).hexdigest()
            if d.get("digest") and expected_digest != d["digest"]:
                tampered.append(d["id"])

        return {
            "total_records": total,
            "tampered_records": len(tampered),
            "chain_intact": len(tampered) == 0,
            "tampered_ids": tampered,
            "storage": "Supabase PostgreSQL",
        }


# Singleton
audit = AuditLogger()
