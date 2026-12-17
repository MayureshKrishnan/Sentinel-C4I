"""
Sentinel Indoor Guidance & Anti-Escape Window Engine.
Converts granular building/wing/floor/room sightings into target-first
volunteer dispatch plans, movement-window countdowns, and exit containment.
"""

import math
import re
from datetime import datetime
from typing import Any, Dict, List, Optional

from ml_clustering import parse_timestamp
from volunteer_optimizer import VolunteerDispatchOptimizer


def infer_indoor_precision(tip: Dict[str, Any]) -> str:
    if tip.get("unit_room"):
        return "EXACT_UNIT"
    if tip.get("floor_number") is not None:
        return "FLOOR_ONLY"
    if tip.get("building_name"):
        return "BUILDING_ONLY"
    return "OUTDOOR_LANDMARK"


def infer_adjacent_units(unit_room: Optional[str]) -> List[str]:
    """Infer immediate adjacent room numbers on the same floor (e.g., 405 -> 404, 406)."""
    if not unit_room:
        return []
    m = re.search(r"^(.*?)(\d+)(\D*)$", str(unit_room).strip())
    if not m:
        return []
    prefix, num_str, suffix = m.groups()
    num = int(num_str)
    adj = []
    if num > 1:
        adj.append(f"{prefix}{num - 1}{suffix}")
    adj.append(f"{prefix}{num + 1}{suffix}")
    return adj


def parse_exits_list(exits_noted: Optional[str], nearby_landmarks: Optional[str]) -> List[str]:
    raw_items: List[str] = []
    for field in (exits_noted, nearby_landmarks):
        if field:
            for part in re.split(r"[,;/|]+", str(field)):
                cleaned = part.strip()
                if cleaned and cleaned not in raw_items:
                    raw_items.append(cleaned)
    if not raw_items:
        return ["Main Lobby & Front Gate", "Primary Stairwell / Lift Shaft", "Rear Service / Fire Exit"]
    return raw_items


