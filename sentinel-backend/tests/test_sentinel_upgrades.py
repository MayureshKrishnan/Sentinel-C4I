"""
Unit & Integration Tests for SENTINEL False-Positive Triage,
Confusion Matrix Analytics, and Indoor Anti-Escape Guidance.
Uses an isolated temporary SQLite DB path so sentinel.db is untouched.
"""

import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BACKEND_DIR = os.path.join(ROOT, "sentinel-backend")
ENGINE_DIR = os.path.join(ROOT, "sentinel-engine")
for p in (BACKEND_DIR, ENGINE_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

# Point SQLite DB to a temporary file before importing app.main
_tmp_dir = tempfile.TemporaryDirectory()
import app.db_sqlite as db_sqlite
db_sqlite.DB_PATH = os.path.join(_tmp_dir.name, "test_sentinel.db")
db_sqlite.init_db()

from fastapi.testclient import TestClient
from app.main import app
from triage_fp import FalsePositiveTriageEngine
from ml_clustering import MLClusteringEngine
from confusion_matrix import ConfusionMatrixTracker
from indoor_guidance import IndoorGuidanceEngine


class SentinelUpgradeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        login_res = cls.client.post("/api/v1/auth/login", json={
            "op_id": "ADMIN-MASTER",
            "password": os.environ.get("SEED_ADMIN_PASSWORD", "Sentinel-Alpha-2026"),
        })
        assert login_res.status_code == 200, f"Seeded admin login failed: {login_res.text}"
        cls.token = login_res.json()["token"]
        cls.auth_headers = {"Authorization": f"Bearer {cls.token}"}

    def test_1_spatiotemporal_distinct_corroboration_and_spam_filter(self):
        """
        Single-source rapid burst should be QUARANTINED as spam/duplicate,
        whereas two distinct reporters in the same area & time window should corroborate to ACTIONABLE.
        """
        case_res = self.client.post("/api/v1/cases", headers=self.auth_headers, json={
            "name": "Test Subject Alpha",
            "age": "12",
            "lkp": "Dadar West",
            "lkp_lat": 19.0178,
            "lkp_lng": 72.8478,
            "v_max_kmh": 5.0,
        })
        self.assertEqual(case_res.status_code, 200)
        case_id = case_res.json()["case"]["id"]

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # Tip 1 from Reporter A (single source -> NEEDS_CROSS_CHECK)
        r1 = self.client.post("/api/v1/tips/inject", json={
            "case_id": case_id,
            "lat": 19.0190,
            "lng": 72.8440,
            "source": "Citizen_A",
            "reporter_fingerprint": "fp-alpha",
            "signal_type": "Visual Sighting",
            "message": "Boy in blue school uniform seen entering Shanti Niketan Apartments",
            "sighting_time": now_str,
            "building_name": "Shanti Niketan Apartments",
            "wing_block": "Wing B",
            "floor_number": 4,
            "unit_room": "Room 405",
            "exits_noted": "West Stairwell, Main Gate",
        })
        self.assertEqual(r1.status_code, 200)
        tip1 = r1.json()["tip"]
        self.assertEqual(tip1["triage_status"], "NEEDS_CROSS_CHECK")
        self.assertIsNotNone(tip1["indoor_guidance"])
        self.assertIn("Floor 4", tip1["indoor_guidance"]["target_label"])

        # Duplicate spam from same Reporter A -> QUARANTINED
        r_dup = self.client.post("/api/v1/tips/inject", json={
            "case_id": case_id,
            "lat": 19.0190,
            "lng": 72.8440,
            "source": "Citizen_A",
            "reporter_fingerprint": "fp-alpha",
            "signal_type": "Visual Sighting",
            "message": "Boy in blue school uniform seen entering Shanti Niketan Apartments",
            "sighting_time": now_str,
        })
        self.assertEqual(r_dup.status_code, 200)
        self.assertEqual(r_dup.json()["tip"]["triage_status"], "QUARANTINED")

        # Tip 2 from distinct Reporter B nearby -> Corroborates & promotes to ACTIONABLE
        r2 = self.client.post("/api/v1/tips/inject", json={
            "case_id": case_id,
            "lat": 19.0192,
            "lng": 72.8441,
            "source": "Shopkeeper_B",
            "reporter_fingerprint": "fp-beta",
            "signal_type": "Visual Sighting",
            "message": "Saw minor in blue shirt going to 4th floor Wing B Shanti Niketan Apartments",
            "sighting_time": now_str,
            "building_name": "Shanti Niketan Apartments",
            "wing_block": "Wing B",
            "floor_number": 4,
            "unit_room": "Room 405",
            "exits_noted": "West Stairwell, Main Gate",
        })
        self.assertEqual(r2.status_code, 200)
        tip2 = r2.json()["tip"]
        self.assertEqual(tip2["triage_status"], "ACTIONABLE")
        self.assertTrue(tip2["initial_predicted_actionable"])
        self.assertGreaterEqual(tip2["cross_check_summary"]["distinct_reporters"], 2)

        # Impossible travel tip (Delhi, >1100 km away) -> QUARANTINED
        r_far = self.client.post("/api/v1/tips/inject", json={
            "case_id": case_id,
            "lat": 28.6139,
            "lng": 77.2090,
            "source": "Citizen_Far",
            "reporter_fingerprint": "fp-far",
            "signal_type": "Visual Sighting",
            "message": "Spotted near India Gate",
            "sighting_time": now_str,
        })
        self.assertEqual(r_far.status_code, 200)
        self.assertEqual(r_far.json()["tip"]["triage_status"], "QUARANTINED")

        # Verify outcomes & check Confusion Matrix (TP=1, TN=2, FN=1 if tip1 verified true or FP if false)
        v_tp = self.client.post(f"/api/v1/tips/{tip2['id']}/verify", headers=self.auth_headers, json={
            "outcome": "VERIFIED_TRUE",
            "actor_type": "VOLUNTEER",
            "actor_id": "VOL-01",
            "note": "Found on Floor 4 outside Room 405",
        })
        self.assertEqual(v_tp.status_code, 200)

        v_tn = self.client.post(f"/api/v1/tips/{r_far.json()['tip']['id']}/verify", headers=self.auth_headers, json={
            "outcome": "CONFIRMED_FALSE",
            "actor_type": "OPERATOR",
            "actor_id": "CMD-OP1",
        })
        self.assertEqual(v_tn.status_code, 200)

        cm_res = self.client.get(f"/api/v1/cases/{case_id}/confusion-matrix")
        self.assertEqual(cm_res.status_code, 200)
        cm = cm_res.json()
        self.assertEqual(cm["matrix"]["tp"], 1)
        self.assertEqual(cm["matrix"]["tn"], 1)
        self.assertEqual(cm["metrics"]["precision_pct"], 100.0)
        self.assertGreater(len(cm["threshold_tradeoffs"]), 0)

        # Check Indoor Guidance endpoint & assignment status update
        ig_res = self.client.get(f"/api/v1/cases/{case_id}/indoor-guidance")
        self.assertEqual(ig_res.status_code, 200)
        ig = ig_res.json()
        self.assertGreater(len(ig["guidance_plans"]), 0)
        self.assertGreater(len(ig["assignments"]), 0)
        asn_id = ig["assignments"][0]["id"]
        st_res = self.client.post(f"/api/v1/assignments/{asn_id}/status", headers=self.auth_headers, json={"status": "ON_SITE"})
        self.assertEqual(st_res.status_code, 200)

        # Check immutable tip history audit trail
        hist_res = self.client.get(f"/api/v1/cases/{case_id}/tip-history")
        self.assertEqual(hist_res.status_code, 200)
        self.assertGreaterEqual(len(hist_res.json()["history"]), 4)

    def test_2_indoor_urgency_window_transitions(self):
        engine = IndoorGuidanceEngine()
        case = {"id": "C1", "v_max_kmh": 5.0, "med": "None", "cloth": "Blue shirt"}
        now = datetime(2026, 12, 17, 12, 0, 0)

        # Fresh sighting on Floor 4 -> LOCK_TARGET_NOW
        fresh_tip = {
            "id": "T1",
            "building_name": "Sunrise Tower",
            "wing_block": "A",
            "floor_number": 4,
            "unit_room": "405",
            "exits_noted": "Main Lobby, East Stairwell",
            "sighting_time": (now - timedelta(seconds=15)).strftime("%Y-%m-%d %H:%M:%S"),
            "message": "Standing outside Room 405",
        }
        p1 = engine.build_guidance_plan(fresh_tip, case, now_dt=now)
        self.assertEqual(p1["urgency_state"], "LOCK_TARGET_NOW")
        self.assertEqual(p1["assignments"][0]["role_type"], "TARGET_SWEEP")
        self.assertIn("404", p1["adjacent_units"])
        self.assertIn("406", p1["adjacent_units"])

        # Sighting 3.5 minutes ago -> LIKELY_IN_TRANSIT (exit containment first!)
        aging_tip = {**fresh_tip, "sighting_time": (now - timedelta(minutes=3, seconds=30)).strftime("%Y-%m-%d %H:%M:%S")}
        p2 = engine.build_guidance_plan(aging_tip, case, now_dt=now)
        self.assertEqual(p2["urgency_state"], "LIKELY_IN_TRANSIT")
        self.assertEqual(p2["assignments"][0]["role_type"], "EXIT_CONTAINMENT")

    def test_3_anchor_conflict_and_confusion_matrix_math(self):
        tracker = ConfusionMatrixTracker()
        sample_tips = [
            {"initial_predicted_actionable": True, "ground_truth": "TRUE", "credibility_score": 82, "fp_risk_score": 10, "cross_check_summary": {"distinct_reporters": 2}},
            {"initial_predicted_actionable": True, "ground_truth": "FALSE", "credibility_score": 72, "fp_risk_score": 20, "cross_check_summary": {"distinct_reporters": 2}},
            {"initial_predicted_actionable": False, "ground_truth": "FALSE", "credibility_score": 25, "fp_risk_score": 80, "cross_check_summary": {"distinct_reporters": 1}},
            {"initial_predicted_actionable": False, "ground_truth": "TRUE", "credibility_score": 65, "fp_risk_score": 15, "cross_check_summary": {"distinct_reporters": 2}},
        ]
        res = tracker.compute_metrics(sample_tips)
        self.assertEqual(res["matrix"], {"tp": 1, "fp": 1, "tn": 1, "fn": 1})
        self.assertEqual(res["metrics"]["precision_pct"], 50.0)
        self.assertEqual(res["metrics"]["recall_pct"], 50.0)
        self.assertEqual(res["metrics"]["fpr_pct"], 50.0)
        self.assertEqual(res["metrics"]["accuracy_pct"], 50.0)

        tradeoffs = tracker.simulate_threshold_tradeoffs(sample_tips, thresholds=[60, 80])
        # At T=80: only the TP tip (cred=82) is predicted positive -> FP drops to 0, FN stays 1
        row_80 = [r for r in tradeoffs if r["threshold"] == 80][0]
        self.assertEqual(row_80["fp"], 0)
        self.assertEqual(row_80["fn"], 1)

    def test_4_anchor_conflict_and_existing_endpoints_compatibility(self):
        # Verify seeded cases, isochrone, transit chokepoints, and BSA Sec-63 certificate still work
        self.assertEqual(self.client.get("/api/v1/cases").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/cases/CASE-01/isochrone").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/cases/CASE-01/transit-chokepoints").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/cases/CASE-01/bsa-certificate").status_code, 200)

        # Verify anchor conflict: if subject is confirmed at Dadar at T, a tip 30 km away at T+2m is QUARANTINED
        fp = FalsePositiveTriageEngine()
        now = datetime(2026, 12, 17, 14, 0, 0)
        case = {"id": "C2", "lkp_lat": 19.0178, "lkp_lng": 72.8478, "last_seen_time": "2026-12-17 09:00:00", "v_max_kmh": 5.0}
        confirmed_anchor = {
            "id": "T-ANCHOR",
            "lat": 19.0178,
            "lng": 72.8478,
            "sighting_time": "2026-12-17 13:58:00",
            "created_at": "2026-12-17 13:58:00",
            "ground_truth": "TRUE",
            "triage_status": "VERIFIED_TRUE",
        }
        conflicting_tip = {
            "id": "T-NEW",
            "lat": 19.2800,
            "lng": 72.8600,
            "sighting_time": "2026-12-17 14:00:00",
            "created_at": "2026-12-17 14:00:00",
            "message": "Seen near Mira Road station in blue shirt",
            "source": "Citizen_X",
            "reporter_fingerprint": "fp-x",
            "signal_type": "Visual Sighting",
            "base_score": 60,
        }
        res = fp.evaluate_tip(
            tip=conflicting_tip,
            case=case,
            existing_tips=[confirmed_anchor],
            cluster_meta={"cluster_id": -1, "distinct_reporters": 1, "temporal_neighbors": 0},
            now_dt=now,
        )
        self.assertEqual(res["triage_status"], "QUARANTINED")
        self.assertGreaterEqual(res["fp_signals"]["impossible_travel_anchor"], 0.95)

    def test_5_vision_cv_blueprint_astar_and_scipy_optimizer(self):
        import base64
        import io
        from PIL import Image, ImageDraw
        from indian_c4i import parse_indic_tip, evaluate_dossier_attribute_match
        from blueprint_analyzer import BlueprintAnalyzer
        from volunteer_optimizer import VolunteerDispatchOptimizer

        # 1. Free-text indoor cue extraction + dossier match
        parsed = parse_indic_tip("Seen on 4th floor Wing B Room 405 wearing blue shirt")
        self.assertEqual(parsed["indoor_cues"]["floor_number"], 4)
        self.assertEqual(parsed["indoor_cues"]["wing_block"], "Wing B")
        self.assertEqual(parsed["indoor_cues"]["unit_room"], "Room 405")
        match_ok = evaluate_dossier_attribute_match(parsed["translated_summary"], parsed["extracted_entities"], "Blue school uniform")
        self.assertGreater(match_ok["match_score"], 0.5)
        self.assertEqual(match_ok["conflict_risk"], 0.0)

        # 2. Lightweight CV: blue textured shirt image vs dossier + duplicate dHash check
        img = Image.new("RGB", (64, 64), (25, 65, 195))
        draw = ImageDraw.Draw(img)
        draw.rectangle([16, 16, 48, 48], fill=(30, 80, 220))
        draw.line([0, 0, 63, 63], fill=(220, 230, 255), width=2)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        b64_blue = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

        cv_res = self.client.post("/api/v1/vision/analyze", json={
            "image_b64": b64_blue,
            "case_id": "CASE-01",
        })
        self.assertEqual(cv_res.status_code, 200)
        cv_data = cv_res.json()["cv_analysis"]
        self.assertTrue(cv_data["is_valid_image"])
        self.assertEqual(cv_data["engine"], "OPENCV_YUNET_SFACE_ONNX")
        self.assertIn("Blue", cv_data["dominant_colors"])
        self.assertIn("Blue", cv_data["matched_dossier_colors"])

        # SFace 128-D biometric embedding similarity math + reference photo endpoint
        from vision_cv import VisionCVEngine
        v_eng = VisionCVEngine()
        emb = [0.1] * 128
        m_same = v_eng.match_face_embeddings(emb, emb)
        self.assertTrue(m_same["biometric_match"])
        self.assertGreaterEqual(m_same["cosine_similarity"], 0.99)
        ref_res = self.client.post("/api/v1/cases/CASE-01/reference-photo", headers=self.auth_headers, json={"ref_image_b64": b64_blue})
        self.assertEqual(ref_res.status_code, 200)

        # 3. OpenCV Morphological Blueprint + Distance-Transform A* Solver
        bp_res = self.client.post("/api/v1/blueprints/analyze", headers=self.auth_headers, json={
            "building_name": "Shanti Niketan Apartments",
            "floor_number": 4,
            "width_m": 40.0,
            "height_m": 24.0,
            "target_unit": "Room 405",
        })
        self.assertEqual(bp_res.status_code, 200)
        bp = bp_res.json()["blueprint"]
        self.assertGreater(len(bp["exit_routes"]), 0)
        self.assertGreater(bp["nearest_exit_m"], 0.0)
        self.assertTrue(bp["exit_routes"][0]["reachable_astar"])

        bp_img = Image.new("L", (120, 80), 240)
        bp_draw = ImageDraw.Draw(bp_img)
        bp_draw.rectangle([0, 0, 119, 79], outline=20, width=3)
        bp_draw.line([20, 30, 100, 30], fill=20, width=3)
        bp_buf = io.BytesIO()
        bp_img.save(bp_buf, format="PNG")
        bp_b64 = "data:image/png;base64," + base64.b64encode(bp_buf.getvalue()).decode("ascii")
        bp_up = BlueprintAnalyzer().analyze_floorplan("Custom Tower", 2, 30.0, 20.0, image_b64=bp_b64, target_xy=(0.5, 0.2))
        self.assertEqual(bp_up["source_mode"], "OPENCV_BLUEPRINT")
        self.assertGreaterEqual(bp_up["detected_zones"], 1)
        self.assertGreater(bp_up["nearest_exit_m"], 0.0)

        # 4. PuLP MILP Volunteer Optimizer & Roster endpoints
        v_list = self.client.get("/api/v1/volunteers")
        self.assertEqual(v_list.status_code, 200)
        vols = v_list.json()["volunteers"]
        self.assertGreaterEqual(len(vols), 4)

        v_add = self.client.post("/api/v1/volunteers", headers=self.auth_headers, json={
            "name": "Unit V-Test",
            "specialty": "Indoor Breach & Sweep",
            "lat": 19.0191,
            "lng": 72.8441,
            "current_floor": 1,
        })
        self.assertEqual(v_add.status_code, 200)

        opt = VolunteerDispatchOptimizer().optimize_assignments(
            tasks=[
                {"unit_label": "Alpha (Target)", "role_type": "TARGET_SWEEP", "priority_rank": 1, "target_floor": 4, "window_remaining_sec": 120, "instructions": "Check Room 405"},
                {"unit_label": "Beta (Exit)", "role_type": "EXIT_CONTAINMENT", "priority_rank": 2, "target_floor": 0, "window_remaining_sec": 120, "instructions": "Seal Gate"},
            ],
            volunteers=v_add.json()["volunteers"],
            target_lat=19.0190,
            target_lng=72.8440,
        )
        self.assertEqual(opt["solver"], "PULP_CBC_MILP")
        self.assertEqual(opt["status"], "Optimal")
        self.assertEqual(opt["matched_count"], 2)
        self.assertIsNotNone(opt["total_eta_sec"])

        # 5. Scikit-Learn LogisticRegression Calibration on Confusion Matrix
        from confusion_matrix import ConfusionMatrixTracker
        cal = ConfusionMatrixTracker().calibrate_triage_weights([
            {"ground_truth": "TRUE", "credibility_score": 88, "fp_risk_score": 5, "cross_check_summary": {"distinct_reporters": 2}, "fp_signals": {"impossible_travel_lkp": 0.0, "spam_duplicate_risk": 0.0, "uncorroborated_risk": 0.0}},
            {"ground_truth": "TRUE", "credibility_score": 82, "fp_risk_score": 10, "cross_check_summary": {"distinct_reporters": 2}, "fp_signals": {"impossible_travel_lkp": 0.0, "spam_duplicate_risk": 0.0, "uncorroborated_risk": 0.0}},
            {"ground_truth": "FALSE", "credibility_score": 20, "fp_risk_score": 85, "cross_check_summary": {"distinct_reporters": 1}, "fp_signals": {"impossible_travel_lkp": 1.0, "spam_duplicate_risk": 0.9, "uncorroborated_risk": 0.7}},
            {"ground_truth": "FALSE", "credibility_score": 30, "fp_risk_score": 70, "cross_check_summary": {"distinct_reporters": 1}, "fp_signals": {"impossible_travel_lkp": 0.0, "spam_duplicate_risk": 0.8, "uncorroborated_risk": 0.7}},
        ])
        self.assertTrue(cal["calibrated"])
        self.assertIn("recommended_actionable_threshold", cal)

    def test_6_v35_security_auth_reputation_nlp_cv_sse_and_gps(self):
        from indian_c4i import parse_indic_tip, compute_indian_transit_network
        from vision_cv import VisionCVEngine
        from triage_fp import compute_adaptive_eps_km

        # 1. Auth enforcement: unauthenticated and forged JWT must fail with 401
        self.assertEqual(self.client.post("/api/v1/cases", json={
            "name": "NoAuth", "lkp": "X", "lkp_lat": 19.0, "lkp_lng": 72.8
        }).status_code, 401)
        self.assertEqual(self.client.post(
            "/api/v1/volunteers",
            headers={"Authorization": "Bearer invalid.jwt.token"},
            json={"name": "Fake", "lat": 19.0, "lng": 72.8}
        ).status_code, 401)
        self.assertEqual(self.client.get("/api/v1/auth/approve?op_id=OP-X&sig=bad").status_code, 403)

        # Register pending operative and ensure login is quarantined (403) or wrong pw (401)
        reg = self.client.post("/api/v1/auth/register", json={
            "name": "Inspector Rao",
            "op_id": "INSP-RAO-9",
            "role": "officer",
            "password": "StrongPassword!99"
        })
        self.assertEqual(reg.status_code, 200)
        self.assertEqual(self.client.get("/api/v1/auth/status/INSP-RAO-9").json()["status"], "pending")
        self.assertEqual(self.client.post("/api/v1/auth/login", json={"op_id": "INSP-RAO-9", "password": "wrong"}).status_code, 401)
        self.assertEqual(self.client.post("/api/v1/auth/login", json={"op_id": "INSP-RAO-9", "password": "StrongPassword!99"}).status_code, 403)

        # 2. RapidFuzz fuzzy Indic typo matching & relative sighting time extraction
        fuzzy_tip = parse_indic_tip("Seen 15 mins ago wearing neela shrit near phool market")
        self.assertIsNotNone(fuzzy_tip["relative_sighting_time"])
        self.assertIn("Blue", fuzzy_tip["extracted_entities"]["colors"])
        self.assertIn("Shirt", fuzzy_tip["extracted_entities"]["clothing"])

        # Custom multi-city transit dataset parameterization
        custom_net = compute_indian_transit_network(
            28.6139, 77.2090, elapsed_hours=1.0,
            custom_stations=[{"id": "NDLS", "name": "New Delhi Rly Stn", "line": "NR", "lat": 28.6419, "lng": 77.2195, "grp_station": "GRP New Delhi"}],
            custom_tolls=[]
        )
        self.assertEqual(custom_net["railway_nodes"][0]["id"], "NDLS")

        # 3. Multi-embedding L2 centroid merge & high-res photo OpenCV 5.x compatibility + Adaptive DBSCAN eps_km
        v_eng = VisionCVEngine()
        merged = v_eng.merge_face_embeddings([[1.0] + [0.0] * 127, [0.0, 1.0] + [0.0] * 126])
        self.assertEqual(len(merged), 128)
        from PIL import Image as _PILImage, ImageDraw as _PILDraw
        import io as _io, base64 as _b64
        hi_buf = _io.BytesIO()
        hi_img = _PILImage.new("RGB", (160, 160), (20, 60, 190))
        hi_draw = _PILDraw.Draw(hi_img)
        hi_draw.rectangle([30, 30, 130, 130], fill=(35, 85, 220))
        hi_draw.line([0, 0, 159, 159], fill=(220, 230, 255), width=3)
        hi_img.save(hi_buf, format="PNG")
        hi_res = v_eng.analyze_tip_image("data:image/png;base64," + _b64.b64encode(hi_buf.getvalue()).decode("ascii"), case_cloth="Blue shirt")
        self.assertTrue(hi_res["is_valid_image"])
        self.assertGreater(compute_adaptive_eps_km(0.6, "VEHICULAR_SUSPECT", 2), compute_adaptive_eps_km(0.6, "ELDERLY", 20))

        # 4. Volunteer GPS heartbeat & health-detail & SSE & frontend pages
        hb_res = self.client.post("/api/v1/volunteers/VOL-01/heartbeat", json={
            "lat": 19.0195, "lng": 72.8460, "current_floor": 3, "status": "ON_SITE"
        })
        self.assertEqual(hb_res.status_code, 200)
        hd = self.client.get("/api/v1/system/health-detail")
        self.assertEqual(hd.status_code, 200)
        self.assertIn("database", hd.json())
        sse = self.client.get("/api/v1/events/stream?once=1")
        self.assertEqual(sse.status_code, 200)
        self.assertIn("CONNECTED", sse.text)
        self.assertEqual(self.client.get("/volunteer_mobile.html").status_code, 200)
        self.assertEqual(self.client.get("/pipeline.html").status_code, 200)
        self.assertEqual(self.client.get("/js/sentinel_common.js").status_code, 200)

        # 5. Calibrated weight persistence in triage_config
        cal_ep = self.client.post("/api/v1/cases/CASE-01/calibrate", headers=self.auth_headers)
        self.assertEqual(cal_ep.status_code, 200)

        # 6. Coordinate-cached DEM slope mode & db_pg parity contract
        from spatial_math import SpatialMathEngine
        from app.db_pg import get_db_backend_info
        sm = SpatialMathEngine()
        sm._dem_cache[(19.018, 72.848, 24)] = [2.5] * 24
        iso_cached = sm.generate_anisotropic_isochrone(19.018, 72.848, hours_elapsed=1.0, num_vertices=24, use_live_dem=True)
        self.assertEqual(iso_cached["metrics"]["isochrone_type"], "TOBLER_ANISOTROPIC_LIVE_DEM")
        self.assertEqual(iso_cached["metrics"]["average_slope_deg"], 2.5)
        db_info = get_db_backend_info()
        self.assertIn("parity_methods", db_info)
        self.assertGreaterEqual(len(db_info["parity_methods"]), 10)


if __name__ == "__main__":
    unittest.main(verbosity=2)
