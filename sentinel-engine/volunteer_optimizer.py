"""
Sentinel Full MILP Volunteer Dispatch Optimizer (PuLP + CBC Solver).
Solves a Mixed-Integer Linear Program over field volunteer positions, floor levels,
role specialties, and movement-window deadlines to compute optimal dispatch routes.
"""

from typing import Any, Dict, List, Optional
import pulp

from spatial_math import SpatialMathEngine


class VolunteerDispatchOptimizer:
    def __init__(self, spatial_engine: Optional[SpatialMathEngine] = None):
        self.spatial = spatial_engine or SpatialMathEngine()

    def optimize_assignments(
        self,
        tasks: List[Dict[str, Any]],
        volunteers: List[Dict[str, Any]],
        target_lat: float,
        target_lng: float,
    ) -> Dict[str, Any]:
        available = [v for v in (volunteers or []) if (v.get("status") or "AVAILABLE") == "AVAILABLE"]
        if not tasks or not available:
            return {
                "solver": "TEMPLATE_FALLBACK" if not available else "NO_TASKS",
                "status": "NO_AVAILABLE_VOLUNTEERS",
                "assignments": tasks,
                "total_eta_sec": None,
                "matched_count": 0,
            }

        prob = pulp.LpProblem("Sentinel_Volunteer_Dispatch", pulp.LpMinimize)

        x = {}
        uncovered = {}
        eta_lookup = {}
        dist_lookup = {}
        spec_bonus_lookup = {}

        for j, tsk in enumerate(tasks):
            req_units = int(tsk.get("required_units") or 1)
            uncovered[j] = pulp.LpVariable(f"uncovered_{j}", lowBound=0, upBound=req_units, cat="Continuous")

        for i, vol in enumerate(available):
            v_lat = float(vol.get("lat", target_lat))
            v_lng = float(vol.get("lng", target_lng))
            v_kmh = max(3.0, float(vol.get("speed_kmh") or 12.0))
            v_floor = int(vol.get("current_floor") or 0)
            v_spec = (vol.get("specialty") or "").lower()

            d_km = self.spatial.haversine_km(v_lat, v_lng, target_lat, target_lng)
            travel_sec = (d_km / v_kmh) * 3600.0

            for j, tsk in enumerate(tasks):
                x[(i, j)] = pulp.LpVariable(f"assign_{i}_{j}", cat="Binary")
                t_floor = int(tsk.get("target_floor") if tsk.get("target_floor") is not None else 0)
                vertical_sec = abs(t_floor - v_floor) * 20.0
                role_type = tsk.get("role_type") or "TARGET_SWEEP"
                role_offset = 10.0 if role_type == "TARGET_SWEEP" else 0.0
                eta_sec = round(travel_sec + vertical_sec + role_offset, 1)

                # Specialty alignment discount
                bonus = 0.0
                if role_type == "TARGET_SWEEP" and any(k in v_spec for k in ("breach", "indoor", "sweep", "rapid")):
                    bonus = 25.0
                elif role_type == "EXIT_CONTAINMENT" and any(k in v_spec for k in ("exit", "gate", "containment", "stair")):
                    bonus = 25.0
                elif role_type == "PERIMETER_INTERCEPT" and any(k in v_spec for k in ("transit", "perimeter", "recon")):
                    bonus = 25.0

                eta_lookup[(i, j)] = eta_sec
                dist_lookup[(i, j)] = round(d_km * 1000.0, 1)
                spec_bonus_lookup[(i, j)] = bonus

        # Objective: minimize priority-weighted ETA + window-overrun penalty + uncovered-task penalty
        obj_terms = []
        for i in range(len(available)):
            for j, tsk in enumerate(tasks):
                rank = int(tsk.get("priority_rank") or (j + 1))
                weight = max(1.0, 2.2 - 0.35 * (rank - 1))
                w_rem = tsk.get("window_remaining_sec")
                overrun_pen = 0.0
                if w_rem is not None and w_rem > 0 and eta_lookup[(i, j)] > float(w_rem):
                    overrun_pen = 1.5 * (eta_lookup[(i, j)] - float(w_rem))
                effective_cost = max(1.0, eta_lookup[(i, j)] - spec_bonus_lookup[(i, j)] + overrun_pen) * weight
                obj_terms.append(effective_cost * x[(i, j)])

        for j, tsk in enumerate(tasks):
            rank = int(tsk.get("priority_rank") or (j + 1))
            uncovered_penalty = 50000.0 * max(1.0, 2.5 - 0.4 * (rank - 1))
            obj_terms.append(uncovered_penalty * uncovered[j])

        prob += pulp.lpSum(obj_terms), "Total_Dispatch_Cost"

        # Constraint 1: Each volunteer handles at most 1 active assignment
        for i in range(len(available)):
            prob += pulp.lpSum(x[(i, j)] for j in range(len(tasks))) <= 1, f"Vol_Cap_{i}"

        # Constraint 2: Meet required units per task (or pay uncovered penalty)
        for j, tsk in enumerate(tasks):
            req_units = int(tsk.get("required_units") or 1)
            prob += (
                pulp.lpSum(x[(i, j)] for i in range(len(available))) + uncovered[j] == req_units,
                f"Task_Cov_{j}",
            )

        prob.solve(pulp.PULP_CBC_CMD(msg=False))
        solve_status = pulp.LpStatus[prob.status]

        assigned_map: Dict[int, List[Dict[str, Any]]] = {}
        total_eta = 0.0
        matched_count = 0
        for i, vol in enumerate(available):
            for j in range(len(tasks)):
                val = pulp.value(x[(i, j)])
                if val is not None and val > 0.5:
                    eta = eta_lookup[(i, j)]
                    dist_m = dist_lookup[(i, j)]
                    total_eta += eta
                    matched_count += 1
                    assigned_map.setdefault(j, []).append({
                        "volunteer_id": vol["id"],
                        "volunteer_name": vol["name"],
                        "volunteer_role": vol.get("specialty") or "Field Responder",
                        "eta_sec": eta,
                        "distance_m": dist_m,
                        "specialty_matched": spec_bonus_lookup[(i, j)] > 0,
                    })

        enriched_tasks = []
        for idx, tsk in enumerate(tasks):
            matches = assigned_map.get(idx, [])
            if not matches:
                enriched_tasks.append(dict(tsk))
                continue
            for m in matches:
                t_copy = dict(tsk)
                role_tag = tsk["unit_label"].split("(")[-1].rstrip(")") if "(" in tsk["unit_label"] else tsk["role_type"]
                t_copy["unit_label"] = f"{m['volunteer_name']} ({role_tag})"
                t_copy["assigned_volunteer_id"] = m["volunteer_id"]
                t_copy["eta_sec"] = m["eta_sec"]
                t_copy["distance_m"] = m["distance_m"]
                spec_note = " | Specialty Match" if m["specialty_matched"] else ""
                t_copy["instructions"] = (
                    f"[MILP ETA: {int(m['eta_sec'])}s | {int(m['distance_m'])}m away{spec_note}] "
                    + tsk["instructions"]
                )
                enriched_tasks.append(t_copy)

        return {
            "solver": "PULP_CBC_MILP",
            "status": solve_status,
            "objective_value": round(float(pulp.value(prob.objective) or 0.0), 2),
            "assignments": enriched_tasks,
            "total_eta_sec": round(total_eta, 1),
            "matched_count": matched_count,
        }
