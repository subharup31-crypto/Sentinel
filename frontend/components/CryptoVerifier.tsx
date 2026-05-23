"use client";
import { useState, useEffect } from "react";
import { api } from "@/lib/api";

interface Props {
  incidentId?: string;
}

interface CryptoInfo {
  kem_algorithm?:     string;
  sig_algorithm?:     string;
  native_kyber?:      boolean;
  native_dilithium?:  boolean;
  quantum_resistant?: boolean;
  nist_level?:        number;
  sig_public_key_preview?: string;
  kem_public_key_preview?: string;
  sig_key_size_pk?:   number;
  kem_key_size_pk?:   number;
}

export function CryptoVerifier({ incidentId }: Props) {
  const [info,          setInfo]          = useState<CryptoInfo | null>(null);
  const [integrity,     setIntegrity]     = useState<Record<string, unknown> | null>(null);
  const [sigInput,      setSigInput]      = useState("");
  const [sigResult,     setSigResult]     = useState<Record<string, unknown> | null>(null);
  const [signing,       setSigning]       = useState(false);

  useEffect(() => {
    api.getCryptoInfo().then(setInfo).catch(() => {});
    api.checkIntegrity().then(setIntegrity).catch(() => {});
  }, []);

  const handleSign = async () => {
    if (!sigInput.trim()) return;
    setSigning(true);
    try {
      const result = await api.signMessage(sigInput);
      setSigResult(result);
    } finally {
      setSigning(false);
    }
  };

  const integrityOk = integrity && (integrity as { chain_intact?: boolean }).chain_intact;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      {/* PQC system info */}
      {info && (
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            <div style={{
              flex: "1 0 auto",
              background: "rgba(0,212,255,0.05)", border: "1px solid rgba(0,212,255,0.2)",
              borderRadius: 6, padding: "8px 10px",
            }}>
              <div className="label label-cyan" style={{ marginBottom: 4 }}>KEM</div>
              <div style={{ fontSize: 10, lineHeight: 1.5 }}>
                {info.kem_algorithm?.replace(" (NIST FIPS 203)", "")}
              </div>
              <div style={{ fontSize: 9, color: "var(--muted)", marginTop: 2 }}>
                {info.native_kyber ? "✓ Native C library" : "○ Fallback mode"}
              </div>
            </div>
            <div style={{
              flex: "1 0 auto",
              background: "rgba(0,255,157,0.05)", border: "1px solid rgba(0,255,157,0.2)",
              borderRadius: 6, padding: "8px 10px",
            }}>
              <div className="label label-green" style={{ marginBottom: 4 }}>Signature</div>
              <div style={{ fontSize: 10, lineHeight: 1.5 }}>
                {info.sig_algorithm?.replace(" (NIST FIPS 204)", "")}
              </div>
              <div style={{ fontSize: 9, color: "var(--muted)", marginTop: 2 }}>
                {info.native_dilithium ? "✓ Native C library" : "○ Fallback (SHA3-512)"}
              </div>
            </div>
          </div>

          {/* NIST info */}
          <div style={{ display: "flex", gap: 6 }}>
            {[
              [`NIST Level ${info.nist_level || 3}`, "var(--cyan)"],
              ["Quantum-Resistant", "var(--green)"],
              [info.quantum_resistant ? "Post-Quantum" : "Classical", "var(--amber)"],
            ].map(([text, color]) => (
              <span key={text} className="mono" style={{
                fontSize: 9, padding: "2px 6px", borderRadius: 4,
                background: "var(--surface-2)", border: "1px solid var(--border)", color,
              }}>
                {text}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Audit chain integrity */}
      {integrity && (
        <div style={{
          background: integrityOk ? "rgba(0,255,157,0.05)" : "rgba(255,45,85,0.05)",
          border: `1px solid ${integrityOk ? "rgba(0,255,157,0.25)" : "rgba(255,45,85,0.25)"}`,
          borderRadius: 6, padding: "8px 10px",
        }}>
          <div style={{ display: "flex", justifyContent: "space-between" }}>
            <span className="label">Audit Chain</span>
            <span style={{ fontSize: 10, fontWeight: 700, color: integrityOk ? "var(--green)" : "var(--red)" }}>
              {integrityOk ? "✓ INTACT" : "⚠ TAMPERED"}
            </span>
          </div>
          <div style={{ fontSize: 9, color: "var(--muted)", marginTop: 4 }}>
            {(integrity as { total_records?: number }).total_records ?? 0} signed records verified
          </div>
        </div>
      )}

      {/* Live sign sandbox */}
      <div style={{ borderTop: "1px solid var(--border-dim)", paddingTop: 10 }}>
        <div className="label" style={{ marginBottom: 6 }}>Sign Message (Demo)</div>
        <textarea
          value={sigInput}
          onChange={(e) => setSigInput(e.target.value)}
          placeholder="Type a message to sign…"
          style={{
            width: "100%", padding: "8px 10px", resize: "none", height: 48,
            background: "var(--surface-2)", border: "1px solid var(--border)",
            borderRadius: 4, color: "var(--text)", fontSize: 11, fontFamily: "var(--font-mono)",
            outline: "none",
          }}
        />
        <button
          onClick={handleSign}
          disabled={signing || !sigInput.trim()}
          className="btn-secondary"
          style={{ marginTop: 6 }}
        >
          {signing ? "Signing…" : "🔐 Sign with Dilithium3"}
        </button>

        {sigResult && (
          <div style={{ marginTop: 8 }}>
            <div style={{ fontSize: 9, color: "var(--muted)", marginBottom: 3 }}>Signature (SHA3 digest)</div>
            <div className="crypto-sig">{(sigResult.signature as string)?.slice(0, 96)}…</div>
            <div style={{ fontSize: 9, color: "var(--green)", marginTop: 4 }}>
              ✓ {sigResult.algorithm as string}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
