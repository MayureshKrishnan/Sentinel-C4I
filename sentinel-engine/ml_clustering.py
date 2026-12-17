import math
from datetime import datetime
from typing import Dict, List, Optional
import numpy as np
from sklearn.cluster import DBSCAN


def parse_timestamp(ts_str: Optional[str], fallback: Optional[datetime] = None) -> datetime:
    """Parse ISO or '%Y-%m-%d %H:%M:%S' timestamps safely."""
    if not ts_str:
        return fallback or datetime.now()
    cleaned = str(ts_str).strip().replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S.%f"):
        try:
            return datetime.strptime(cleaned[:26], fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(str(ts_str).replace("Z", ""))
    except Exception:
        return fallback or datetime.now()


class MLClusteringEngine:
    def __init__(self):
        self.R = 6371.0088  # Earth radius in km

    def find_clusters(self, tips_data: list, eps_km: float = 0.5, min_samples: int = 3) -> dict:
        """
        tips_data: List of dicts [{"id": 1, "lat": 19.0596, "lng": 72.8295}, ...]
        Returns a mapping of tip IDs to their assigned cluster ID (-1 means Noise).
        """
        if not tips_data or len(tips_data) < min_samples:
            return {t['id']: -1 for t in tips_data}

        coords = np.array([[t['lat'], t['lng']] for t in tips_data])
        coords_radians = np.radians(coords)
        eps_radians = eps_km / self.R

        db = DBSCAN(eps=eps_radians, min_samples=min_samples, metric='haversine', algorithm='ball_tree')
        labels = db.fit_predict(coords_radians)

        return {tip['id']: int(labels[i]) for i, tip in enumerate(tips_data)}

    def find_spatiotemporal_clusters(
        self,
        tips_data: List[dict],
        eps_km: float = 0.6,
        time_window_mins: float = 45.0,
        min_samples: int = 2,
        decay_lambda: float = 0.015,
        now_dt: Optional[datetime] = None,
    ) -> Dict[str, dict]:
        """
        Spatio-temporal clustering with independent-reporter guard and time-decay weighting.
        Excludes already-CONFIRMED_FALSE tips from corroborating new tips.
        Returns per-tip metadata: cluster_id, spatial_neighbors, temporal_neighbors,
        distinct_reporters, decayed_corroboration_weight, indoor_building_matches.
        """
        ref_now = now_dt or datetime.now()
        valid_tips = [t for t in tips_data if t.get("triage_status") != "CONFIRMED_FALSE" and t.get("ground_truth") != "FALSE"]
        spatial_labels = self.find_clusters(valid_tips, eps_km=eps_km, min_samples=min_samples)

        parsed_times = {
            t["id"]: parse_timestamp(t.get("sighting_time") or t.get("created_at"), fallback=ref_now)
            for t in valid_tips
        }

        results: Dict[str, dict] = {}
        for t in tips_data:
            tid = t["id"]
            if t not in valid_tips:
                results[tid] = {
                    "cluster_id": -1,
                    "spatial_neighbors": 0,
                    "temporal_neighbors": 0,
                    "distinct_reporters": 0,
                    "decayed_corroboration_weight": 0.0,
                    "indoor_building_matches": 0,
                    "corroborating_tip_ids": [],
                }
                continue

            cid = spatial_labels.get(tid, -1)
            t_dt = parsed_times[tid]
            t_bldg = (t.get("building_name") or "").strip().lower()
            t_rep = (t.get("reporter_fingerprint") or t.get("source") or tid).strip().lower()

            spatial_peers = [
                other for other in valid_tips
                if other["id"] != tid and cid != -1 and spatial_labels.get(other["id"], -1) == cid
            ]

            temporal_peers = []
            distinct_reps = {t_rep}
            decayed_sum = 0.0
            indoor_matches = 0

            for peer in spatial_peers:
                p_dt = parsed_times[peer["id"]]
                dt_mins = abs((t_dt - p_dt).total_seconds()) / 60.0
                if dt_mins <= time_window_mins:
                    temporal_peers.append(peer)
                    p_rep = (peer.get("reporter_fingerprint") or peer.get("source") or peer["id"]).strip().lower()
                    distinct_reps.add(p_rep)
                    age_from_now_mins = max(0.0, (ref_now - p_dt).total_seconds() / 60.0)
                    decayed_sum += math.exp(-decay_lambda * age_from_now_mins)
                    p_bldg = (peer.get("building_name") or "").strip().lower()
                    if t_bldg and p_bldg and t_bldg == p_bldg:
                        indoor_matches += 1

            effective_cluster_id = cid if len(temporal_peers) >= (min_samples - 1) else -1
            results[tid] = {
                "cluster_id": effective_cluster_id,
                "spatial_neighbors": len(spatial_peers),
                "temporal_neighbors": len(temporal_peers),
                "distinct_reporters": len(distinct_reps) if temporal_peers else 1,
                "decayed_corroboration_weight": round(decayed_sum, 3),
                "indoor_building_matches": indoor_matches,
                "corroborating_tip_ids": [p["id"] for p in temporal_peers],
            }

        return results

    def calculate_final_score(self, is_feasible: bool, cluster_id: int, base_trust: int = 50) -> int:
        """
        Legacy Layer 3 Weighted Heuristic Scoring (kept for backward compatibility).
        """
        if not is_feasible:
            return 0
        score = 30 + (base_trust * 0.2)
        if cluster_id != -1:
            score += 50
        return min(int(score), 100)
