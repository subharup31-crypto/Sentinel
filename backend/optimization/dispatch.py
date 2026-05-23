"""
SENTINEL — Emergency Dispatch Optimizer

Primary:  Greedy Haversine solver (sub-millisecond, deterministic)
Secondary: QUBO Simulated Annealing (quantum-inspired, runs async for validation)

The greedy solver assigns the closest available responder of each required type.
QUBO runs the same problem formulation as a D-Wave quantum annealer would.
"""

import math
import random
import time
from dataclasses import dataclass, field
from typing import List, Dict, Optional


# ─────────────────────────────────────────────────────────────────────────────
# Data models
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class Responder:
    id:        str
    name:      str
    type:      str          # 'ambulance' | 'fire' | 'police'
    lat:       float
    lng:       float
    available: bool = True


@dataclass
class Incident:
    id:             str
    lat:            float
    lng:            float
    severity:       int     # 1-5
    required_units: Dict[str, int] = field(default_factory=dict)
    # e.g. {"ambulance": 2, "fire": 1, "police": 2}


# ─────────────────────────────────────────────────────────────────────────────
# Haversine distance (meters)
# ─────────────────────────────────────────────────────────────────────────────

def haversine_m(lat1, lng1, lat2, lng2) -> float:
    R = 6_371_000  # Earth radius in meters
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi  = math.radians(lat2 - lat1)
    dlam  = math.radians(lng2 - lng1)
    a = math.sin(dphi/2)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(dlam/2)**2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def eta_minutes(distance_m: float, speed_kmh: float = 50.0) -> int:
    return max(1, int((distance_m / 1000) / speed_kmh * 60))


# ─────────────────────────────────────────────────────────────────────────────
# PRIMARY: Greedy Nearest-Available Solver
# ─────────────────────────────────────────────────────────────────────────────

def greedy_dispatch(responders: List[Responder], incident: Incident) -> Dict:
    """
    Assign closest available responders for each required unit type.
    O(n) per unit type — sub-millisecond for typical fleet sizes.
    """
    t_start = time.perf_counter()

    assigned       = []
    unmet          = {}
    reasoning      = []
    total_assigned = 0

    for unit_type, count_needed in incident.required_units.items():
        candidates = [
            r for r in responders
            if r.available and r.type == unit_type
        ]
        # Sort by distance to incident
        candidates.sort(
            key=lambda r: haversine_m(r.lat, r.lng, incident.lat, incident.lng)
        )

        allocated = 0
        for responder in candidates[:count_needed]:
            dist = haversine_m(responder.lat, responder.lng, incident.lat, incident.lng)
            eta  = eta_minutes(dist)
            assigned.append({
                "unit_id":   responder.id,
                "unit_name": responder.name,
                "unit_type": responder.type,
                "distance_m": round(dist),
                "eta_minutes": eta,
                "priority": _priority(incident.severity, allocated),
            })
            reasoning.append(
                f"{responder.name} → {round(dist/1000,1)} km ({eta} min ETA)"
            )
            allocated += 1

        if allocated < count_needed:
            unmet[unit_type] = count_needed - allocated
            reasoning.append(
                f"⚠️  Only {allocated}/{count_needed} {unit_type} available"
            )
        total_assigned += allocated

    elapsed_ms = round((time.perf_counter() - t_start) * 1000, 2)

    return {
        "solver":        "Greedy Haversine (primary)",
        "incident_id":   incident.id,
        "assigned":      assigned,
        "total_assigned": total_assigned,
        "unmet_demand":  unmet,
        "reasoning":     reasoning,
        "solve_time_ms": elapsed_ms,
        "coverage":      _coverage_score(incident.required_units, unmet),
    }


def _priority(severity: int, index: int) -> str:
    if severity >= 4 and index == 0:
        return "IMMEDIATE"
    if severity >= 3:
        return "URGENT"
    return "ROUTINE"


def _coverage_score(required: Dict[str, int], unmet: Dict[str, int]) -> float:
    total_req = sum(required.values())
    total_unmet = sum(unmet.values())
    if total_req == 0:
        return 1.0
    return round((total_req - total_unmet) / total_req, 3)


# ─────────────────────────────────────────────────────────────────────────────
# SECONDARY: QUBO Simulated Annealing (quantum-inspired validation)
# ─────────────────────────────────────────────────────────────────────────────

