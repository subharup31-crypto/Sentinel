"use client"; // Error components must be Client Components

import { useEffect } from "react";

export default function Error({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error("Sentinel UI Error:", error);
  }, [error]);

  return (
    <div style={{
      height: "100vh", width: "100vw",
      display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center",
      background: "#020812", color: "var(--red)", fontFamily: "var(--font-mono)"
    }}>
      <div style={{
        padding: "32px 48px",
        background: "rgba(255, 45, 85, 0.05)",
        border: "1px solid rgba(255, 45, 85, 0.3)",
        borderRadius: 8,
        textAlign: "center",
        boxShadow: "0 0 40px rgba(255, 45, 85, 0.1)",
      }}>
        <div style={{ fontSize: 48, marginBottom: 16 }}>⚠️</div>
        <h2 style={{ fontSize: 24, fontWeight: 700, marginBottom: 8, letterSpacing: "0.05em" }}>
          SYSTEM FAILURE
        </h2>
        <p style={{ fontSize: 13, color: "var(--muted)", marginBottom: 24, maxWidth: 400 }}>
          The Sentinel dashboard encountered an unexpected exception in the UI thread.
          <br /><br />
          <span style={{ color: "var(--red)", opacity: 0.8 }}>{error.message}</span>
        </p>
        
        <button
          onClick={() => reset()}
          style={{
            background: "rgba(255, 45, 85, 0.15)",
            border: "1px solid var(--red)",
            color: "var(--red)",
            padding: "8px 24px",
            fontSize: 12,
            fontWeight: 700,
            cursor: "pointer",
            borderRadius: 4,
            textTransform: "uppercase",
            letterSpacing: "0.1em",
            transition: "all 0.2s"
          }}
          onMouseOver={(e) => e.currentTarget.style.background = "rgba(255, 45, 85, 0.25)"}
          onMouseOut={(e) => e.currentTarget.style.background = "rgba(255, 45, 85, 0.15)"}
        >
          Reboot Interface
        </button>
      </div>
    </div>
  );
}
