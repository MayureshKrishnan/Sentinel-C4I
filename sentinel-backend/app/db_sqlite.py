import sqlite3
import os
import json
import hashlib
import shutil
import tempfile
from datetime import datetime
from typing import Optional

_DEFAULT_DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "sentinel.db")

def _resolve_db_path() -> str:
    parent = os.path.dirname(_DEFAULT_DB_PATH)
    target_writable = (
        os.access(_DEFAULT_DB_PATH, os.W_OK)
        if os.path.exists(_DEFAULT_DB_PATH)
        else os.access(parent, os.W_OK)
    )
    if target_writable:
        return _DEFAULT_DB_PATH
    tmp_db = os.path.join(tempfile.gettempdir(), "sentinel.db")
    if not os.path.exists(tmp_db) and os.path.exists(_DEFAULT_DB_PATH):
        try:
            shutil.copy2(_DEFAULT_DB_PATH, tmp_db)
        except Exception:
            pass
    return tmp_db

DB_PATH = _resolve_db_path()

def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def _ensure_columns(cursor, table_name: str, column_defs: dict):
    cursor.execute(f"PRAGMA table_info({table_name})")
    existing = {row["name"] for row in cursor.fetchall()}
    for col, ddl in column_defs.items():
        if col not in existing:
            cursor.execute(f"ALTER TABLE {table_name} ADD COLUMN {col} {ddl}")

