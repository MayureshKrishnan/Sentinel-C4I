"""
Sentinel False-Positive Detection & Tip Triage Engine.
Evaluates incoming tips across kinematic feasibility, anchor consistency,
staleness decay, specificity, spam/duplicate bursts, and independent corroboration.
"""

import math
import re
from datetime import datetime
from typing import Any, Dict, List, Optional

from ml_clustering import parse_timestamp
from spatial_math import SpatialMathEngine
from indian_c4i import evaluate_dossier_attribute_match


def _tokenize(text: str) -> set:
    if not text:
        return set()
    return set(re.findall(r"[\w\u0900-\u097F]+", text.lower()))


def _jaccard_similarity(a: str, b: str) -> float:
    ta, tb = _tokenize(a), _tokenize(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


class FalsePositiveTriageEngine:
    def __init__(self, spatial_engine: Optional[SpatialMathEngine] = None):
        self.spatial = spatial_engine or SpatialMathEngine()

    def evaluate_tip(
        self,
        tip: Dict[str, Any],
        case: Dict[str, Any],
        existing_tips: List[Dict[str, Any]],
        cluster_meta: Dict[str, Any],
        indic_parsed: Optional[Dict[str, Any]] = None,
        config: Optional[Dict[str, Any]] = None,
        now_dt: Optional[datetime] = None,
        cv_analysis: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Compute FP risk, credibility score, time decay, and triage status."""
        cfg = config or {}
        actionable_threshold = float(cfg.get("actionable_threshold", 70.0))
        quarantine_fp_threshold = float(cfg.get("quarantine_fp_threshold", 60.0))
        require_distinct = bool(cfg.get("require_distinct_corroboration", True))
        decay_lambda = float(cfg.get("decay_lambda_per_min", 0.015))

        ref_now = now_dt or datetime.now()
        sighting_dt = parse_timestamp(tip.get("sighting_time") or tip.get("created_at"), fallback=ref_now)
        lkp_dt = parse_timestamp(case.get("last_seen_time"), fallback=ref_now)

        # 1. Kinematic Check vs LKP
        lkp_lat, lkp_lng = float(case["lkp_lat"]), float(case["lkp_lng"])
        tip_lat, tip_lng = float(tip["lat"]), float(tip["lng"])
        dist_lkp_km = self.spatial.haversine_distance(lkp_lat, lkp_lng, tip_lat, tip_lng)
        hours_from_lkp = max(0.1, (sighting_dt - lkp_dt).total_seconds() / 3600.0)
        v_max = float(case.get("v_max_kmh") or 5.0)
        req_speed_lkp = round(dist_lkp_km / hours_from_lkp, 2)

        is_pedestrian = req_speed_lkp <= (v_max * 1.35)
        is_vehicular = (v_max * 1.35) < req_speed_lkp <= 110.0
        lkp_impossible = req_speed_lkp > 110.0
        lkp_risk = 1.0 if lkp_impossible else (0.35 if is_vehicular else 0.0)

        # 2. Kinematic & Conflict Check vs Most Recent Confirmed/Actionable Anchor
        anchors = [
            t for t in existing_tips
            if t.get("id") != tip.get("id")
            and (t.get("ground_truth") == "TRUE" or t.get("triage_status") in ("VERIFIED_TRUE", "ACTIONABLE"))
        ]
        anchor_risk = 0.0
        anchor_note = "No prior confirmed anchor"
        anchor_speed_kmh = 0.0
        if anchors:
            anchors_sorted = sorted(
                anchors,
                key=lambda x: parse_timestamp(x.get("sighting_time") or x.get("created_at"), fallback=ref_now),
                reverse=True,
            )
            latest_anchor = anchors_sorted[0]
            a_dt = parse_timestamp(latest_anchor.get("sighting_time") or latest_anchor.get("created_at"), fallback=ref_now)
            dt_hours = max(1.0 / 60.0, abs((sighting_dt - a_dt).total_seconds()) / 3600.0)
            dist_anchor_km = self.spatial.haversine_distance(
                float(latest_anchor["lat"]), float(latest_anchor["lng"]), tip_lat, tip_lng
            )
            anchor_speed_kmh = round(dist_anchor_km / dt_hours, 2)
            if anchor_speed_kmh > 110.0 or (dt_hours <= 0.1 and dist_anchor_km > 1.0):
                anchor_risk = 1.0
                anchor_note = f"Conflicts with {latest_anchor['id']} ({dist_anchor_km:.2f} km in {dt_hours*60:.0f}m = {anchor_speed_kmh} km/h)"
            elif anchor_speed_kmh > (v_max * 2.0) and (tip.get("signal_type") != "CCTV Match"):
                anchor_risk = 0.55
                anchor_note = f"High jump from {latest_anchor['id']} ({anchor_speed_kmh} km/h)"
            else:
                anchor_note = f"Consistent with {latest_anchor['id']} ({dist_anchor_km:.2f} km)"

        # 3. Staleness & Exponential Time-Decay Weight
        age_mins = max(0.0, (ref_now - sighting_dt).total_seconds() / 60.0)
        time_decay_weight = round(math.exp(-decay_lambda * age_mins), 4)
        # Risk increases smoothly after 20 mins, caps at 1.0 around 120 mins
        staleness_risk = min(1.0, max(0.0, (age_mins - 15.0) / 90.0))

        # 4. Specificity Check (Text richness + Extracted entities + Indoor hierarchy)
        msg = (tip.get("message") or "").strip()
        tokens = _tokenize(msg)
        entities = (indic_parsed or {}).get("extracted_entities") or {}
        entity_hits = sum(len(v) for v in entities.values() if isinstance(v, list))
        has_indoor = bool(tip.get("building_name") or tip.get("floor_number") is not None or tip.get("unit_room"))
        specificity_points = min(1.0, (len(tokens) / 10.0) * 0.45 + (entity_hits * 0.15) + (0.35 if has_indoor else 0.0))
        low_specificity_risk = round(max(0.0, 1.0 - specificity_points), 3)

        # 5. Spam / Repetitive / Burst Submission Check
        rep_fp = (tip.get("reporter_fingerprint") or "").strip().lower()
        rep_src = (tip.get("source") or "").strip().lower()
        is_named_source = bool(rep_src and rep_src != "anonymous citizen")

        recent_same_reporter = []
        max_jaccard = 0.0
        oscillation_detected = False
        for prev in existing_tips:
            if prev.get("id") == tip.get("id"):
                continue
            p_fp = (prev.get("reporter_fingerprint") or "").strip().lower()
            p_src = (prev.get("source") or "").strip().lower()
            same_actor = (rep_fp and p_fp and rep_fp == p_fp) or (is_named_source and p_src == rep_src)
            if not same_actor:
                continue
            p_dt = parse_timestamp(prev.get("created_at") or prev.get("sighting_time"), fallback=ref_now)
            mins_apart = abs((ref_now - p_dt).total_seconds()) / 60.0
            if mins_apart <= 15.0:
                recent_same_reporter.append(prev)
                sim = _jaccard_similarity(msg, prev.get("original_text") or prev.get("message") or "")
                max_jaccard = max(max_jaccard, sim)
                jump_km = self.spatial.haversine_distance(float(prev["lat"]), float(prev["lng"]), tip_lat, tip_lng)
                if mins_apart <= 5.0 and jump_km > 1.5:
                    oscillation_detected = True

        burst_count = len(recent_same_reporter)
        spam_duplicate_risk = 0.0
        if oscillation_detected:
            spam_duplicate_risk = 0.95
        elif burst_count >= 3 or (burst_count >= 1 and max_jaccard >= 0.80):
            spam_duplicate_risk = min(1.0, 0.55 + 0.15 * burst_count)
        elif burst_count == 2:
            spam_duplicate_risk = 0.40

        # 6. Corroboration & Cross-Check Signal
        cluster_id = int(cluster_meta.get("cluster_id", -1))
        distinct_reporters = int(cluster_meta.get("distinct_reporters", 1))
        temporal_neighbors = int(cluster_meta.get("temporal_neighbors", 0))
        decayed_weight = float(cluster_meta.get("decayed_corroboration_weight", 0.0))
        indoor_matches = int(cluster_meta.get("indoor_building_matches", 0))

        trusted_signal = tip.get("signal_type") in ("CCTV Match",) or tip.get("reporter_type") in ("transit", "volunteer")
        has_independent_corroboration = (cluster_id != -1 and distinct_reporters >= 2 and temporal_neighbors >= 1)
        if has_independent_corroboration:
            uncorroborated_risk = 0.0
        elif trusted_signal:
            uncorroborated_risk = 0.20
        else:
            uncorroborated_risk = 0.70

        # 7. Dossier Attribute Match (Text + Full OpenCV YuNet/SFace Biometric + Attire CV)
        attr_eval = evaluate_dossier_attribute_match(
            msg,
            (indic_parsed or {}).get("extracted_entities") or {},
            case.get("cloth"),
        )
        attribute_conflict_risk = float(attr_eval.get("conflict_risk", 0.0))
        face_match_bonus = 0.0
        cv = cv_analysis or {}
        if cv.get("has_image"):
            if not cv.get("is_valid_image", True):
                attribute_conflict_risk = max(attribute_conflict_risk, float(cv.get("cv_risk_penalty", 0.45)))
            elif cv.get("is_duplicate_image"):
                spam_duplicate_risk = max(spam_duplicate_risk, 0.85)
            else:
                attribute_conflict_risk = max(
                    attribute_conflict_risk,
                    float(cv.get("attire_conflict_risk", 0.0)),
                    float(cv.get("face_conflict_risk", 0.0)),
                )
                face_match_bonus = float(cv.get("face_match_bonus", 0.0))

        # Weighted False-Positive Risk Score (0 - 100)
        fp_signals = {
            "impossible_travel_lkp": round(lkp_risk, 3),
            "impossible_travel_anchor": round(anchor_risk, 3),
            "staleness_risk": round(staleness_risk, 3),
            "low_specificity_risk": round(low_specificity_risk, 3),
            "spam_duplicate_risk": round(spam_duplicate_risk, 3),
            "uncorroborated_risk": round(uncorroborated_risk, 3),
            "attribute_conflict_risk": round(attribute_conflict_risk, 3),
            "matched_attributes": attr_eval.get("matched_attributes", []),
            "conflicting_colors": attr_eval.get("conflicting_colors", []),
            "cv_summary": cv.get("summary") if cv.get("has_image") else None,
            "biometric_match": bool((cv.get("biometric") or {}).get("biometric_match")) if cv.get("has_image") else False,
            "req_speed_lkp_kmh": req_speed_lkp,
            "anchor_speed_kmh": anchor_speed_kmh,
            "anchor_note": anchor_note,
            "age_mins": round(age_mins, 1),
            "burst_count_15m": burst_count,
            "max_text_similarity": round(max_jaccard, 2),
        }

        # Optional closed-loop LogisticRegression weight blend when enabled
        cfg = config or {}
        use_calibrated = bool(cfg.get("use_calibrated_weights")) and isinstance(cfg.get("learned_weights"), dict)
        calibrated_delta = 0.0
        if use_calibrated:
            lw = cfg["learned_weights"]
            cred_w = float(lw.get("credibility_score", 0.0))
            fp_w = float(lw.get("fp_risk_score", 0.0))
            # Bounded adaptation delta +/- 12 pts so physics & sanity remain authoritative
            calibrated_delta = max(-12.0, min(12.0, (cred_w * 4.0) - (fp_w * 3.0)))

        # Reporter longitudinal reputation modifier (from reporter_reputation table)
        rep_meta = tip.get("reporter_reputation") or {}
        rep_score = float(rep_meta.get("reputation_score", 50.0)) if rep_meta else 50.0
        rep_verified_n = int(rep_meta.get("total_verified", 0)) if rep_meta else 0
        rep_fp_adj = 0.0
        rep_cred_adj = 0.0
        if rep_verified_n >= 2:
            # Deviation from neutral 50
            delta_50 = rep_score - 50.0
            rep_cred_adj = max(-12.0, min(10.0, delta_50 * 0.25))
            rep_fp_adj = max(-8.0, min(12.0, -delta_50 * 0.22))
        fp_signals["reporter_reputation_score"] = round(rep_score, 1)
        fp_signals["reporter_verified_count"] = rep_verified_n

        weighted_risk = (
            0.26 * lkp_risk
            + 0.22 * anchor_risk
            + 0.17 * spam_duplicate_risk
            + 0.11 * staleness_risk
            + 0.09 * low_specificity_risk
            + 0.07 * uncorroborated_risk
            + 0.08 * attribute_conflict_risk
        )
        fp_risk_score = round(max(0.0, min(100.0, weighted_risk * 100.0 + rep_fp_adj)), 2)
        if lkp_impossible or anchor_risk >= 0.95 or spam_duplicate_risk >= 0.90:
            fp_risk_score = max(fp_risk_score, 85.0)

        # Credibility Score (0 - 100)
        base_trust = float(tip.get("base_score") or 50.0)
        source_component = (base_trust / 100.0) * 20.0 + (8.0 if trusted_signal else 0.0)
        feasibility_component = 28.0 if is_pedestrian else (16.0 if is_vehicular else 0.0)
        corroboration_component = min(38.0, decayed_weight * 22.0 + (10.0 if has_independent_corroboration else 0.0) + min(8.0, indoor_matches * 4.0))
        specificity_component = specificity_points * 12.0
        attr_bonus = (attr_eval.get("match_score", 0.5) - 0.5) * 8.0
        if cv.get("has_image") and cv.get("is_valid_image") and not cv.get("is_duplicate_image"):
            attr_bonus += (float(cv.get("attire_match_score", 0.5)) - 0.3) * 8.0 + (face_match_bonus * 24.0)

        biometric_trusted = trusted_signal or (face_match_bonus >= 0.9)
        raw_cred = time_decay_weight * (feasibility_component + source_component + corroboration_component + specificity_component + attr_bonus)
        credibility_score = round(max(0.0, min(100.0, raw_cred - 0.50 * fp_risk_score + rep_cred_adj + calibrated_delta)), 2)

        # Hard Physics / Fraud Quarantine Gate -> Triage Status Assignment
        if lkp_impossible:
            triage_status = "QUARANTINED"
            credibility_score = 0.0
            reason = f"QUARANTINED: Exceeds physical speed limit from LKP ({req_speed_lkp} km/h > 110 km/h)"
        elif anchor_risk >= 0.95:
            triage_status = "QUARANTINED"
            reason = f"QUARANTINED: {anchor_note}"
        elif spam_duplicate_risk >= 0.70:
            triage_status = "QUARANTINED"
            reason = f"QUARANTINED: Repetitive/burst submission anomaly (burst={burst_count}, sim={max_jaccard:.2f})"
        elif fp_risk_score >= quarantine_fp_threshold or credibility_score < 30.0:
            triage_status = "QUARANTINED"
            reason = f"QUARANTINED: High false-positive risk ({fp_risk_score:.0f}%) / low credibility ({credibility_score:.0f}%)"
        elif credibility_score >= actionable_threshold and (has_independent_corroboration or (not require_distinct) or (biometric_trusted and fp_risk_score < 25.0)):
            triage_status = "ACTIONABLE"
            if has_independent_corroboration:
                reason = f"ACTIONABLE: Corroborated by {distinct_reporters} independent sources in Cluster #{cluster_id}"
            else:
                reason = f"ACTIONABLE: High-trust {tip.get('signal_type')} within physical & temporal envelope"
        else:
            triage_status = "NEEDS_CROSS_CHECK"
            if is_vehicular:
                reason = f"CROSS-CHECK: Highway/transit speed ({req_speed_lkp} km/h); awaiting corroboration"
            elif not has_independent_corroboration:
                reason = "CROSS-CHECK: Physically feasible; awaiting independent 2nd-source corroboration"
            else:
                reason = "CROSS-CHECK: Moderate credibility or aging report; verify before full dispatch"

        tier_map = {
            "ACTIONABLE": "HIGH",
            "NEEDS_CROSS_CHECK": "REVIEW",
            "QUARANTINED": "REJECTED",
            "VERIFIED_TRUE": "HIGH",
            "CONFIRMED_FALSE": "REJECTED",
        }
        cross_check_summary = {
            "cluster_id": cluster_id,
            "spatial_neighbors": cluster_meta.get("spatial_neighbors", 0),
            "temporal_neighbors": temporal_neighbors,
            "distinct_reporters": distinct_reporters,
            "decayed_corroboration_weight": decayed_weight,
            "indoor_building_matches": indoor_matches,
            "corroborating_tip_ids": cluster_meta.get("corroborating_tip_ids", []),
            "is_pedestrian_feasible": is_pedestrian,
            "is_vehicular_corridor": is_vehicular,
        }

        return {
            "fp_risk_score": fp_risk_score,
            "credibility_score": credibility_score,
            "final_score": int(round(credibility_score)),
            "time_decay_weight": time_decay_weight,
            "triage_status": triage_status,
            "tier": tier_map[triage_status],
            "initial_predicted_actionable": triage_status == "ACTIONABLE",
            "fp_signals": fp_signals,
            "cross_check_summary": cross_check_summary,
            "distance_km": round(dist_lkp_km, 2),
            "reason": reason,
        }


def compute_adaptive_eps_km(base_eps_km: float = 0.6, mobility_profile: str = "STANDARD", tip_count: int = 0) -> float:
    """
    Adapts spatio-temporal DBSCAN neighborhood radius by subject mobility profile
    and tip density so dense urban sightings avoid over-merging while sparse trails
    still cluster across highway exits.
    """
    profile_mult = {
        "ELDERLY": 0.75,
        "CHILD_ON_FOOT": 0.85,
        "STANDARD": 1.0,
        "VEHICULAR_SUSPECT": 1.75,
    }.get((mobility_profile or "STANDARD").upper(), 1.0)
    density_mult = 0.85 if tip_count >= 15 else (1.15 if tip_count <= 3 else 1.0)
    return round(max(0.25, min(2.5, float(base_eps_km) * profile_mult * density_mult)), 3)
