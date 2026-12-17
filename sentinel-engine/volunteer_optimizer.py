"""
Sentinel Optimal Volunteer Dispatch Engine (SciPy Linear Sum Assignment).
Pairs available field volunteers with prioritized indoor target & exit containment
tasks by minimizing priority-weighted travel + vertical floor ETA.
"""

from typing import Any, Dict, List, Optional
import numpy as np
from scipy.optimize import linear_sum_assignment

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
                "assignments": tasks,
                "total_eta_sec": None,
                "matched_count": 0,
            }

        n_vol = len(available)
        n_tsk = len(tasks)
        cost_matrix = np.zeros((n_vol, n_tsk), dtype=np.float64)
        eta_matrix = np.zeros((n_vol, n_tsk), dtype=np.float64)
        dist_matrix = np.zeros((n_vol, n_tsk), dtype=np.float64)

        for i, vol in enumerate(available):
            v_lat = float(vol.get("lat", target_lat))
            v_lng = float(vol.get("lng", target_lng))
            v_kmh = max(3.0, float(vol.get("speed_kmh") or 12.0))
            v_floor = int(vol.get("current_floor") or 0)

            d_km = self.spatial.haversine_km(v_lat, v_lng, target_lat, target_lng)
            travel_sec = (d_km / v_kmh) * 3600.0

            for j, tsk in enumerate(tasks):
                t_floor = int(tsk.get("target_floor") if tsk.get("target_floor") is not None else 0)
                vertical_sec = abs(t_floor - v_floor) * 20.0
                # Slight exit-approach offset for containment vs interior breach
                role_offset = 10.0 if tsk.get("role_type") == "TARGET_SWEEP" else 0.0
                eta_sec = round(travel_sec + vertical_sec + role_offset, 1)

                rank = int(tsk.get("priority_rank") or (j + 1))
                weight = max(1.0, 2.0 - 0.3 * (rank - 1))

                eta_matrix[i, j] = eta_sec
                dist_matrix[i, j] = round(d_km * 1000.0, 1)
                cost_matrix[i, j] = eta_sec * weight

        row_ind, col_ind = linear_sum_assignment(cost_matrix)

        assigned_map: Dict[int, Dict[str, Any]] = {}
        total_eta = 0.0
        for r_idx, c_idx in zip(row_ind, col_ind):
            vol = available[r_idx]
            eta = float(eta_matrix[r_idx, c_idx])
            dist_m = float(dist_matrix[r_idx, c_idx])
            total_eta += eta
            assigned_map[c_idx] = {
                "volunteer_id": vol["id"],
                "volunteer_name": vol["name"],
                "volunteer_role": vol.get("specialty") or "Field Responder",
                "eta_sec": eta,
                "distance_m": dist_m,
            }

        enriched_tasks = []
        for idx, tsk in enumerate(tasks):
            t_copy = dict(tsk)
            match = assigned_map.get(idx)
            if match:
                t_copy["unit_label"] = f"{match['volunteer_name']} ({tsk['unit_label'].split('(')[-1].rstrip(')')})"
                t_copy["assigned_volunteer_id"] = match["volunteer_id"]
                t_copy["eta_sec"] = match["eta_sec"]
                t_copy["distance_m"] = match["distance_m"]
                t_copy["instructions"] = (
                    f"[OPTIMAL ETA: {int(match['eta_sec'])}s | {int(match['distance_m'])}m away] "
                    + tsk["instructions"]
                )
            enriched_tasks.append(t_copy)

        return {
            "solver": "SCIPY_LINEAR_SUM_ASSIGNMENT",
            "assignments": enriched_tasks,
            "total_eta_sec": round(total_eta, 1),
            "matched_count": len(assigned_map),
        }