def qubo_dispatch(responders: List[Responder], incident: Incident) -> Dict:
    """
    QUBO formulation: same mathematical structure as D-Wave quantum annealer.
    Solved via simulated annealing on classical hardware.

    Objective: minimise Σ distance_ij * x_ij
    Subject to:
      - Σ_j x_ij = required[type_i]     (demand satisfaction)
      - x_ij ≤ available_j               (availability)
      - x_ij ∈ {0, 1}                   (binary assignment)
    """
    t_start = time.perf_counter()

    available = [r for r in responders if r.available]
    if not available:
        return {"solver": "QUBO SA", "error": "No responders available"}

    # Build cost matrix: cost[i] = normalized distance from responder i to incident
    max_dist = 50_000  # 50 km normalisation
    costs = {
        r.id: min(
            haversine_m(r.lat, r.lng, incident.lat, incident.lng) / max_dist, 1.0
        )
        for r in available
    }

    # Simulated annealing
    T     = 10.0
    T_min = 0.01
    alpha = 0.95
    best_assignment: Dict[str, List[str]] = {t: [] for t in incident.required_units}
    best_cost = float("inf")
    current   = {t: [] for t in incident.required_units}

    while T > T_min:
        # Propose swap: randomly add or remove a responder assignment
        candidate = _deep_copy_assignment(current)
        _perturb(candidate, available, incident.required_units)

        cost = _compute_cost(candidate, costs, incident.required_units)
        delta = cost - _compute_cost(current, costs, incident.required_units)

        if delta < 0 or random.random() < math.exp(-delta / T):
            current = candidate
            if cost < best_cost:
                best_cost = cost
                best_assignment = _deep_copy_assignment(current)

        T *= alpha

    elapsed_ms = round((time.perf_counter() - t_start) * 1000, 2)

    assigned = []
    for unit_type, ids in best_assignment.items():
        for uid in ids:
            resp = next((r for r in available if r.id == uid), None)
            if resp:
                dist = haversine_m(resp.lat, resp.lng, incident.lat, incident.lng)
                assigned.append({
                    "unit_id":    resp.id,
                    "unit_name":  resp.name,
                    "unit_type":  resp.type,
                    "distance_m": round(dist),
                    "eta_minutes": eta_minutes(dist),
                })

    return {
        "solver":        "QUBO Simulated Annealing (quantum-inspired)",
        "incident_id":   incident.id,
        "assigned":      assigned,
        "total_assigned": sum(len(v) for v in best_assignment.values()),
        "qubo_cost":     round(best_cost, 4),
        "solve_time_ms": elapsed_ms,
        "temperature_schedule": f"T₀=10 → T_min=0.01, α=0.95",
    }


def _deep_copy_assignment(a: Dict) -> Dict:
    return {k: list(v) for k, v in a.items()}


def _perturb(assignment: Dict, available: List[Responder], required: Dict[str, int]):
    unit_type = random.choice(list(required.keys()))
    pool = [r.id for r in available if r.type == unit_type]
    if not pool:
        return
    action = random.choice(["add", "remove"])
    current_ids = assignment.get(unit_type, [])
    if action == "add" and len(current_ids) < required[unit_type]:
        candidates = [p for p in pool if p not in current_ids]
        if candidates:
            current_ids.append(random.choice(candidates))
    elif action == "remove" and current_ids:
        current_ids.remove(random.choice(current_ids))
    assignment[unit_type] = current_ids


def _compute_cost(assignment: Dict, costs: Dict, required: Dict) -> float:
    total = 0.0
    penalty = 0.0
    for unit_type, ids in assignment.items():
        for uid in ids:
            total += costs.get(uid, 1.0)
        # Penalty for not meeting demand
        shortfall = max(0, required.get(unit_type, 0) - len(ids))
        penalty += shortfall * 10.0
    return total + penalty


# ─────────────────────────────────────────────────────────────────────────────
# Public API — uses greedy as primary, QUBO for audit
# ─────────────────────────────────────────────────────────────────────────────

def optimize_dispatch(
    responders: List[Responder],
    incident: Incident,
    run_qubo: bool = True,
) -> Dict:
    """
    Primary: Greedy (returned immediately for dispatch)
    Secondary: QUBO (runs and appended for audit/comparison)
    """
    result = greedy_dispatch(responders, incident)

    if run_qubo:
        try:
            qubo_result = qubo_dispatch(responders, incident)
            result["qubo_validation"] = qubo_result
        except Exception as e:
            result["qubo_validation"] = {"error": str(e)}

    return result