def init_db():
    conn = get_connection()
    cursor = conn.cursor()

    # Cases Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS cases (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        age TEXT,
        lkp TEXT,
        lkp_lat REAL NOT NULL,
        lkp_lng REAL NOT NULL,
        last_seen_time TEXT,
        med TEXT,
        cloth TEXT,
        v_max_kmh REAL DEFAULT 5.0,
        mobility_profile TEXT DEFAULT 'STANDARD',
        status TEXT DEFAULT 'ACTIVE',
        img TEXT,
        cctns_fir TEXT DEFAULT 'PENDING_REGISTRATION',
        police_station TEXT DEFAULT 'Dadar Police Station, Zone-V, Mumbai',
        bns_section TEXT DEFAULT 'BNS Section 137(2) [Kidnapping of Minor]',
        created_at TEXT
    )
    """)

    # Tips Table (Extended for FP Triage, Confusion Matrix, and Indoor Hierarchy)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS tips (
        id TEXT PRIMARY KEY,
        case_id TEXT NOT NULL,
        source TEXT,
        reporter_type TEXT DEFAULT 'citizen',
        reporter_fingerprint TEXT,
        signal_type TEXT,
        sighting_time TEXT,
        lat REAL NOT NULL,
        lng REAL NOT NULL,
        message TEXT,
        base_score INTEGER DEFAULT 50,
        final_score INTEGER DEFAULT 0,
        tier TEXT DEFAULT 'REVIEW',
        triage_status TEXT DEFAULT 'NEEDS_CROSS_CHECK',
        initial_predicted_actionable INTEGER DEFAULT 0,
        ground_truth TEXT DEFAULT 'UNKNOWN',
        fp_risk_score REAL DEFAULT 0.0,
        credibility_score REAL DEFAULT 50.0,
        time_decay_weight REAL DEFAULT 1.0,
        fp_signals_json TEXT DEFAULT '{}',
        cross_check_json TEXT DEFAULT '{}',
        building_name TEXT,
        wing_block TEXT,
        floor_number INTEGER,
        unit_room TEXT,
        nearby_landmarks TEXT,
        exits_noted TEXT,
        indoor_precision TEXT DEFAULT 'OUTDOOR_LANDMARK',
        reason TEXT,
        cluster_id INTEGER DEFAULT -1,
        distance_km REAL DEFAULT 0.0,
        original_text TEXT,
        lang_detected TEXT DEFAULT 'en',
        sha256_hash TEXT,
        resolved_at TEXT,
        resolved_by TEXT,
        created_at TEXT,
        FOREIGN KEY (case_id) REFERENCES cases(id)
    )
    """)

    # Immutable Triage Status Audit Trail
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS tip_status_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tip_id TEXT NOT NULL,
        case_id TEXT NOT NULL,
        from_status TEXT,
        to_status TEXT NOT NULL,
        actor_type TEXT NOT NULL,
        actor_id TEXT,
        reason_code TEXT NOT NULL,
        details_json TEXT DEFAULT '{}',
        entry_hash TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """)

    # Triage & Cross-Check Configuration
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS triage_config (
        id TEXT PRIMARY KEY,
        actionable_threshold REAL DEFAULT 70.0,
        quarantine_fp_threshold REAL DEFAULT 60.0,
        require_distinct_corroboration INTEGER DEFAULT 1,
        cluster_eps_km REAL DEFAULT 0.6,
        cluster_time_window_mins REAL DEFAULT 45.0,
        decay_lambda_per_min REAL DEFAULT 0.015,
        use_calibrated_weights INTEGER DEFAULT 0,
        learned_weights_json TEXT,
        updated_at TEXT
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS operatives (
        op_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'officer',
        password_hash TEXT NOT NULL,
        is_active INTEGER DEFAULT 1,
        created_at TEXT,
        last_login_at TEXT
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS reporter_reputation (
        reporter_hash TEXT PRIMARY KEY,
        total_verified INTEGER DEFAULT 0,
        verified_true_count INTEGER DEFAULT 0,
        confirmed_false_count INTEGER DEFAULT 0,
        reputation_score REAL DEFAULT 50.0,
        updated_at TEXT
    )
    """)

    # Building Chokepoints Registry
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS building_chokepoints (
        id TEXT PRIMARY KEY,
        building_name TEXT NOT NULL,
        lat REAL,
        lng REAL,
        total_floors INTEGER DEFAULT 1,
        exits_json TEXT DEFAULT '[]',
        stairwells_json TEXT DEFAULT '[]',
        elevators_json TEXT DEFAULT '[]',
        corridor_avg_m REAL DEFAULT 25.0,
        created_at TEXT
    )
    """)

    # Volunteer Assignments Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS volunteer_assignments (
        id TEXT PRIMARY KEY,
        case_id TEXT NOT NULL,
        tip_id TEXT NOT NULL,
        unit_label TEXT NOT NULL,
        role_type TEXT NOT NULL,
        priority_rank INTEGER DEFAULT 1,
        target_building TEXT,
        target_wing TEXT,
        target_floor INTEGER,
        target_unit TEXT,
        exit_chokepoint TEXT,
        urgency_state TEXT NOT NULL,
        window_remaining_sec REAL,
        instructions TEXT NOT NULL,
        status TEXT DEFAULT 'DISPATCHED',
        assigned_at TEXT,
        completed_at TEXT
    )
    """)

    # Volunteer Roster Table (Live Field Units for SciPy Assignment Optimizer)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS volunteers (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        specialty TEXT DEFAULT 'Field Responder',
        lat REAL NOT NULL,
        lng REAL NOT NULL,
        current_floor INTEGER DEFAULT 0,
        speed_kmh REAL DEFAULT 12.0,
        status TEXT DEFAULT 'AVAILABLE',
        updated_at TEXT
    )
    """)

    # Building Blueprints Table (A* Corridor Graph & Analyzed Floorplans)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS building_blueprints (
        id TEXT PRIMARY KEY,
        building_name TEXT NOT NULL,
        floor_number INTEGER DEFAULT 0,
        width_m REAL DEFAULT 40.0,
        height_m REAL DEFAULT 24.0,
        blueprint_json TEXT NOT NULL,
        updated_at TEXT
    )
    """)

    conn.commit()

    # Dynamic Column Migration for existing databases
    _ensure_columns(cursor, "cases", {
        "cctns_fir": "TEXT DEFAULT 'PENDING_REGISTRATION'",
        "police_station": "TEXT DEFAULT 'Dadar Police Station, Zone-V, Mumbai'",
        "bns_section": "TEXT DEFAULT 'BNS Section 137(2) [Kidnapping of Minor]'",
        "mobility_profile": "TEXT DEFAULT 'STANDARD'",
        "ref_image_b64": "TEXT",
        "ref_face_embedding_json": "TEXT",
        "ref_face_embeddings_list_json": "TEXT"
    })
    _ensure_columns(cursor, "triage_config", {
        "use_calibrated_weights": "INTEGER DEFAULT 0",
        "learned_weights_json": "TEXT"
    })

    _ensure_columns(cursor, "tips", {
        "original_text": "TEXT",
        "lang_detected": "TEXT DEFAULT 'en'",
        "sha256_hash": "TEXT",
        "reporter_type": "TEXT DEFAULT 'citizen'",
        "reporter_fingerprint": "TEXT",
        "triage_status": "TEXT DEFAULT 'NEEDS_CROSS_CHECK'",
        "initial_predicted_actionable": "INTEGER DEFAULT 0",
        "ground_truth": "TEXT DEFAULT 'UNKNOWN'",
        "fp_risk_score": "REAL DEFAULT 0.0",
        "credibility_score": "REAL DEFAULT 50.0",
        "time_decay_weight": "REAL DEFAULT 1.0",
        "fp_signals_json": "TEXT DEFAULT '{}'",
        "cross_check_json": "TEXT DEFAULT '{}'",
        "cv_analysis_json": "TEXT DEFAULT '{}'",
        "image_dhash": "TEXT",
        "building_name": "TEXT",
        "wing_block": "TEXT",
        "floor_number": "INTEGER",
        "unit_room": "TEXT",
        "nearby_landmarks": "TEXT",
        "exits_noted": "TEXT",
        "indoor_precision": "TEXT DEFAULT 'OUTDOOR_LANDMARK'",
        "resolved_at": "TEXT",
        "resolved_by": "TEXT"
    })

    conn.commit()

    # Pre-seed default operatives (PBKDF2-SHA256 hashed) if empty
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute("SELECT COUNT(*) as cnt FROM operatives")
    if cursor.fetchone()["cnt"] == 0:
        try:
            from app.auth_security import hash_password
        except ImportError:
            from auth_security import hash_password
        default_ops = [
            ("ADMIN-MASTER", "Supreme Command Authority", "admin", os.environ.get("SEED_ADMIN_PASSWORD", "Sentinel-Alpha-2026")),
            ("CMD-01", "Senior Inspector Vikram", "commander", os.environ.get("SEED_CMD_PASSWORD", "sentinel-cmd-2026")),
            ("DSP-04", "Sub-Inspector Meera", "officer", os.environ.get("SEED_DSP_PASSWORD", "sentinel-dsp-2026")),
        ]
        for op_id, name, role, raw_pw in default_ops:
            cursor.execute("""
            INSERT INTO operatives (op_id, name, role, password_hash, is_active, created_at)
            VALUES (?, ?, ?, ?, 1, ?)
            """, (op_id, name, role, hash_password(raw_pw), now_str))

    # Pre-seed field volunteers if empty
    cursor.execute("SELECT COUNT(*) as cnt FROM volunteers")
    if cursor.fetchone()["cnt"] == 0:
        cursor.execute("""
        INSERT INTO volunteers (id, name, specialty, lat, lng, current_floor, speed_kmh, status, updated_at)
        VALUES
        ('VOL-01', 'Unit V-01 (Rohan K.)', 'Indoor Breach & Sweep', 19.0185, 72.8452, 0, 14.0, 'AVAILABLE', ?),
        ('VOL-02', 'Unit V-02 (Sneha P.)', 'Exit & Gate Containment', 19.0196, 72.8432, 0, 12.0, 'AVAILABLE', ?),
        ('VOL-03', 'Unit V-03 (Imran S.)', 'Stairwell / CCTV Recon', 19.0210, 72.8460, 0, 15.0, 'AVAILABLE', ?),
        ('VOL-04', 'Unit V-04 (Meera D.)', 'Transit & Perimeter Unit', 19.0592, 72.8380, 0, 18.0, 'AVAILABLE', ?)
        """, (now_str, now_str, now_str, now_str))
        conn.commit()

    # Ensure default triage config row exists
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute("""
    INSERT OR IGNORE INTO triage_config (
        id, actionable_threshold, quarantine_fp_threshold, require_distinct_corroboration,
        cluster_eps_km, cluster_time_window_mins, decay_lambda_per_min, updated_at
    ) VALUES ('DEFAULT', 70.0, 60.0, 1, 0.6, 45.0, 0.015, ?)
    """, (now_str,))
    conn.commit()

    # Pre-seed default operational cases if table is empty
    cursor.execute("SELECT COUNT(*) as cnt FROM cases")
    count = cursor.fetchone()["cnt"]
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    if count == 0:
        cursor.execute("""
        INSERT INTO cases (id, name, age, lkp, lkp_lat, lkp_lng, last_seen_time, med, cloth, v_max_kmh, status, img, cctns_fir, police_station, bns_section, created_at)
        VALUES 
        ('CASE-01', 'Arjun Mehta', '14', 'Dadar Railway Station, Mumbai', 19.0178, 72.8478, ?, 'Diabetic - Requires Insulin', 'Blue school uniform, navy backpack', 5.0, 'ACTIVE', 'https://ui-avatars.com/api/?name=Arjun+Mehta&background=1e3a8a&color=fff&size=256', 'CCTNS FIR-248/2026', 'Dadar Police Station, Zone-V, Mumbai', 'BNS Section 137(2) [Kidnapping of Minor]', ?),
        ('CASE-02', 'Raj Kondvilkar', '72', 'Bandra Terminus, Mumbai', 19.0596, 72.8295, ?, 'Dementia - Disoriented', 'White kurta, brown spectacles', 3.5, 'ACTIVE', 'https://ui-avatars.com/api/?name=Raj+Kondvilkar&background=374151&color=fff&size=256', 'CCTNS GD-089/2026', 'Bandra Police Station, Zone-IX, Mumbai', 'Missing Person Diary [Senior Citizen Disoriented]', ?)
        """, (now_str, now_str, now_str, now_str))
        conn.commit()
    else:
        # Update existing seed cases with Indian CCTNS identifiers if they are default
        cursor.execute("""
        UPDATE cases 
        SET cctns_fir = 'CCTNS FIR-248/2026',
            police_station = 'Dadar Police Station, Zone-V, Mumbai City',
            bns_section = 'BNS Section 137(2) [Kidnapping of Minor]'
        WHERE id = 'CASE-01' AND (cctns_fir = 'PENDING_REGISTRATION' OR cctns_fir IS NULL)
        """)
        cursor.execute("""
        UPDATE cases 
        SET cctns_fir = 'CCTNS GD-089/2026',
            police_station = 'Bandra Police Station, Zone-IX, Mumbai City',
            bns_section = 'Missing Person Diary [Senior Citizen Disoriented]'
        WHERE id = 'CASE-02' AND (cctns_fir = 'PENDING_REGISTRATION' OR cctns_fir IS NULL)
        """)
        conn.commit()

    conn.close()

