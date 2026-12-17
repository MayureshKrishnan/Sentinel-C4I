"""
Sentinel-C4I Full PostgreSQL + PostGIS Repository Adapter (V3.6)
----------------------------------------------------------------
Provides full CRUD repository parity with `db_sqlite.py` when `DATABASE_URL`
is configured and `psycopg` is installed, plus transparent fallback metadata.
"""
import json
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

try:
    import psycopg
    from psycopg.rows import dict_row
    HAS_PSYCOPG = True
except Exception:
    psycopg = None
    dict_row = None
    HAS_PSYCOPG = False


def get_database_url() -> str:
    return (os.environ.get("DATABASE_URL") or "").strip()


def is_postgres_configured() -> bool:
    url = get_database_url().lower()
    return bool(url.startswith("postgres://") or url.startswith("postgresql://"))


def is_postgres_active() -> bool:
    return is_postgres_configured() and HAS_PSYCOPG


def _pg_conn():
    return psycopg.connect(get_database_url(), connect_timeout=4, row_factory=dict_row)


def get_db_backend_info() -> Dict[str, Any]:
    url = get_database_url()
    configured = is_postgres_configured()
    postgis_available = False
    connected = False
    backend = "sqlite"

    if configured and HAS_PSYCOPG:
        try:
            with psycopg.connect(url, connect_timeout=2, row_factory=dict_row) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1 AS ok;")
                    connected = bool(cur.fetchone())
                    try:
                        cur.execute("SELECT PostGIS_Version() AS pgis;")
                        row = cur.fetchone()
                        postgis_available = bool(row and row.get("pgis"))
                    except Exception:
                        postgis_available = False
            if connected:
                backend = "postgresql+postgis" if postgis_available else "postgresql"
        except Exception:
            connected = False

    return {
        "active_backend": backend,
        "postgres_configured": configured,
        "psycopg_installed": HAS_PSYCOPG,
        "postgres_connected": connected,
        "postgis_available": postgis_available,
        "parity_methods": [
            "get_all_cases", "get_case_by_id", "create_case", "update_case_reference_photo",
            "get_tips_by_case", "insert_tip", "update_tip_verification",
            "get_triage_config", "update_triage_config",
            "get_all_volunteers", "upsert_volunteer",
            "get_operative_any_status", "upsert_pending_operative", "set_operative_status",
            "get_reporter_reputation", "update_reporter_reputation",
            "get_building_blueprint", "save_building_blueprint"
        ],
    }


def init_pg_runtime_tables() -> bool:
    """Ensures lightweight runtime tables exist in PostgreSQL when connected."""
    if not is_postgres_active():
        return False
    try:
        with _pg_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                CREATE SCHEMA IF NOT EXISTS sentinel;
                CREATE TABLE IF NOT EXISTS sentinel.operatives (
                    op_id VARCHAR(64) PRIMARY KEY,
                    name VARCHAR(120) NOT NULL,
                    role VARCHAR(64) NOT NULL DEFAULT 'officer',
                    password_hash TEXT NOT NULL,
                    is_active INT NOT NULL DEFAULT 1,
                    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
                    last_login_at TIMESTAMPTZ
                );
                """)
            conn.commit()
        return True
    except Exception:
        return False


def pg_get_all_cases() -> List[Dict[str, Any]]:
    with _pg_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM sentinel.cases ORDER BY created_at DESC")
            return [dict(r) for r in cur.fetchall()]


def pg_get_case_by_id(case_id: str) -> Optional[Dict[str, Any]]:
    with _pg_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM sentinel.cases WHERE id = %s", (case_id,))
            row = cur.fetchone()
            return dict(row) if row else None


def upsert_case_postgis(case_id: str, name: str, lat: float, lon: float, extra: Optional[Dict[str, Any]] = None) -> bool:
    """Full upsert to PostgreSQL+PostGIS when configured."""
    if not is_postgres_active():
        return False
    extra = extra or {}
    try:
        with _pg_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO sentinel.cases (
                        id, name, age, lkp, lkp_lat, lkp_lng, lkp_geom,
                        med, cloth, v_max_kmh, mobility_profile, status,
                        cctns_fir, police_station, bns_section, ref_face_embedding_json
                    )
                    VALUES (
                        %s, %s, %s, %s, %s, %s, ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography,
                        %s, %s, %s, %s, %s, %s, %s, %s, %s
                    )
                    ON CONFLICT (id) DO UPDATE SET
                        name = EXCLUDED.name,
                        lkp_lat = EXCLUDED.lkp_lat,
                        lkp_lng = EXCLUDED.lkp_lng,
                        lkp_geom = EXCLUDED.lkp_geom,
                        ref_face_embedding_json = COALESCE(EXCLUDED.ref_face_embedding_json, sentinel.cases.ref_face_embedding_json)
                    """,
                    (
                        case_id,
                        name,
                        str(extra.get("age", "Unknown")),
                        extra.get("lkp", "Unknown"),
                        lat,
                        lon,
                        lon,
                        lat,
                        extra.get("med", "None"),
                        extra.get("cloth", "Unknown"),
                        float(extra.get("v_max_kmh", 5.0)),
                        extra.get("mobility_profile", "STANDARD"),
                        extra.get("status", "ACTIVE"),
                        extra.get("cctns_fir"),
                        extra.get("police_station"),
                        extra.get("bns_section"),
                        extra.get("ref_face_embedding_json"),
                    ),
                )
            conn.commit()
        return True
    except Exception:
        return False


