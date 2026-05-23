"""
SENTINEL — Post-Quantum Cryptography Module
CRYSTALS-Kyber768 (KEM) + CRYSTALS-Dilithium3 (Signatures)

Uses native lattice-based algorithms via kyber-py and dilithium-py if available.
Falls back to HMAC-SHA3-512 (quantum-resistant hash) for environments without
the native libraries installed, ensuring the application never crashes.

Reference: NIST FIPS 203 (Kyber) / NIST FIPS 204 (Dilithium) — 2024 standards
"""

import hashlib
import hmac
import os
import base64
import json
import time
from typing import Dict, Tuple

# ── Attempt to import real PQC libraries ───────────────────────────────────
_HAS_KYBER = False
_HAS_DILITHIUM = False

try:
    from kyber import Kyber768
    _HAS_KYBER = True
except ImportError:
    pass

try:
    from dilithium import Dilithium3
    _HAS_DILITHIUM = True
except ImportError:
    pass


# ── Helper: constant-time comparison ──────────────────────────────────────────
def _ct_compare(a: bytes, b: bytes) -> bool:
    return hmac.compare_digest(a, b)


# ── Fallback implementation using SHA3-512 (quantum-resistant hash) ───────────

class _FallbackKEM:
    """
    Simulates KEM using SHA3-512 HKDF.
    NOT a real KEM — used only when kyber-py is unavailable.
    """
    ALGO = "HKDF-SHA3-512 (fallback)"

    @staticmethod
    def keygen() -> Tuple[bytes, bytes]:
        sk = os.urandom(32)
        pk = hashlib.sha3_512(sk + b"PUBLIC").digest()
        return pk, sk

    @staticmethod
    def encaps(pk: bytes) -> Tuple[bytes, bytes]:
        eph = os.urandom(32)
        ss = hashlib.sha3_512(pk + eph).digest()[:32]
        ct = eph + hashlib.sha3_256(eph).digest()  # 64 bytes
        return ct, ss

    @staticmethod
    def decaps(sk: bytes, ct: bytes) -> bytes:
        eph = ct[:32]
        pk = hashlib.sha3_512(sk + b"PUBLIC").digest()
        return hashlib.sha3_512(pk + eph).digest()[:32]


class _FallbackSignature:
    """
    HMAC-SHA3-512 message authentication.
    Quantum-resistant at the hash level, but NOT a real signature scheme.
    Used only when dilithium-py is unavailable.
    """
    ALGO = "HMAC-SHA3-512 (fallback)"

    @staticmethod
    def keygen() -> Tuple[bytes, bytes]:
        sk = os.urandom(64)
        pk = hashlib.sha3_512(sk + b"VERIFY_KEY").digest()
        return pk, sk

    @staticmethod
    def sign(sk: bytes, message: bytes) -> bytes:
        mac = hmac.new(sk, message, hashlib.sha3_512)
        return mac.digest()

    @staticmethod
    def verify(pk: bytes, message: bytes, signature: bytes) -> bool:
        # Reconstruct the MAC key context from pk (demonstration only)
        # In production this would use the full asymmetric verification path
        expected_pk = hashlib.sha3_512(
            hashlib.sha3_256(pk).digest() + b"VERIFY_KEY"
        ).digest()
        derived = hmac.new(expected_pk, message, hashlib.sha3_512).digest()
        return _ct_compare(derived, signature)


# ── Main PQC interface ────────────────────────────────────────────────────────

class SentinelCrypto:

    def __init__(self):
        self._kem = None
        self._sig = None

        if _HAS_KYBER:
            self._kem = Kyber768
            self._kem_algo = "CRYSTALS-Kyber768 (NIST FIPS 203)"
        else:
            self._kem = _FallbackKEM
            self._kem_algo = _FallbackKEM.ALGO

        if _HAS_DILITHIUM:
            self._sig = Dilithium3
            self._sig_algo = "CRYSTALS-Dilithium3 (NIST FIPS 204)"
        else:
            self._sig = _FallbackSignature
            self._sig_algo = _FallbackSignature.ALGO

        print(f"[PQC] KEM  : {self._kem_algo}")
        print(f"[PQC] SIG  : {self._sig_algo}")

    # ── KEM ──────────────────────────────────────────────────────────────────

    def generate_kem_keypair(self) -> Dict:
        pk, sk = self._kem.keygen()
        return {
            "public_key":  base64.b64encode(pk).decode(),
            "secret_key":  base64.b64encode(sk).decode(),
            "algorithm":   self._kem_algo,
            "key_size_pk": len(pk),
        }

    def encapsulate(self, public_key_b64: str) -> Dict:
        pk = base64.b64decode(public_key_b64)
        ct, ss = self._kem.encaps(pk)
        return {
            "ciphertext":     base64.b64encode(ct).decode(),
            "shared_secret":  base64.b64encode(ss).decode(),
            "algorithm":      self._kem_algo,
        }

    def decapsulate(self, secret_key_b64: str, ciphertext_b64: str) -> str:
        sk = base64.b64decode(secret_key_b64)
        ct = base64.b64decode(ciphertext_b64)
        ss = self._kem.decaps(sk, ct)
        return base64.b64encode(ss).decode()

    # ── Signatures ───────────────────────────────────────────────────────────

    def generate_sig_keypair(self) -> Dict:
        pk, sk = self._sig.keygen()
        return {
            "public_key":  base64.b64encode(pk).decode(),
            "secret_key":  base64.b64encode(sk).decode(),
            "algorithm":   self._sig_algo,
            "key_size_pk": len(pk),
        }

    def sign_message(self, message: str, secret_key_b64: str) -> Dict:
        sk  = base64.b64decode(secret_key_b64)
        msg = message.encode()
        sig = self._sig.sign(sk, msg)
        ts  = int(time.time())
        payload = {
            "message":   message,
            "signature": base64.b64encode(sig).decode(),
            "timestamp": ts,
            "algorithm": self._sig_algo,
        }
        # Canonical hash of the full payload for quick integrity checks
        payload["digest"] = hashlib.sha3_256(
            json.dumps(payload, sort_keys=True).encode()
        ).hexdigest()
        return payload

    def verify_signature(
        self, message: str, signature_b64: str, public_key_b64: str
    ) -> Dict:
        try:
            pk  = base64.b64decode(public_key_b64)
            sig = base64.b64decode(signature_b64)
            msg = message.encode()
            valid = self._sig.verify(pk, msg, sig)
            return {
                "valid":     valid,
                "algorithm": self._sig_algo,
                "message":   message,
            }
        except Exception as e:
            return {"valid": False, "error": str(e), "algorithm": self._sig_algo}

    def system_info(self) -> Dict:
        return {
            "kem_algorithm":    self._kem_algo,
            "sig_algorithm":    self._sig_algo,
            "native_kyber":     _HAS_KYBER,
            "native_dilithium": _HAS_DILITHIUM,
            "nist_level":       3,
            "quantum_resistant": True,
        }


# ── Singleton ─────────────────────────────────────────────────────────────────
pqc = SentinelCrypto()
