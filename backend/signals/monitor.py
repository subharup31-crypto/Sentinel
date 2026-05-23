"""
SENTINEL — Live Signal Monitor v2.1

Real data sources:
  ✓ Weather:  OpenMeteo API        (free, no key, live)
  ✓ Seismic:  USGS Earthquake Feed (free, live)
  ✓ Social:   Reddit RSS           (free, no key, live — emergency keywords)
  ~ Traffic:  Time-of-day model    (deterministic; labeled honestly)

Social signal replaces the old weather*0.6+noise formula with actual
Reddit post counts from emergency-relevant subreddits, normalized to 0-1.
"""

import asyncio
import math
import time
import random
from datetime import datetime, timezone
from typing import Dict

import httpx

# ── Monitoring zone ───────────────────────────────────────────────────────────
_LAT  = 12.9716
_LNG  = 77.5946
_CITY = "Bengaluru"

# ── Cache ─────────────────────────────────────────────────────────────────────
_cache:    Dict = {}
_cache_ts: float = 0.0
_CACHE_TTL_S = 30   # full API refresh every 30 s
_SOCIAL_CACHE: Dict = {}
_SOCIAL_TS:    float = 0.0
_SOCIAL_TTL_S = 120  # Reddit RSS is slower — refresh every 2 min

# ── Emergency keywords for Reddit search ─────────────────────────────────────
_EMERGENCY_KEYWORDS = {
    "fire", "flood", "earthquake", "explosion", "crash", "accident",
    "collapse", "emergency", "blast", "cyclone", "storm", "landslide",
    "trapped", "casualties", "evacuation", "rescue", "disaster",
}

# ── Reddit subreddits to monitor ─────────────────────────────────────────────
# These are public RSS feeds — no API key or OAuth required
_REDDIT_FEEDS = [
    "https://www.reddit.com/r/bangalore/new.json?limit=25",
    "https://www.reddit.com/r/india/new.json?limit=25",
]


# ─────────────────────────────────────────────────────────────────────────────
# Live signal fetchers
# ─────────────────────────────────────────────────────────────────────────────

async def _fetch_weather_risk() -> Dict:
    """OpenMeteo — free, no API key required."""
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude":  _LAT,
                    "longitude": _LNG,
                    "current": ",".join([
                        "temperature_2m", "precipitation",
                        "windspeed_10m", "weathercode",
                    ]),
                    "timezone": "Asia/Kolkata",
                },
            )
            data = resp.json().get("current", {})

            wcode  = int(data.get("weathercode", 0))
            wind   = float(data.get("windspeed_10m", 0))
            precip = float(data.get("precipitation", 0))
            temp   = float(data.get("temperature_2m", 25))

            risk = 0.0
            if wcode >= 95:   risk = 0.9
            elif wcode >= 80: risk = 0.7
            elif wcode >= 61: risk = 0.5 + min(precip / 20, 0.3)
            elif wcode >= 51: risk = 0.3
            elif wcode >= 45: risk = 0.4
            else:             risk = 0.05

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
        hour = datetime.now().hour
        base = 0.1 + 0.15 * math.sin(math.pi * hour / 12)
        return {
            "risk":   round(base, 3),
            "source": f"fallback (OpenMeteo error: {str(e)[:40]})",
        }


async def _fetch_seismic_risk() -> Dict:
    """USGS Earthquake Hazards — past hour, M1+, ~200 km radius."""
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.get(
                "https://earthquake.usgs.gov/fdsnws/event/1/query",
                params={
                    "format":       "geojson",
                    "starttime":    "now-1hour",
                    "endtime":      "now",
                    "minmagnitude": 1.0,
                    "latitude":     _LAT,
                    "longitude":    _LNG,
                    "maxradiuskm":  200,
                    "limit":        5,
                },
            )
            features = resp.json().get("features", [])
            if not features:
                return {"risk": 0.0, "events": 0, "source": "USGS (live)"}

            magnitudes = [
                f["properties"]["mag"] for f in features
                if f["properties"].get("mag")
            ]
            max_mag = max(magnitudes) if magnitudes else 0.0
            risk    = min(max(0.0, (max_mag - 2.0) / 4.0), 1.0)
            return {
                "risk":    round(risk, 3),
                "events":  len(features),
                "max_mag": round(max_mag, 1),
                "source":  "USGS (live)",
            }
    except Exception:
        return {"risk": 0.0, "events": 0, "source": "USGS (unavailable)"}


