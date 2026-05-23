"use client";
import { useEffect, useRef } from "react";
import type { Incident, Responder } from "@/lib/api";

interface ResponderPosition {
  id: string; name: string; type: string;
  lat: number; lng: number;
  target_lat: number; target_lng: number;
  active: boolean;
}

interface Props {
  incidents: Incident[];
  responders: Responder[];
  responderPositions: ResponderPosition[];
  alertLevel: string;
}

const SEVERITY_COLORS: Record<number, string> = {
  1: "#00ff9d", 2: "#44ff88", 3: "#ffcc44", 4: "#ff9500", 5: "#ff2d55",
};
const TYPE_COLORS: Record<string, string> = {
  ambulance: "#00ff9d", fire: "#ff6b35", police: "#00d4ff",
};
const TYPE_EMOJI: Record<string, string> = {
  ambulance: "🚑", fire: "🚒", police: "🚔",
};

export function MapView({ incidents, responders, responderPositions, alertLevel }: Props) {
  const divRef    = useRef<HTMLDivElement>(null);
  const mapRef    = useRef<any>(null);
  const layersRef = useRef<any[]>([]);

  // ── Boot Leaflet once ────────────────────────────────────────────────────
  useEffect(() => {
    if (typeof window === "undefined") return;
    if (mapRef.current)              return;
    if (!divRef.current)             return;

    import("leaflet").then((L) => {
      // Fix broken icon URLs in Next.js
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      delete (L.Icon.Default.prototype as any)._getIconUrl;
      L.Icon.Default.mergeOptions({
        iconRetinaUrl: "https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon-2x.png",
        iconUrl:       "https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon.png",
        shadowUrl:     "https://unpkg.com/leaflet@1.9.4/dist/images/marker-shadow.png",
      });

      if ((divRef.current as any)?._leaflet_id) return;

      const map = L.map(divRef.current!, {
        center:             [12.9716, 77.5946],
        zoom:               12,
        zoomControl:        true,
        attributionControl: true,
        preferCanvas:       true,
      });

      // CartoDB Dark Matter — fully free, no API key, perfect dark theme
      L.tileLayer("https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png", {
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> &copy; <a href="https://carto.com/">CARTO</a>',
        subdomains:  "abcd",
        maxZoom:     19,
      }).addTo(map);

      mapRef.current = map;

      // Force a layout recalculation after mount
      setTimeout(() => map.invalidateSize(), 100);
    });

    return () => {
      if (mapRef.current) {
        mapRef.current.remove();
        mapRef.current = null;
      }
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // ── Refresh markers whenever data changes ────────────────────────────────
  useEffect(() => {
    if (!mapRef.current) return;

    import("leaflet").then((L) => {
      // Remove stale layers
      layersRef.current.forEach((layer) => {
        try { mapRef.current?.removeLayer(layer); } catch { /* ok */ }
      });
      layersRef.current = [];

      // ── Incident markers ────────────────────────────────────────────────
      for (const inc of incidents) {
        if (inc.status !== "ACTIVE") continue;
        const color = SEVERITY_COLORS[inc.severity] ?? "#ff2d55";

        const icon = L.divIcon({
          className: "",
          html: `<div style="
              width:36px;height:36px;
              display:flex;align-items:center;justify-content:center;
              position:relative;">
            <div style="
              position:absolute;inset:0;border-radius:50%;
              background:${color}28;border:2px solid ${color};
              animation:sentPulse 1.6s ease-in-out infinite;"></div>
            <div style="
              width:16px;height:16px;border-radius:50%;
              background:${color};z-index:1;
              display:flex;align-items:center;justify-content:center;
              font-size:9px;font-weight:800;color:#000;font-family:monospace;">
              ${inc.severity}
            </div>
          </div>`,
          iconSize:   [36, 36],
          iconAnchor: [18, 18],
          popupAnchor:[0, -20],
        });

        const m = L.marker([inc.lat, inc.lng], { icon })
          .bindPopup(`
            <div style="font-family:monospace;font-size:11px;line-height:1.6">
              <b style="color:${color}">INC-${inc.id} &nbsp;·&nbsp; SEV-${inc.severity}</b><br/>
              📍 ${inc.location_name}<br/>
              <span style="color:#8899aa">${inc.description}</span>
            </div>`)
          .addTo(mapRef.current);

        layersRef.current.push(m);
      }

      // ── Responder markers ──────────────────────────────────────────────
      const posMap = new Map(responderPositions.map((p) => [p.id, p]));

      for (const r of responders) {
        const pos   = posMap.get(r.id);
        const lat   = pos?.lat  ?? r.lat;
        const lng   = pos?.lng  ?? r.lng;
        const color = TYPE_COLORS[r.type]  ?? "#00d4ff";
        const emoji = TYPE_EMOJI[r.type]   ?? "🚐";
        const glow  = pos?.active ? `box-shadow:0 0 10px ${color};` : "";

        const icon = L.divIcon({
          className: "",
          html: `<div style="
              width:30px;height:30px;border-radius:50%;
              background:${color}22;border:2px solid ${color};
              display:flex;align-items:center;justify-content:center;
              font-size:15px;${glow}">
            ${emoji}
          </div>`,
          iconSize:   [30, 30],
          iconAnchor: [15, 15],
          popupAnchor:[0, -18],
        });

        const rm = L.marker([lat, lng], { icon })
          .bindPopup(`
            <div style="font-family:monospace;font-size:11px;line-height:1.6">
              <b style="color:${color}">${emoji} ${r.name}</b><br/>
              <span style="color:#8899aa">${r.type.toUpperCase()} · ${r.available ? "AVAILABLE" : "DEPLOYED"}</span>
            </div>`)
          .addTo(mapRef.current);

        layersRef.current.push(rm);

        // Dashed route line if en-route
        if (pos?.active) {
          const line = L.polyline(
            [[lat, lng], [pos.target_lat, pos.target_lng]],
            { color, weight: 2, opacity: 0.55, dashArray: "6 8" }
          ).addTo(mapRef.current);
          layersRef.current.push(line);
        }
      }
    });
  }, [incidents, responders, responderPositions]);

  const borderColor =
    alertLevel === "CRITICAL" ? "#ff2d55" :
    alertLevel === "HIGH"     ? "#ff2d55" :
    alertLevel === "ELEVATED" ? "#ff9500" :
    "#00d4ff";

  return (
    <>
      <style>{`
        @keyframes sentPulse {
          0%,100% { transform:scale(1);   opacity:.9; }
          50%      { transform:scale(1.7); opacity:.25; }
        }
        /* Override Leaflet popup to match Sentinel dark theme */
        .leaflet-popup-content-wrapper {
          background:#0a1628 !important;
          color:#e8f4f8 !important;
          border:1px solid #1a3050 !important;
          border-radius:6px !important;
          box-shadow:0 0 24px #00d4ff1a !important;
        }
        .leaflet-popup-tip { background:#0a1628 !important; }
        .leaflet-popup-close-button { color:#4a6a8a !important; }
        /* Dark zoom controls */
        .leaflet-control-zoom a {
          background:#0a1628 !important;
          color:#00d4ff !important;
          border-color:#1a3050 !important;
        }
        .leaflet-control-zoom a:hover { background:#0f1f3d !important; }
        /* Attribution */
        .leaflet-control-attribution {
          background:rgba(2,8,18,0.75) !important;
          color:#2a4a6a !important;
          font-size:9px !important;
        }
        .leaflet-control-attribution a { color:#4a6a8a !important; }
      `}</style>

      <div
        ref={divRef}
        style={{
          width:      "100%",
          height:     "100%",
          minHeight:  "300px",
          border:     `1px solid ${borderColor}44`,
          boxShadow:  alertLevel !== "NORMAL" ? `inset 0 0 40px ${borderColor}08` : "none",
          transition: "box-shadow 1s ease",
        }}
      />
    </>
  );
}