# Database Helper Functions
def _hydrate_case_row(row_dict: dict) -> dict:
    raw = row_dict.get("ref_face_embedding_json")
    if isinstance(raw, str) and raw.strip():
        try:
            row_dict["ref_face_embedding"] = json.loads(raw)
        except Exception:
            row_dict["ref_face_embedding"] = None
    else:
        row_dict["ref_face_embedding"] = None
    raw_list = row_dict.get("ref_face_embeddings_list_json")
    if isinstance(raw_list, str) and raw_list.strip():
        try:
            row_dict["ref_face_embeddings_list"] = json.loads(raw_list)
        except Exception:
            row_dict["ref_face_embeddings_list"] = []
    else:
        row_dict["ref_face_embeddings_list"] = [row_dict["ref_face_embedding"]] if row_dict["ref_face_embedding"] else []
    row_dict["has_biometric_ref"] = bool(row_dict["ref_face_embedding"])
    return row_dict

def get_all_cases():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM cases ORDER BY created_at DESC")
    rows = [_hydrate_case_row(dict(row)) for row in cursor.fetchall()]
    conn.close()
    return rows

def get_case_by_id(case_id: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM cases WHERE id = ?", (case_id,))
    row = cursor.fetchone()
    conn.close()
    return _hydrate_case_row(dict(row)) if row else None

def create_case(case_data: dict):
    conn = get_connection()
    cursor = conn.cursor()
    rec = {
        **case_data,
        "ref_image_b64": case_data.get("ref_image_b64"),
        "ref_face_embedding_json": json.dumps(case_data["ref_face_embedding"]) if case_data.get("ref_face_embedding") else None,
    }
    cursor.execute("""
    INSERT INTO cases (id, name, age, lkp, lkp_lat, lkp_lng, last_seen_time, med, cloth, v_max_kmh, status, img, cctns_fir, police_station, bns_section, ref_image_b64, ref_face_embedding_json, created_at)
    VALUES (:id, :name, :age, :lkp, :lkp_lat, :lkp_lng, :last_seen_time, :med, :cloth, :v_max_kmh, :status, :img, :cctns_fir, :police_station, :bns_section, :ref_image_b64, :ref_face_embedding_json, :created_at)
    """, rec)
    conn.commit()
    conn.close()
    return case_data

def update_case_reference_photo(case_id: str, ref_image_b64: str, ref_face_embedding: list = None):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
    UPDATE cases
    SET ref_image_b64 = ?, ref_face_embedding_json = ?
    WHERE id = ?
    """, (ref_image_b64, json.dumps(ref_face_embedding) if ref_face_embedding else None, case_id))
    conn.commit()
    conn.close()
    return get_case_by_id(case_id)

def _hydrate_tip_row(row_dict: dict) -> dict:
    for json_col, target_col in [
        ("fp_signals_json", "fp_signals"),
        ("cross_check_json", "cross_check_summary"),
        ("cv_analysis_json", "cv_analysis"),
    ]:
        raw = row_dict.get(json_col)
        if isinstance(raw, str) and raw.strip():
            try:
                row_dict[target_col] = json.loads(raw)
            except Exception:
                row_dict[target_col] = {}
        else:
            row_dict[target_col] = {}
    row_dict["initial_predicted_actionable"] = bool(row_dict.get("initial_predicted_actionable"))
    return row_dict

def get_tips_by_case(case_id: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM tips WHERE case_id = ? ORDER BY created_at DESC", (case_id,))
    rows = [_hydrate_tip_row(dict(row)) for row in cursor.fetchall()]
    conn.close()
    return rows

def get_tip_by_id(tip_id: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM tips WHERE id = ?", (tip_id,))
    row = cursor.fetchone()
    conn.close()
    return _hydrate_tip_row(dict(row)) if row else None

def insert_tip(tip_data: dict):
    conn = get_connection()
    cursor = conn.cursor()
    record = {
        "id": tip_data["id"],
        "case_id": tip_data["case_id"],
        "source": tip_data.get("source"),
        "reporter_type": tip_data.get("reporter_type", "citizen"),
        "reporter_fingerprint": tip_data.get("reporter_fingerprint"),
        "signal_type": tip_data.get("signal_type"),
        "sighting_time": tip_data.get("sighting_time"),
        "lat": tip_data["lat"],
        "lng": tip_data["lng"],
        "message": tip_data.get("message", ""),
        "base_score": tip_data.get("base_score", 50),
        "final_score": tip_data.get("final_score", 0),
        "tier": tip_data.get("tier", "REVIEW"),
        "triage_status": tip_data.get("triage_status", "NEEDS_CROSS_CHECK"),
        "initial_predicted_actionable": 1 if tip_data.get("initial_predicted_actionable") else 0,
        "ground_truth": tip_data.get("ground_truth", "UNKNOWN"),
        "fp_risk_score": tip_data.get("fp_risk_score", 0.0),
        "credibility_score": tip_data.get("credibility_score", 50.0),
        "time_decay_weight": tip_data.get("time_decay_weight", 1.0),
        "fp_signals_json": json.dumps(tip_data.get("fp_signals", {})),
        "cross_check_json": json.dumps(tip_data.get("cross_check_summary", {})),
        "cv_analysis_json": json.dumps(tip_data.get("cv_analysis", {})),
        "image_dhash": tip_data.get("image_dhash"),
        "building_name": tip_data.get("building_name"),
        "wing_block": tip_data.get("wing_block"),
        "floor_number": tip_data.get("floor_number"),
        "unit_room": tip_data.get("unit_room"),
        "nearby_landmarks": tip_data.get("nearby_landmarks"),
        "exits_noted": tip_data.get("exits_noted"),
        "indoor_precision": tip_data.get("indoor_precision", "OUTDOOR_LANDMARK"),
        "reason": tip_data.get("reason", ""),
        "cluster_id": tip_data.get("cluster_id", -1),
        "distance_km": tip_data.get("distance_km", 0.0),
        "original_text": tip_data.get("original_text"),
        "lang_detected": tip_data.get("lang_detected", "en"),
        "sha256_hash": tip_data.get("sha256_hash"),
        "resolved_at": tip_data.get("resolved_at"),
        "resolved_by": tip_data.get("resolved_by"),
        "created_at": tip_data.get("created_at"),
    }
    cursor.execute("""
    INSERT INTO tips (
        id, case_id, source, reporter_type, reporter_fingerprint, signal_type, sighting_time,
        lat, lng, message, base_score, final_score, tier, triage_status,
        initial_predicted_actionable, ground_truth, fp_risk_score, credibility_score,
        time_decay_weight, fp_signals_json, cross_check_json, cv_analysis_json, image_dhash,
        building_name, wing_block, floor_number, unit_room, nearby_landmarks, exits_noted, indoor_precision,
        reason, cluster_id, distance_km, original_text, lang_detected, sha256_hash,
        resolved_at, resolved_by, created_at
    )
    VALUES (
        :id, :case_id, :source, :reporter_type, :reporter_fingerprint, :signal_type, :sighting_time,
        :lat, :lng, :message, :base_score, :final_score, :tier, :triage_status,
        :initial_predicted_actionable, :ground_truth, :fp_risk_score, :credibility_score,
        :time_decay_weight, :fp_signals_json, :cross_check_json, :cv_analysis_json, :image_dhash,
        :building_name, :wing_block, :floor_number, :unit_room, :nearby_landmarks, :exits_noted, :indoor_precision,
        :reason, :cluster_id, :distance_km, :original_text, :lang_detected, :sha256_hash,
        :resolved_at, :resolved_by, :created_at
    )
    """, record)
    conn.commit()
    conn.close()
    try:
        from app.db_pg import pg_upsert_tip
        pg_upsert_tip(tip_data)
    except Exception:
        pass
    return tip_data

def update_tip_clustering(
    tip_id: str,
    cluster_id: int,
    final_score: int,
    tier: str,
    triage_status: str = None,
    credibility_score: float = None,
    fp_risk_score: float = None,
    cross_check_summary: dict = None,
    reason: str = None
):
    conn = get_connection()
    cursor = conn.cursor()
    if triage_status is None:
        cursor.execute("""
        UPDATE tips SET cluster_id = ?, final_score = ?, tier = ? WHERE id = ?
        """, (cluster_id, final_score, tier, tip_id))
    else:
        cursor.execute("""
        UPDATE tips
        SET cluster_id = ?, final_score = ?, tier = ?, triage_status = ?,
            credibility_score = COALESCE(?, credibility_score),
            fp_risk_score = COALESCE(?, fp_risk_score),
            cross_check_json = COALESCE(?, cross_check_json),
            reason = COALESCE(?, reason)
        WHERE id = ?
        """, (
            cluster_id, final_score, tier, triage_status,
            credibility_score, fp_risk_score,
            json.dumps(cross_check_summary) if cross_check_summary is not None else None,
            reason, tip_id
        ))
    conn.commit()
    conn.close()

def log_tip_status_change(
    tip_id: str,
    case_id: str,
    from_status: str,
    to_status: str,
    actor_type: str,
    actor_id: str,
    reason_code: str,
    details: dict = None
):
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    details_str = json.dumps(details or {}, sort_keys=True)
    seed = f"{tip_id}|{case_id}|{from_status}|{to_status}|{actor_type}|{actor_id}|{reason_code}|{details_str}|{now_str}"
    entry_hash = hashlib.sha256(seed.encode("utf-8")).hexdigest()
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
    INSERT INTO tip_status_history (
        tip_id, case_id, from_status, to_status, actor_type, actor_id, reason_code, details_json, entry_hash, created_at
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (tip_id, case_id, from_status, to_status, actor_type, actor_id, reason_code, details_str, entry_hash, now_str))
    conn.commit()
    conn.close()
    return entry_hash

def get_tip_history(case_id: str, tip_id: str = None):
    conn = get_connection()
    cursor = conn.cursor()
    if tip_id:
        cursor.execute("SELECT * FROM tip_status_history WHERE case_id = ? AND tip_id = ? ORDER BY id DESC", (case_id, tip_id))
    else:
        cursor.execute("SELECT * FROM tip_status_history WHERE case_id = ? ORDER BY id DESC LIMIT 100", (case_id,))
    rows = []
    for row in cursor.fetchall():
        d = dict(row)
        try:
            d["details"] = json.loads(d.get("details_json") or "{}")
        except Exception:
            d["details"] = {}
        rows.append(d)
    conn.close()
    return rows

def update_tip_verification(tip_id: str, triage_status: str, tier: str, ground_truth: str, resolved_by: str, reason: str):
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
    UPDATE tips
    SET triage_status = ?, tier = ?, ground_truth = ?, resolved_at = ?, resolved_by = ?, reason = ?
    WHERE id = ?
    """, (triage_status, tier, ground_truth, now_str, resolved_by, reason, tip_id))
    conn.commit()
    conn.close()