async def _fetch_social_signal() -> Dict:
    """
    Real social signal from Reddit RSS feeds.

    Scans recent posts from r/bangalore and r/india for emergency keywords.
    Normalizes the keyword hit rate (0-1) as the social risk score.
    No API key required — uses Reddit's public JSON API.
    """
    global _SOCIAL_CACHE, _SOCIAL_TS

    now = time.time()
    if now - _SOCIAL_TS < _SOCIAL_TTL_S and _SOCIAL_CACHE:
        return _SOCIAL_CACHE

    total_posts  = 0
    keyword_hits = 0
    matched_titles = []

    try:
        headers = {
            "User-Agent": "SENTINEL-Emergency-Monitor/2.0 (hackathon project)"
        }
        async with httpx.AsyncClient(timeout=8.0, headers=headers) as client:
            for feed_url in _REDDIT_FEEDS:
                try:
                    resp = await client.get(feed_url)
                    posts = resp.json().get("data", {}).get("children", [])
                    for post in posts:
                        data  = post.get("data", {})
                        title = (data.get("title", "") + " " + data.get("selftext", "")).lower()
                        total_posts += 1
                        hits = sum(1 for kw in _EMERGENCY_KEYWORDS if kw in title)
                        if hits > 0:
                            keyword_hits += hits
                            matched_titles.append(data.get("title", "")[:80])
                except Exception:
                    pass  # individual feed failure is OK

        if total_posts == 0:
            raise ValueError("No posts retrieved")

        # Normalize: each keyword hit in 50 posts → 0-1 scale
        # Cap at 1.0 if more than 10 keyword hits total
        raw_score = keyword_hits / max(total_posts, 1)
        score     = round(min(raw_score * 8, 1.0), 3)  # amplify signal

        result = {
            "risk":             score,
            "total_posts":      total_posts,
            "keyword_hits":     keyword_hits,
            "matched_titles":   matched_titles[:3],
            "source":           "Reddit RSS (live)",
            "feeds_monitored":  len(_REDDIT_FEEDS),
        }
        _SOCIAL_CACHE = result
        _SOCIAL_TS    = now
        return result

    except Exception as e:
        # Fallback: correlated with cached weather risk if available
        weather_base = _cache.get("weather_risk", 0.1) if _cache else 0.1
        noise  = random.gauss(0, 0.03)
        score  = round(min(max(weather_base * 0.4 + max(0, noise), 0.0), 1.0), 3)
        return {
            "risk":   score,
            "source": f"fallback (Reddit error: {str(e)[:40]})",
        }


import os
from dotenv import load_dotenv

load_dotenv()
TOMTOM_API_KEY = os.getenv("TOMTOM_API_KEY", "")

async def _fetch_traffic_anomaly() -> Dict:
    """
    Live Traffic via TomTom API.
    If no API key is provided, falls back to the deterministic time-of-day model.
    """
    if TOMTOM_API_KEY:
        try:
            # TomTom Traffic Flow API
            url = f"https://api.tomtom.com/traffic/services/4/flowSegmentData/relative0/10/json"
            async with httpx.AsyncClient(timeout=4.0) as client:
                resp = await client.get(url, params={"point": f"{_LAT},{_LNG}", "key": TOMTOM_API_KEY})
                resp.raise_for_status()
                data = resp.json().get("flowSegmentData", {})
                
                current_speed = data.get("currentSpeed", 30)
                free_flow = data.get("freeFlowSpeed", 40)
                
                # Calculate congestion ratio (1.0 = parked, 0.0 = clear)
                congestion = 1.0 - (current_speed / max(free_flow, 1))
                risk = round(min(max(congestion, 0.0), 1.0), 3)
                
                return {
                    "risk": risk,
                    "source": "TomTom API (live)",
                    "current_speed": current_speed,
                    "free_flow": free_flow
                }
        except Exception as e:
            # Log error and fall through to the math model fallback
            pass

    # ── Fallback: Time-of-day traffic model ──
    hour   = datetime.now().hour
    minute = datetime.now().minute
    t      = hour + minute / 60.0

    morning = math.exp(-0.5 * ((t - 8.5) / 1.0) ** 2) * 0.75
    evening = math.exp(-0.5 * ((t - 18.5) / 1.2) ** 2) * 0.85
    base    = 0.05

    score = round(min(base + morning + evening, 1.0), 3)
    return {
        "risk":   score,
        "source": "time-of-day model (fallback)",
        "note":   "Add TOMTOM_API_KEY to .env for live data",
    }


