import type { Metadata } from "next";
import "./globals.css";
import "leaflet/dist/leaflet.css";

export const metadata: Metadata = {
  title: "SENTINEL — Autonomous Emergency Intelligence Platform",
  description:
    "Quantum ML + Post-Quantum Cryptography + AI Agent Swarm for autonomous emergency dispatch",
  keywords: ["emergency", "quantum ml", "post-quantum cryptography", "AI agents", "dispatch"],
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
      </head>
      <body>{children}</body>
    </html>
  );
}