def get_triage_config():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM triage_config WHERE id = 'DEFAULT'")
    row = cursor.fetchone()
    conn.close()
    if not row:
        return {
            "actionable_threshold": 70.0,
            "quarantine_fp_threshold": 60.0,
            "require_distinct_corroboration": True,
            "cluster_eps_km": 0.6,
            "cluster_time_window_mins": 45.0,
            "decay_lambda_per_min": 0.015,
            "use_calibrated_weights": False,
            "learned_weights": None
        }
    d = dict(row)
    d["require_distinct_corroboration"] = bool(d.get("require_distinct_corroboration"))
    d["use_calibrated_weights"] = bool(d.get("use_calibrated_weights", 0))
    raw_w = d.get("learned_weights_json")
    try:
        d["learned_weights"] = json.loads(raw_w) if raw_w else None
    except Exception:
        d["learned_weights"] = None
    return d

def update_triage_config(cfg: dict):
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    existing = get_triage_config()
    use_cal = 1 if cfg.get("use_calibrated_weights", existing.get("use_calibrated_weights", False)) else 0
    weights_obj = cfg.get("learned_weights", existing.get("learned_weights"))
    weights_json = json.dumps(weights_obj) if weights_obj is not None else existing.get("learned_weights_json")

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
    UPDATE triage_config
    SET actionable_threshold = ?,
        quarantine_fp_threshold = ?,
        require_distinct_corroboration = ?,
        cluster_eps_km = ?,
        cluster_time_window_mins = ?,
        decay_lambda_per_min = ?,
        use_calibrated_weights = ?,
        learned_weights_json = ?,
        updated_at = ?
    WHERE id = 'DEFAULT'
    """, (
        float(cfg.get("actionable_threshold", existing.get("actionable_threshold", 70.0))),
        float(cfg.get("quarantine_fp_threshold", existing.get("quarantine_fp_threshold", 60.0))),
        1 if cfg.get("require_distinct_corroboration", True) else 0,
        float(cfg.get("cluster_eps_km", existing.get("cluster_eps_km", 0.6))),
        float(cfg.get("cluster_time_window_mins", existing.get("cluster_time_window_mins", 45.0))),
        float(cfg.get("decay_lambda_per_min", existing.get("decay_lambda_per_min", 0.015))),
        use_cal,
        weights_json,
        now_str
    ))
    conn.commit()
    conn.close()
    return get_triage_config()

def replace_volunteer_assignments(tip_id: str, case_id: str, assignments: list):
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM volunteer_assignments WHERE tip_id = ?", (tip_id,))
    for idx, a in enumerate(assignments):
        aid = a.get("id") or f"ASN-{tip_id}-{idx+1}"
        cursor.execute("""
        INSERT INTO volunteer_assignments (
            id, case_id, tip_id, unit_label, role_type, priority_rank,
            target_building, target_wing, target_floor, target_unit,
            exit_chokepoint, urgency_state, window_remaining_sec, instructions, status, assigned_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            aid, case_id, tip_id, a["unit_label"], a["role_type"], a.get("priority_rank", idx + 1),
            a.get("target_building"), a.get("target_wing"), a.get("target_floor"), a.get("target_unit"),
            a.get("exit_chokepoint"), a.get("urgency_state", "LOCK_TARGET_NOW"),
            a.get("window_remaining_sec"), a["instructions"], a.get("status", "DISPATCHED"), now_str
        ))
    conn.commit()
    conn.close()

