"""
SENTINEL — Live Signal Monitor

Aggregates multi-source signals into a composite risk score.
Primary: OpenMeteo API (free, no key required)
Secondary: USGS Earthquake Feed (free, public)
Fallback: deterministic noise model if APIs unavailable
"""

import asyncio
import math
import time
import random
from datetime import datetime
from typing import Dict, Optional

import httpx

# Bengaluru coordinates (default monitoring zone)
_LAT = 12.9716
_LNG = 77.5946
_CITY = "Bengaluru"

# Cache: avoid hammering APIs every 5 seconds
_cache: Dict = {}
_cache_ts: float = 0.0
_CACHE_TTL_S = 30  # refresh every 30 seconds


async def _fetch_weather_risk() -> Dict:
    """OpenMeteo — free, no API key."""
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude":  _LAT,
                    "longitude": _LNG,
                    "current": ",".join([
                        "temperature_2m",
                        "precipitation",
                        "windspeed_10m",
                        "weathercode",
                    ]),
                    "timezone": "Asia/Kolkata",
                },
            )
            data = resp.json().get("current", {})

            wcode       = int(data.get("weathercode", 0))
            wind        = float(data.get("windspeed_10m", 0))
            precip      = float(data.get("precipitation", 0))
            temp        = float(data.get("temperature_2m", 25))

            # WMO weather interpretation codes → risk score
            risk = 0.0
            if wcode >= 95:   risk = 0.9   # Thunderstorm
            elif wcode >= 80: risk = 0.7   # Rain showers
            elif wcode >= 61: risk = 0.5 + min(precip / 20, 0.3)  # Rain
            elif wcode >= 51: risk = 0.3   # Drizzle
            elif wcode >= 45: risk = 0.4   # Fog
            else:             risk = 0.05  # Clear / Partly cloudy

            # Wind contribution
            risk += min(wind / 100, 0.15)
            risk  = min(round(risk, 3), 1.0)

            return {
                "risk":          risk,
                "temperature":   temp,
                "wind_kmh":      wind,
                "precipitation": precip,
                "weather_code":  wcode,
                "source":        "OpenMeteo (live)",
            }
    except Exception as e:
        # Deterministic fallback — never returns random; uses time-of-day curve
        hour = datetime.now().hour
        base = 0.1 + 0.15 * math.sin(math.pi * hour / 12)
        return {
            "risk":    round(base, 3),
            "source":  f"fallback (API error: {str(e)[:40]})",
        }


async def _fetch_seismic_risk() -> Dict:
    """USGS Earthquake Hazards — past hour, M1+, within ~200km of Bengaluru."""
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(
                "https://earthquake.usgs.gov/fdsnws/event/1/query",
                params={
                    "format":    "geojson",
                    "starttime": "now-1hour",
                    "endtime":   "now",
                    "minmagnitude": 1.0,
                    "latitude":  _LAT,
                    "longitude": _LNG,
                    "maxradiuskm": 200,
                    "limit":     5,
                },
            )
            features = resp.json().get("features", [])
            if not features:
                return {"risk": 0.0, "events": 0, "source": "USGS (live)"}

            # Max magnitude in window
            magnitudes = [
                f["properties"]["mag"] for f in features
                if f["properties"].get("mag")
            ]
            max_mag = max(magnitudes) if magnitudes else 0.0
            # M4+ → moderate risk; M6+ → critical
            risk = min(max(0.0, (max_mag - 2.0) / 4.0), 1.0)
            return {
                "risk":       round(risk, 3),
                "events":     len(features),
                "max_mag":    round(max_mag, 1),
                "source":     "USGS (live)",
            }
    except Exception:
        return {"risk": 0.0, "events": 0, "source": "USGS (unavailable)"}


def _traffic_anomaly_score() -> float:
    """
    Deterministic traffic model based on time-of-day peak patterns.
    In production: replace with TomTom / Google Maps Traffic API.
    """
    hour   = datetime.now().hour
    minute = datetime.now().minute
    t      = hour + minute / 60.0

    # Morning peak 7:30–9:30, evening peak 17:30–20:00
    morning = math.exp(-0.5 * ((t - 8.5) / 1.0) ** 2) * 0.75
    evening = math.exp(-0.5 * ((t - 18.5) / 1.2) ** 2) * 0.85
    base    = 0.05

    return round(min(base + morning + evening, 1.0), 3)


def _social_signal_score(weather_risk: float) -> float:
    """
    Simulated social media panic keyword density.
    Correlated with weather risk; in production: Twitter/X Streaming API.
    """
    noise = random.gauss(0, 0.03)
    score = weather_risk * 0.6 + max(0, noise)
    return round(min(max(score, 0.0), 1.0), 3)


def _composite_risk(weather: float, seismic: float, traffic: float, social: float) -> float:
    """Weighted composite risk across all channels."""
    composite = (
        0.35 * weather +
        0.30 * seismic +
        0.20 * traffic +
        0.15 * social
    )
    return round(min(composite, 1.0), 3)


def _alert_level(risk: float) -> str:
    if risk >= 0.75: return "CRITICAL"
    if risk >= 0.55: return "HIGH"
    if risk >= 0.35: return "ELEVATED"
    return "NORMAL"


async def aggregate_signals() -> Dict:
    """
    Main signal aggregation function.
    Called by the WebSocket loop every 5 seconds.
    Uses cache to avoid hitting APIs on every call.
    """
    global _cache, _cache_ts

    now = time.time()
    if now - _cache_ts < _CACHE_TTL_S and _cache:
        # Return cached data with a live traffic + social refresh
        traffic = _traffic_anomaly_score()
        social  = _social_signal_score(_cache.get("weather_risk", 0.1))
        composite = _composite_risk(
            _cache.get("weather_risk", 0.1),
            _cache.get("seismic_risk", 0.0),
            traffic, social
        )
        _cache.update({
            "traffic_anomaly": traffic,
            "social_score":    social,
            "composite_risk":  composite,
            "alert_level":     _alert_level(composite),
            "timestamp":       datetime.utcnow().isoformat(),
        })
        return _cache

    # Full refresh
    weather_data, seismic_data = await asyncio.gather(
        _fetch_weather_risk(),
        _fetch_seismic_risk(),
    )

    weather_risk = weather_data.get("risk", 0.1)
    seismic_risk = seismic_data.get("risk", 0.0)
    traffic      = _traffic_anomaly_score()
    social       = _social_signal_score(weather_risk)
    composite    = _composite_risk(weather_risk, seismic_risk, traffic, social)
    tod          = (datetime.now().hour + datetime.now().minute / 60.0) / 24.0

    _cache = {
        # Raw channel values
        "weather_risk":    weather_risk,
        "seismic_risk":    seismic_risk,
        "traffic_anomaly": traffic,
        "social_score":    social,
        "time_of_day":     round(tod, 3),
        "historical_rate": 0.28,       # Bengaluru avg incident rate (static baseline)
        "signal_correlation": composite,

        # Composite
        "composite_risk": composite,
        "alert_level":    _alert_level(composite),

        # Metadata
        "city":    _CITY,
        "lat":     _LAT,
        "lng":     _LNG,
        "timestamp": datetime.utcnow().isoformat(),

        # Source attribution
        "sources": {
            "weather": weather_data.get("source"),
            "seismic": seismic_data.get("source"),
            "traffic": "time-of-day model",
            "social":  "keyword density model",
        },

        # Raw weather details
        "weather_detail": weather_data,
        "seismic_detail": seismic_data,
    }
    _cache_ts = now
    return _cache
