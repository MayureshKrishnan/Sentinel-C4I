"""
Sentinel-C4I Optional PostgreSQL + PostGIS Adapter (V3.5)
--------------------------------------------------------
Provides clean database backend inspection and optional PostGIS repository
operations when `DATABASE_URL` is configured in the environment.
Falls back gracefully to `db_sqlite` when `DATABASE_URL` is unset or psycopg
is unavailable in restricted environments.
"""
import os
from typing import Any, Dict, Optional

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
    }


def upsert_case_postgis(case_id: str, name: str, lat: float, lon: float, extra: Optional[Dict[str, Any]] = None) -> bool:
    """Best-effort mirror write to PostgreSQL+PostGIS when configured."""
    if not (is_postgres_configured() and HAS_PSYCOPG):
        return False
    extra = extra or {}
    try:
        with psycopg.connect(get_database_url(), connect_timeout=3) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO sentinel.cases (
                        id, name, age, lkp, lkp_lat, lkp_lng, lkp_geom,
                        mobility_profile, status, ref_face_embedding_json
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography, %s, %s, %s)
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
                        str(extra.get("age", "10")),
                        extra.get("lkp", "Unknown"),
                        lat,
                        lon,
                        lon,
                        lat,
                        extra.get("mobility_profile", "STANDARD"),
                        extra.get("status", "ACTIVE"),
                        extra.get("ref_face_embedding_json"),
                    ),
                )
            conn.commit()
        return True
    except Exception:
        return False