def get_volunteer_assignments(case_id: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM volunteer_assignments WHERE case_id = ? ORDER BY assigned_at DESC, priority_rank ASC", (case_id,))
    rows = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return rows

def update_assignment_status(assignment_id: str, status: str):
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_connection()
    cursor = conn.cursor()
    completed_at = now_str if status in ("CLEARED", "CONFIRMED_SIGHTING") else None
    cursor.execute("""
    UPDATE volunteer_assignments SET status = ?, completed_at = COALESCE(?, completed_at) WHERE id = ?
    """, (status, completed_at, assignment_id))
    conn.commit()
    conn.close()

def get_all_volunteers():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM volunteers ORDER BY id ASC")
    rows = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return rows

def upsert_volunteer(vol: dict):
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
    INSERT INTO volunteers (id, name, specialty, lat, lng, current_floor, speed_kmh, status, updated_at)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT(id) DO UPDATE SET
        name=excluded.name, specialty=excluded.specialty, lat=excluded.lat, lng=excluded.lng,
        current_floor=excluded.current_floor, speed_kmh=excluded.speed_kmh,
        status=excluded.status, updated_at=excluded.updated_at
    """, (
        vol["id"], vol["name"], vol.get("specialty", "Field Responder"),
        float(vol["lat"]), float(vol["lng"]), int(vol.get("current_floor", 0)),
        float(vol.get("speed_kmh", 12.0)), vol.get("status", "AVAILABLE"), now_str
    ))
    conn.commit()
    conn.close()
    try:
        from app.db_pg import pg_upsert_volunteer
        pg_upsert_volunteer(vol)
    except Exception:
        pass
    return get_all_volunteers()

def save_building_blueprint(building_name: str, floor_number: int, width_m: float, height_m: float, blueprint_data: dict):
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    key = f"{building_name.strip().lower()}::{int(floor_number)}"
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
    INSERT INTO building_blueprints (id, building_name, floor_number, width_m, height_m, blueprint_json, updated_at)
    VALUES (?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT(id) DO UPDATE SET
        width_m=excluded.width_m, height_m=excluded.height_m,
        blueprint_json=excluded.blueprint_json, updated_at=excluded.updated_at
    """, (key, building_name.strip(), int(floor_number), float(width_m), float(height_m), json.dumps(blueprint_data), now_str))
    conn.commit()
    conn.close()
    return blueprint_data