class IndoorGuidanceEngine:
    def __init__(self):
        self.optimizer = VolunteerDispatchOptimizer()

    def estimate_indoor_speed_mps(self, case: Dict[str, Any], message: str = "") -> float:
        msg_l = (message or "").lower()
        if any(k in msg_l for k in ("running", "ran", "hastily", "पळत", "bhag", "sprint")):
            return 1.85
        med_l = (case.get("med") or "").lower()
        if any(k in med_l for k in ("dementia", "elderly", "wheelchair", "injured", "disoriented")):
            return 0.65
        v_max = float(case.get("v_max_kmh") or 5.0)
        return round(max(0.6, min(1.5, (v_max * 1000.0) / 3600.0)), 2)

    def build_guidance_plan(
        self,
        tip: Dict[str, Any],
        case: Dict[str, Any],
        now_dt: Optional[datetime] = None,
        blueprint_result: Optional[Dict[str, Any]] = None,
        volunteers: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        ref_now = now_dt or datetime.now()
        sighting_dt = parse_timestamp(tip.get("sighting_time") or tip.get("created_at"), fallback=ref_now)
        elapsed_sec = max(0.0, (ref_now - sighting_dt).total_seconds())

        building = (tip.get("building_name") or "").strip()
        wing = (tip.get("wing_block") or "").strip()
        floor_num = tip.get("floor_number")
        unit_room = (tip.get("unit_room") or "").strip()
        exits = parse_exits_list(tip.get("exits_noted"), tip.get("nearby_landmarks"))
        precision = tip.get("indoor_precision") or infer_indoor_precision(tip)

        v_mps = self.estimate_indoor_speed_mps(case, tip.get("message") or "")
        corridor_m = 25.0
        distance_source = "HEURISTIC_DEFAULT"
        if blueprint_result and blueprint_result.get("exit_routes"):
            corridor_m = float(blueprint_result.get("nearest_exit_m") or 25.0)
            distance_source = f"BLUEPRINT_ASTAR ({blueprint_result.get('source_mode')})"
            bp_exits = [r["exit_name"] for r in blueprint_result["exit_routes"] if r.get("exit_name")]
            if bp_exits:
                exits = bp_exits
        door_dwell_sec = 20.0
        floor_abs = abs(int(floor_num)) if floor_num is not None else 1
        vertical_sec = floor_abs * 28.0 if building or floor_num is not None else 15.0

        total_time_to_exit_sec = round(door_dwell_sec + (corridor_m / v_mps) + vertical_sec, 1)
        window_remaining_sec = round(total_time_to_exit_sec - elapsed_sec, 1)

        # Logistic escape probability centered at total_time_to_exit_sec
        logit = max(-10.0, min(10.0, 0.035 * (elapsed_sec - total_time_to_exit_sec)))
        escape_prob = round(max(0.05, min(0.98, 1.0 / (1.0 + math.exp(-logit)))), 3)

        if window_remaining_sec > 90.0:
            urgency_state = "LOCK_TARGET_NOW"
            urgency_banner = "TARGET LIKELY STATIONARY — DIRECT FLOOR/UNIT INTERCEPT"
        elif window_remaining_sec > 0.0:
            urgency_state = "CLOSING_WINDOW"
            urgency_banner = f"WINDOW CLOSING IN {int(window_remaining_sec)}s — SIMULTANEOUS TARGET + EXIT SEAL"
        elif elapsed_sec <= (total_time_to_exit_sec + 300.0):
            urgency_state = "LIKELY_IN_TRANSIT"
            urgency_banner = "WINDOW ELAPSED — SEAL STAIRWELLS/LOBBY FIRST, FAST-CHECK TARGET ROOM"
        else:
            urgency_state = "PERIMETER_EXPANSION"
            urgency_banner = "SUBJECT LIKELY EXITED BUILDING — EXPAND TO STREET & TRANSIT CORRIDORS"

        target_label_parts = [p for p in [
            building or "Reported Structure",
            wing,
            f"Floor {floor_num}" if floor_num is not None else None,
            unit_room or None,
        ] if p]
        target_label = " -> ".join(target_label_parts)
        adjacent_units = infer_adjacent_units(unit_room)

        skip_note = (
            f"Do NOT sweep Floors 0–{max(0, floor_abs - 1)} blindly; go straight to Floor {floor_num}."
            if floor_num is not None and floor_abs > 0
            else "Proceed directly to reported zone; avoid blind room-by-room sweep."
        )

        # Prioritized search sequence
        priority_queue = [
            {
                "priority": 1,
                "zone": target_label,
                "type": "EXACT_TARGET",
                "instruction": f"Check exact reported location ({target_label}) immediately. {skip_note}",
            },
            {
                "priority": 2,
                "zone": (
                    f"Floor {floor_num} Corridor & Adjacent ({', '.join(adjacent_units)})"
                    if floor_num is not None and adjacent_units
                    else (f"Floor {floor_num} Stair/Lift Landing" if floor_num is not None else "Immediate Vicinity")
                ),
                "type": "ADJACENT_HIGH_PROBABILITY",
                "instruction": "Check immediate corridor sightlines, stair landing, and elevator foyer on target floor only.",
            },
            {
                "priority": 3,
                "zone": " / ".join(exits[:2]),
                "type": "ESCAPE_CHOKEPOINTS",
                "instruction": f"Hold primary egress chokepoints ({', '.join(exits[:3])}) to prevent unseen exit.",
            },
        ]

        # Tactical volunteer unit assignments
        assignments: List[Dict[str, Any]] = []
        if urgency_state in ("LOCK_TARGET_NOW", "CLOSING_WINDOW"):
            assignments.append({
                "unit_label": "Volunteer Team Alpha (Target Strike)",
                "role_type": "TARGET_SWEEP",
                "priority_rank": 1,
                "target_building": building or None,
                "target_wing": wing or None,
                "target_floor": floor_num,
                "target_unit": unit_room or None,
                "exit_chokepoint": None,
                "urgency_state": urgency_state,
                "window_remaining_sec": window_remaining_sec,
                "instructions": f"Proceed directly to {target_label}. {skip_note} Tap VERIFY/MOVED on arrival.",
            })
            assignments.append({
                "unit_label": "Volunteer Team Beta (Primary Exit Seal)",
                "role_type": "EXIT_CONTAINMENT",
                "priority_rank": 2,
                "target_building": building or None,
                "target_wing": wing or None,
                "target_floor": 0,
                "target_unit": None,
                "exit_chokepoint": exits[0],
                "urgency_state": urgency_state,
                "window_remaining_sec": window_remaining_sec,
                "instructions": f"Position at {exits[0]} immediately. Observe descending stair/lift traffic and confirm attire ({case.get('cloth', 'per dossier')}).",
            })
            if len(exits) > 1:
                assignments.append({
                    "unit_label": "Volunteer Team Gamma (Secondary Exit / Stairwell)",
                    "role_type": "EXIT_CONTAINMENT",
                    "priority_rank": 3,
                    "target_building": building or None,
                    "target_wing": wing or None,
                    "target_floor": floor_num,
                    "target_unit": None,
                    "exit_chokepoint": exits[1],
                    "urgency_state": urgency_state,
                    "window_remaining_sec": window_remaining_sec,
                    "instructions": f"Cover {exits[1]} and Floor {floor_abs} stairwell access; intercept if subject exits target room.",
                })
        elif urgency_state == "LIKELY_IN_TRANSIT":
            assignments.append({
                "unit_label": "Volunteer Team Alpha (Chokepoint Containment)",
                "role_type": "EXIT_CONTAINMENT",
                "priority_rank": 1,
                "target_building": building or None,
                "target_wing": wing or None,
                "target_floor": 0,
                "target_unit": None,
                "exit_chokepoint": exits[0],
                "urgency_state": urgency_state,
                "window_remaining_sec": window_remaining_sec,
                "instructions": f"Intercept at {exits[0]} & ground lobby FIRST; subject movement window ({total_time_to_exit_sec:.0f}s) has elapsed.",
            })
            assignments.append({
                "unit_label": "Volunteer Team Beta (Rapid Target Verify)",
                "role_type": "TARGET_SWEEP",
                "priority_rank": 2,
                "target_building": building or None,
                "target_wing": wing or None,
                "target_floor": floor_num,
                "target_unit": unit_room or None,
                "exit_chokepoint": None,
                "urgency_state": urgency_state,
                "window_remaining_sec": window_remaining_sec,
                "instructions": f"Fast-verify {target_label} + {exits[1] if len(exits) > 1 else 'stairwell'} and check CCTV/watchman.",
            })
        else:
            assignments.append({
                "unit_label": "Volunteer Perimeter Squad",
                "role_type": "PERIMETER_INTERCEPT",
                "priority_rank": 1,
                "target_building": building or None,
                "target_wing": wing or None,
                "target_floor": 0,
                "target_unit": None,
                "exit_chokepoint": ", ".join(exits[:2]),
                "urgency_state": urgency_state,
                "window_remaining_sec": window_remaining_sec,
                "instructions": f"Subject likely exited {building or 'site'} ({int(elapsed_sec // 60)}m elapsed). Check gate CCTV at {exits[0]} and sweep outward roads.",
            })

        opt_solver = "TEMPLATE_FALLBACK"
        opt_total_eta = None
        if volunteers and tip.get("lat") is not None and tip.get("lng") is not None:
            opt_res = self.optimizer.optimize_assignments(
                assignments,
                volunteers,
                float(tip["lat"]),
                float(tip["lng"]),
            )
            assignments = opt_res["assignments"]
            opt_solver = opt_res["solver"]
            opt_total_eta = opt_res["total_eta_sec"]

        return {
            "tip_id": tip.get("id"),
            "indoor_precision": precision,
            "target_label": target_label,
            "building_name": building or None,
            "wing_block": wing or None,
            "floor_number": floor_num,
            "unit_room": unit_room or None,
            "adjacent_units": adjacent_units,
            "exits_chokepoints": exits,
            "corridor_distance_m": round(corridor_m, 1),
            "distance_source": distance_source,
            "elapsed_sec": round(elapsed_sec, 1),
            "indoor_speed_mps": v_mps,
            "estimated_time_to_exit_sec": total_time_to_exit_sec,
            "window_remaining_sec": window_remaining_sec,
            "escape_probability": escape_prob,
            "escape_probability_pct": round(escape_prob * 100, 1),
            "urgency_state": urgency_state,
            "urgency_banner": urgency_banner,
            "priority_queue": priority_queue,
            "optimization_solver": opt_solver,
            "total_eta_sec": opt_total_eta,
            "assignments": assignments,
            "blueprint_routes": (blueprint_result or {}).get("exit_routes"),
        }