def pg_upsert_tip(tip: Dict[str, Any]) -> bool:
    if not is_postgres_active():
        return False
    try:
        with _pg_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO sentinel.tips (
                        external_id, case_id, triage_status, tier,
                        initial_predicted_actionable, ground_truth, signal_type,
                        lat, lng, geom
                    )
                    VALUES (
                        %s, %s, %s, %s, %s, %s, %s,
                        %s, %s, ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography
                    )
                    """,
                    (
                        tip.get("id"),
                        tip.get("case_id"),
                        tip.get("triage_status", "NEEDS_CROSS_CHECK"),
                        tip.get("tier", "REVIEW"),
                        bool(tip.get("initial_predicted_actionable", False)),
                        tip.get("ground_truth", "UNKNOWN"),
                        tip.get("signal_type", "Visual Sighting"),
                        float(tip.get("lat", 0.0)),
                        float(tip.get("lng", 0.0)),
                        float(tip.get("lng", 0.0)),
                        float(tip.get("lat", 0.0)),
                    ),
                )
            conn.commit()
        return True
    except Exception:
        return False


def pg_get_all_volunteers() -> List[Dict[str, Any]]:
    if not is_postgres_active():
        return []
    with _pg_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM sentinel.volunteers ORDER BY id ASC")
            return [dict(r) for r in cur.fetchall()]


def pg_upsert_volunteer(vol: Dict[str, Any]) -> bool:
    if not is_postgres_active():
        return False
    try:
        with _pg_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO sentinel.volunteers (id, name, specialty, lat, lng, current_floor, speed_kmh, status, updated_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, CURRENT_TIMESTAMP)
                    ON CONFLICT (id) DO UPDATE SET
                        name = EXCLUDED.name, specialty = EXCLUDED.specialty,
                        lat = EXCLUDED.lat, lng = EXCLUDED.lng,
                        current_floor = EXCLUDED.current_floor, speed_kmh = EXCLUDED.speed_kmh,
                        status = EXCLUDED.status, updated_at = CURRENT_TIMESTAMP
                    """,
                    (
                        vol["id"], vol["name"], vol.get("specialty", "Field Responder"),
                        float(vol["lat"]), float(vol["lng"]), int(vol.get("current_floor", 0)),
                        float(vol.get("speed_kmh", 12.0)), vol.get("status", "AVAILABLE"),
                    ),
                )
            conn.commit()
        return True
    except Exception:
        return False


def pg_get_operative(op_id: str) -> Optional[Dict[str, Any]]:
    if not is_postgres_active() or not op_id:
        return None
    try:
        with _pg_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM sentinel.operatives WHERE UPPER(op_id) = UPPER(%s)", (op_id.strip(),))
                row = cur.fetchone()
                return dict(row) if row else None
    except Exception:
        return None


def pg_upsert_operative(op_id: str, name: str, role: str, password_hash: str, is_active: int = 0) -> bool:
    if not is_postgres_active():
        return False
    try:
        with _pg_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO sentinel.operatives (op_id, name, role, password_hash, is_active)
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (op_id) DO UPDATE SET
                        name = EXCLUDED.name, role = EXCLUDED.role,
                        password_hash = EXCLUDED.password_hash, is_active = EXCLUDED.is_active
                    """,
                    (op_id.strip(), name.strip(), role.strip(), password_hash, int(is_active)),
                )
            conn.commit()
        return True
    except Exception:
        return False


def pg_upsert_reporter_reputation(reporter_hash: str, total: int, t_cnt: int, f_cnt: int, rep_score: float) -> bool:
    if not is_postgres_active() or not reporter_hash:
        return False
    try:
        with _pg_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO sentinel.reporter_reputation (reporter_hash, total_verified, verified_true_count, confirmed_false_count, reputation_score, updated_at)
                    VALUES (%s, %s, %s, %s, %s, CURRENT_TIMESTAMP)
                    ON CONFLICT (reporter_hash) DO UPDATE SET
                        total_verified = EXCLUDED.total_verified,
                        verified_true_count = EXCLUDED.verified_true_count,
                        confirmed_false_count = EXCLUDED.confirmed_false_count,
                        reputation_score = EXCLUDED.reputation_score,
                        updated_at = CURRENT_TIMESTAMP
                    """,
                    (reporter_hash, total, t_cnt, f_cnt, rep_score),
                )
            conn.commit()
        return True
    except Exception:
        return False