def get_building_blueprint(building_name: Optional[str], floor_number: Optional[int]):
    if not building_name:
        return None
    key = f"{building_name.strip().lower()}::{int(floor_number or 0)}"
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT blueprint_json FROM building_blueprints WHERE id = ?", (key,))
    row = cursor.fetchone()
    conn.close()
    if not row:
        return None
    try:
        return json.loads(row["blueprint_json"])
    except Exception:
        return None


def get_operative(op_id: str):
    if not op_id:
        return None
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM operatives WHERE UPPER(op_id) = UPPER(?) AND is_active = 1", (op_id.strip(),))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None

def update_operative_login(op_id: str):
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE operatives SET last_login_at = ? WHERE UPPER(op_id) = UPPER(?)", (now_str, op_id.strip()))
    conn.commit()
    conn.close()

def get_reporter_reputation(reporter_hash: Optional[str]) -> Optional[dict]:
    if not reporter_hash:
        return None
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM reporter_reputation WHERE reporter_hash = ?", (reporter_hash,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None

def update_reporter_reputation(reporter_hash: Optional[str], verified_true: bool) -> Optional[dict]:
    if not reporter_hash:
        return None
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    existing = get_reporter_reputation(reporter_hash) or {
        "total_verified": 0,
        "verified_true_count": 0,
        "confirmed_false_count": 0,
        "reputation_score": 50.0,
    }
    total = int(existing["total_verified"]) + 1
    t_cnt = int(existing["verified_true_count"]) + (1 if verified_true else 0)
    f_cnt = int(existing["confirmed_false_count"]) + (0 if verified_true else 1)
    # Bayesian-smoothed reputation centered at 50, ranging [10, 95]
    prior_t, prior_n = 2.0, 4.0
    rate = (t_cnt + prior_t) / (total + prior_n)
    rep_score = round(max(10.0, min(95.0, rate * 100.0)), 1)

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
    INSERT INTO reporter_reputation (reporter_hash, total_verified, verified_true_count, confirmed_false_count, reputation_score, updated_at)
    VALUES (?, ?, ?, ?, ?, ?)
    ON CONFLICT(reporter_hash) DO UPDATE SET
        total_verified = excluded.total_verified,
        verified_true_count = excluded.verified_true_count,
        confirmed_false_count = excluded.confirmed_false_count,
        reputation_score = excluded.reputation_score,
        updated_at = excluded.updated_at
    """, (reporter_hash, total, t_cnt, f_cnt, rep_score, now_str))
    conn.commit()
    conn.close()
    try:
        from app.db_pg import pg_upsert_reporter_reputation
        pg_upsert_reporter_reputation(reporter_hash, total, t_cnt, f_cnt, rep_score)
    except Exception:
        pass
    return {
        "reporter_hash": reporter_hash,
        "total_verified": total,
        "verified_true_count": t_cnt,
        "confirmed_false_count": f_cnt,
        "reputation_score": rep_score,
    }

def save_case_embeddings(case_id: str, avg_embedding: list, embeddings_list: list, latest_image_b64: Optional[str] = None):
    conn = get_connection()
    cursor = conn.cursor()
    if latest_image_b64 is not None:
        cursor.execute(
            "UPDATE cases SET ref_image_b64 = ?, ref_face_embedding_json = ?, ref_face_embeddings_list_json = ? WHERE id = ?",
            (latest_image_b64, json.dumps(avg_embedding), json.dumps(embeddings_list), case_id)
        )
    else:
        cursor.execute(
            "UPDATE cases SET ref_face_embedding_json = ?, ref_face_embeddings_list_json = ? WHERE id = ?",
            (json.dumps(avg_embedding), json.dumps(embeddings_list), case_id)
        )
    conn.commit()
    conn.close()


def upsert_pending_operative(op_id: str, name: str, role: str, password_hash: str):
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_connection()
    cursor = conn.cursor()
    # is_active: 0 = pending, 1 = approved, -1 = rejected
    cursor.execute("""
    INSERT INTO operatives (op_id, name, role, password_hash, is_active, created_at)
    VALUES (?, ?, ?, ?, 0, ?)
    ON CONFLICT(op_id) DO UPDATE SET
        name = excluded.name,
        role = excluded.role,
        password_hash = excluded.password_hash,
        is_active = 0
    """, (op_id.strip(), name.strip(), role.strip(), password_hash, now_str))
    conn.commit()
    conn.close()
    try:
        from app.db_pg import pg_upsert_operative
        pg_upsert_operative(op_id, name, role, password_hash, is_active=0)
    except Exception:
        pass

def get_operative_any_status(op_id: str):
    if not op_id:
        return None
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM operatives WHERE UPPER(op_id) = UPPER(?)", (op_id.strip(),))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None

def set_operative_status(op_id: str, is_active: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE operatives SET is_active = ? WHERE UPPER(op_id) = UPPER(?)", (int(is_active), op_id.strip()))
    conn.commit()
    conn.close()
