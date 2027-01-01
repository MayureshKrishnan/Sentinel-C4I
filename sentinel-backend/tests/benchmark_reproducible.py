import os
import sys
import time
import io
import base64
import statistics
from datetime import datetime, timedelta
import numpy as np
from PIL import Image, ImageDraw
from sklearn.model_selection import StratifiedKFold
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, f1_score, accuracy_score

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "sentinel-engine"))
sys.path.insert(0, os.path.join(ROOT, "sentinel-backend"))
os.environ["SENTINEL_OFFLINE_DEM"] = "1"

from spatial_math import SpatialMathEngine
from ml_clustering import MLClusteringEngine
from triage_fp import FalsePositiveTriageEngine, compute_adaptive_eps_km
from confusion_matrix import ConfusionMatrixTracker
from blueprint_analyzer import BlueprintAnalyzer
from volunteer_optimizer import VolunteerDispatchOptimizer
from vision_cv import VisionCVEngine
from indian_c4i import parse_indic_tip, compute_indian_transit_network, generate_bsa_section_63_certificate

now = datetime(2026, 12, 18, 12, 0, 0)
case = {
    "id": "CASE-BENCH",
    "name": "Arjun Mehta",
    "age": "14",
    "lkp": "Dadar Railway Station, Mumbai",
    "lkp_lat": 19.0178,
    "lkp_lng": 72.8478,
    "last_seen_time": (now - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S"),
    "cloth": "Blue school uniform, navy backpack",
    "v_max_kmh": 5.0,
    "mobility_profile": "STANDARD",
    "cctns_fir": "CCTNS FIR-248/2026",
    "police_station": "Dadar Police Station, Zone-V",
    "bns_section": "BNS 137(2)",
}

# Reproducible N=40 workload with realistic witness base_scores (72-80) and adversarial/stale subsets
tips_spec = []
cluster_centers = [
    (19.0190, 72.8440, "Shanti Niketan Apartments", 4, "Room 405"),
    (19.0215, 72.8465, "Kohinoor Square", 2, "Room 204"),
    (19.0162, 72.8495, "Dadar Flower Market Bldg", 1, "Shop 12"),
    (19.0235, 72.8428, "Siddhivinayak Complex", 3, "Room 302"),
]
for ci, (clat, clng, bldg, flr, unit) in enumerate(cluster_centers):
    for j in range(4):
        tips_spec.append({
            "id": f"T-TRUE-{ci}-{j}",
            "lat": clat + (j * 0.00015),
            "lng": clng + (j * 0.00012),
            "source": f"Witness_{ci}_{j}",
            "reporter_type": "police" if j == 0 else "citizen",
            "reporter_fingerprint": f"fp-true-{ci}-{j}",
            "signal_type": "Police CCTV" if j == 0 else "Visual Sighting",
            "message": f"Boy in blue uniform on floor {flr} {bldg} near {unit}",
            "base_score": 80 if j == 0 else 72,
            "sighting_time": (now - timedelta(minutes=3 + j)).strftime("%Y-%m-%d %H:%M:%S"),
            "created_at": now.strftime("%Y-%m-%d %H:%M:%S"),
            "building_name": bldg,
            "floor_number": flr,
            "unit_room": unit,
            "indoor_precision": "EXACT_UNIT",
            "gt": "TRUE",
        })

for k in range(6):
    tips_spec.append({
        "id": f"T-STALE-{k}",
        "lat": 19.0280 + k * 0.002,
        "lng": 72.8510 - k * 0.001,
        "source": f"StaleWitness_{k}",
        "reporter_fingerprint": f"fp-stale-{k}",
        "signal_type": "Visual Sighting",
        "message": "Maybe seen earlier near road",
        "base_score": 55,
        "sighting_time": (now - timedelta(minutes=55)).strftime("%Y-%m-%d %H:%M:%S"),
        "created_at": now.strftime("%Y-%m-%d %H:%M:%S"),
        "indoor_precision": "OUTDOOR_LANDMARK",
        "gt": "TRUE",
    })

for k in range(8):
    tips_spec.append({
        "id": f"T-SPOOF-{k}",
        "lat": 20.5 + k * 0.8,
        "lng": 73.5 + k * 0.5,
        "source": f"SpoofSrc_{k}",
        "reporter_fingerprint": f"fp-spoof-{k}",
        "signal_type": "Visual Sighting",
        "message": "Seen near highway toll",
        "base_score": 78,
        "sighting_time": (now - timedelta(minutes=2)).strftime("%Y-%m-%d %H:%M:%S"),
        "created_at": now.strftime("%Y-%m-%d %H:%M:%S"),
        "indoor_precision": "OUTDOOR_LANDMARK",
        "gt": "FALSE",
    })

for k in range(6):
    tips_spec.append({
        "id": f"T-SPAM-{k}",
        "lat": 19.0185,
        "lng": 72.8460,
        "source": "BotReporter_X",
        "reporter_fingerprint": "fp-bot-x",
        "signal_type": "Visual Sighting",
        "message": "Urgent boy spotted near Dadar West main circle wearing blue uniform",
        "base_score": 75,
        "sighting_time": (now - timedelta(seconds=30 + k * 5)).strftime("%Y-%m-%d %H:%M:%S"),
        "created_at": (now - timedelta(seconds=30)).strftime("%Y-%m-%d %H:%M:%S"),
        "indoor_precision": "OUTDOOR_LANDMARK",
        "gt": "FALSE",
    })

anchor_tip = {
    "id": "T-ANCHOR-0",
    "lat": 19.0190,
    "lng": 72.8440,
    "sighting_time": (now - timedelta(minutes=3)).strftime("%Y-%m-%d %H:%M:%S"),
    "created_at": now.strftime("%Y-%m-%d %H:%M:%S"),
    "ground_truth": "TRUE",
    "triage_status": "VERIFIED_TRUE",
}
for k in range(4):
    tips_spec.append({
        "id": f"T-ANCHOR-CONFLICT-{k}",
        "lat": 19.260 + k * 0.03,
        "lng": 72.860,
        "source": f"HoaxReporter_{k}",
        "reporter_fingerprint": f"fp-hoax-{k}",
        "signal_type": "Visual Sighting",
        "message": "Spotted wearing red shirt far north",
        "base_score": 74,
        "sighting_time": (now - timedelta(minutes=1)).strftime("%Y-%m-%d %H:%M:%S"),
        "created_at": now.strftime("%Y-%m-%d %H:%M:%S"),
        "indoor_precision": "OUTDOOR_LANDMARK",
        "gt": "FALSE",
    })

sm = SpatialMathEngine()
ml = MLClusteringEngine()
fp = FalsePositiveTriageEngine(sm)
cm = ConfusionMatrixTracker()

processed = [anchor_tip]
for raw in tips_spec:
    cand = {k: v for k, v in raw.items() if k != "gt"}
    all_so_far = processed + [cand]
    eps = compute_adaptive_eps_km(0.6, case["mobility_profile"], len(processed))
    clusters = ml.find_spatiotemporal_clusters(all_so_far, eps_km=eps, time_window_mins=45.0, min_samples=2, now_dt=now)
    ev = fp.evaluate_tip(cand, case, processed, clusters.get(cand["id"], {"cluster_id": -1}), now_dt=now)
    cand.update({
        "credibility_score": ev["credibility_score"],
        "fp_risk_score": ev["fp_risk_score"],
        "triage_status": ev["triage_status"],
        "initial_predicted_actionable": ev["initial_predicted_actionable"],
        "cross_check_summary": ev["cross_check_summary"],
        "fp_signals": ev["fp_signals"],
        "ground_truth": raw["gt"],
        "reason": ev["reason"],
    })
    processed.append(cand)

eval_tips = processed[1:]

def eval_flags(flags_list):
    tp = sum(1 for p, t in zip(flags_list, eval_tips) if p and t["ground_truth"] == "TRUE")
    fp_c = sum(1 for p, t in zip(flags_list, eval_tips) if p and t["ground_truth"] == "FALSE")
    fn = sum(1 for p, t in zip(flags_list, eval_tips) if (not p) and t["ground_truth"] == "TRUE")
    tn = sum(1 for p, t in zip(flags_list, eval_tips) if (not p) and t["ground_truth"] == "FALSE")
    return {
        "tp": tp, "fp": fp_c, "tn": tn, "fn": fn,
        "prec": round(100.0 * tp / max(1, tp + fp_c), 1),
        "rec": round(100.0 * tp / max(1, tp + fn), 1),
        "fpr": round(100.0 * fp_c / max(1, fp_c + tn), 1),
        "acc": round(100.0 * (tp + tn) / len(eval_tips), 1),
        "f1": round(100.0 * (2 * tp) / max(1, 2 * tp + fp_c + fn), 1),
    }

if __name__ == "__main__":
    print("1. Accept-All:", eval_flags([True] * len(eval_tips)))
    print("2. Score>=70 Only:", eval_flags([t["base_score"] >= 70 for t in eval_tips]))
    print("3. Speed+Dedup Rules Only:", eval_flags([
        (t["base_score"] >= 70)
        and (t["fp_signals"]["impossible_travel_lkp"] < 1.0)
        and (t["fp_signals"]["spam_duplicate_risk"] < 0.70)
        for t in eval_tips
    ]))
    print("4. Full SENTINEL V3.6:", eval_flags([bool(t["initial_predicted_actionable"]) for t in eval_tips]))
    print("Threshold Sweep:", cm.simulate_threshold_tradeoffs(eval_tips, thresholds=[50, 60, 70, 80, 85]))
    print("Calibrated LogReg:", cm.calibrate_triage_weights(eval_tips))
