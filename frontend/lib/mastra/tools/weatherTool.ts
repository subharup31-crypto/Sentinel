import { createTool } from "@mastra/core/tools";
import { z } from "zod";

export const weatherTool = createTool({
  id: "get-weather-risk",
  description:
    "Get live weather risk score for a location using OpenMeteo (no key required). Returns risk score and conditions relevant to emergency response.",
  inputSchema: z.object({
    lat:          z.number(),
    lng:          z.number(),
    locationName: z.string(),
  }),
  outputSchema: z.object({
    riskScore:       z.number().min(0).max(1),
    conditions:      z.string(),
    windSpeed:       z.number(),
    precipitation:   z.number(),
    weatherCode:     z.number(),
    emergencyImpact: z.string(),
    source:          z.string(),
  }),
  execute: async ({ context }) => {
    try {
      const res = await fetch(
        `https://api.open-meteo.com/v1/forecast?latitude=${context.lat}&longitude=${context.lng}` +
        `&current=temperature_2m,precipitation,windspeed_10m,weathercode&timezone=auto`
      );
      const data = await res.json();
      const cur  = data.current || {};

      const wcode  = cur.weathercode ?? 0;
      const wind   = cur.windspeed_10m ?? 0;
      const precip = cur.precipitation ?? 0;

      let risk = 0.05;
      let cond = "Clear";
      if (wcode >= 95)       { risk = 0.90; cond = "Thunderstorm"; }
      else if (wcode >= 80)  { risk = 0.70; cond = "Heavy showers"; }
      else if (wcode >= 61)  { risk = 0.50 + Math.min(precip / 20, 0.30); cond = "Rain"; }
      else if (wcode >= 51)  { risk = 0.30; cond = "Drizzle"; }
      else if (wcode >= 45)  { risk = 0.40; cond = "Fog"; }

      risk += Math.min(wind / 100, 0.15);
      risk  = Math.min(Math.round(risk * 100) / 100, 1.0);

      return {
        riskScore:     risk,
        conditions:    cond,
        windSpeed:     Math.round(wind),
        precipitation: Math.round(precip * 10) / 10,
        weatherCode:   wcode,
        source:        "OpenMeteo (live)",
        emergencyImpact:
          risk > 0.65
            ? "HIGH — Severe conditions impair response. Expect delays."
            : risk > 0.35
            ? "MODERATE — Reduced visibility or wet roads."
            : "LOW — Weather is not a significant factor.",
      };
    } catch (err) {
      return {
        riskScore: 0.1, conditions: "Unknown", windSpeed: 0,
        precipitation: 0, weatherCode: 0,
        source: "fallback (API unavailable)",
        emergencyImpact: "Weather data unavailable — using baseline assumptions.",
      };
    }
  },
});