# ─────────────────────────────────────────────────────────────────────────────
# Composite
# ─────────────────────────────────────────────────────────────────────────────

def _composite_risk(weather: float, seismic: float, traffic: float, social: float) -> float:
    composite = (
        0.35 * weather  +
        0.30 * seismic  +
        0.20 * traffic  +
        0.15 * social
    )
    return round(min(composite, 1.0), 3)


def _alert_level(risk: float) -> str:
    if risk >= 0.75: return "CRITICAL"
    if risk >= 0.55: return "HIGH"
    if risk >= 0.35: return "ELEVATED"
    return "NORMAL"


# ─────────────────────────────────────────────────────────────────────────────
# Main aggregator
# ─────────────────────────────────────────────────────────────────────────────

async def aggregate_signals() -> Dict:
    """
    Aggregate all signal channels.
    Called by the WebSocket loop every 5 seconds.
    Uses layered caching to avoid hammering APIs.
    """
    global _cache, _cache_ts

    now = time.time()
    if now - _cache_ts < _CACHE_TTL_S and _cache:
        # Fast path: refresh cheap in-memory signals only
        traffic_data = await _fetch_traffic_anomaly()
        social_data  = await _fetch_social_signal()

        traffic = traffic_data["risk"]
        social  = social_data["risk"]
        composite = _composite_risk(
            _cache.get("weather_risk", 0.1),
            _cache.get("seismic_risk", 0.0),
            traffic,
            social,
        )
        _cache.update({
            "traffic_anomaly":    traffic,
            "social_score":       social,
            "composite_risk":     composite,
            "alert_level":        _alert_level(composite),
            "timestamp":          datetime.now(timezone.utc).isoformat(),
            "sources": {
                **_cache.get("sources", {}),
                "traffic": traffic_data["source"],
                "social":  social_data["source"],
            },
            "social_detail": social_data,
        })
        return _cache

    # Full refresh — fetch all APIs concurrently
    weather_data, seismic_data, social_data, traffic_data = await asyncio.gather(
        _fetch_weather_risk(),
        _fetch_seismic_risk(),
        _fetch_social_signal(),
        _fetch_traffic_anomaly(),
    )

    weather_risk = weather_data.get("risk", 0.1)
    seismic_risk = seismic_data.get("risk", 0.0)
    traffic      = traffic_data["risk"]
    social       = social_data["risk"]
    composite    = _composite_risk(weather_risk, seismic_risk, traffic, social)
    tod          = (datetime.now().hour + datetime.now().minute / 60.0) / 24.0

    _cache = {
        # Channel scores
        "weather_risk":       weather_risk,
        "seismic_risk":       seismic_risk,
        "traffic_anomaly":    traffic,
        "social_score":       social,
        "time_of_day":        round(tod, 3),
        "historical_rate":    0.28,       # Bengaluru avg incident rate (static)
        "signal_correlation": composite,

        # Composite
        "composite_risk":  composite,
        "alert_level":     _alert_level(composite),

        # Metadata
        "city":      _CITY,
        "lat":       _LAT,
        "lng":       _LNG,
        "timestamp": datetime.now(timezone.utc).isoformat(),

        # Source attribution — honest labels
        "sources": {
            "weather": weather_data.get("source", "unknown"),
            "seismic": seismic_data.get("source", "unknown"),
            "traffic": traffic_data["source"],
            "social":  social_data["source"],
        },

        # Detail payloads
        "weather_detail": weather_data,
        "seismic_detail": seismic_data,
        "social_detail":  social_data,
    }
    _cache_ts = now
    return _cache
