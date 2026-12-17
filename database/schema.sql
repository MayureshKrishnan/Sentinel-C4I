-- Sentinel V3 Database Schema (PostgreSQL + PostGIS) - Schema v4
-- Includes: False-Positive Triage, Confusion Matrix Verification, and Indoor Anti-Escape Guidance

CREATE EXTENSION IF NOT EXISTS postgis;

-- APP ROLE (Non-owner, NOLOGIN, no bypass RLS)
DO $$ BEGIN
    CREATE ROLE sentinel_app WITH NOLOGIN NOSUPERUSER NOBYPASSRLS;
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- LOGIN ROLE
DO $$ BEGIN
    CREATE ROLE sentinel_login WITH LOGIN PASSWORD 'CHANGE_ME' NOSUPERUSER NOBYPASSRLS;
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- Grant app role to login role
GRANT sentinel_app TO sentinel_login;

-- ISOLATED SCHEMA
CREATE SCHEMA IF NOT EXISTS sentinel;
GRANT USAGE ON SCHEMA sentinel TO sentinel_app;

-- -----------------------------------------------------------------------------
-- TABLES (Created inside 'sentinel' schema)
-- -----------------------------------------------------------------------------

CREATE TABLE sentinel.jurisdictions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(255) NOT NULL,
    level VARCHAR(50) NOT NULL CHECK (level IN ('state', 'district', 'station')),
    parent_id UUID REFERENCES sentinel.jurisdictions(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE sentinel.users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(50) NOT NULL CHECK (role IN ('reviewer', 'case_officer', 'supervisor', 'admin', 'auditor')),
    status VARCHAR(50) NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'suspended')),
    mfa_secret VARCHAR(255), 
    mfa_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    failed_logins INT NOT NULL DEFAULT 0,
    locked_until TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE sentinel.user_jurisdictions (
    user_id UUID REFERENCES sentinel.users(id) ON DELETE CASCADE,
    jurisdiction_id UUID REFERENCES sentinel.jurisdictions(id) ON DELETE CASCADE,
    PRIMARY KEY (user_id, jurisdiction_id)
);

CREATE TABLE sentinel.refresh_tokens (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES sentinel.users(id) ON DELETE CASCADE,
    family_id UUID NOT NULL,
    token_hash VARCHAR(255) UNIQUE NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ,
    replaced_by UUID,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE sentinel.cases (
    id VARCHAR(32) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    age VARCHAR(32) DEFAULT 'Unknown',
    lkp TEXT NOT NULL,
    lkp_lat DOUBLE PRECISION NOT NULL CHECK (lkp_lat >= -90 AND lkp_lat <= 90),
    lkp_lng DOUBLE PRECISION NOT NULL CHECK (lkp_lng >= -180 AND lkp_lng <= 180),
    lkp_geom GEOGRAPHY(POINT, 4326),
    last_seen_time TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    med TEXT,
    cloth TEXT,
    v_max_kmh DOUBLE PRECISION NOT NULL DEFAULT 5.0,
    mobility_profile VARCHAR(50) NOT NULL DEFAULT 'STANDARD',
    status VARCHAR(50) NOT NULL DEFAULT 'ACTIVE',
    jurisdiction_id UUID REFERENCES sentinel.jurisdictions(id) ON DELETE RESTRICT,
    cctns_fir VARCHAR(100),
    police_station VARCHAR(255),
    bns_section VARCHAR(255),
    ref_face_embedding_json TEXT,
    ref_face_embeddings_list_json TEXT,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE sentinel.triage_config (
    id VARCHAR(32) PRIMARY KEY DEFAULT 'DEFAULT',
    actionable_threshold NUMERIC(5,2) NOT NULL DEFAULT 70.0,
    quarantine_fp_threshold NUMERIC(5,2) NOT NULL DEFAULT 60.0,
    require_distinct_corroboration BOOLEAN NOT NULL DEFAULT TRUE,
    cluster_eps_km DOUBLE PRECISION NOT NULL DEFAULT 0.6,
    cluster_time_window_mins DOUBLE PRECISION NOT NULL DEFAULT 45.0,
    decay_lambda_per_min DOUBLE PRECISION NOT NULL DEFAULT 0.015,
    use_calibrated_weights BOOLEAN NOT NULL DEFAULT FALSE,
    learned_weights_json TEXT,
    updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE sentinel.tips (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    external_id VARCHAR(64),
    case_id VARCHAR(32) REFERENCES sentinel.cases(id) ON DELETE CASCADE,
    -- Legacy + Unified Triage Status
    status VARCHAR(50) NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'CONFIRMED', 'REJECTED', 'EXPIRED', 'ESCALATED')),
    triage_status VARCHAR(50) NOT NULL DEFAULT 'NEEDS_CROSS_CHECK' CHECK (
        triage_status IN ('ACTIONABLE', 'NEEDS_CROSS_CHECK', 'QUARANTINED', 'VERIFIED_TRUE', 'CONFIRMED_FALSE')
    ),
    tier VARCHAR(20) NOT NULL DEFAULT 'REVIEW' CHECK (tier IN ('HIGH', 'REVIEW', 'REJECTED')),
    initial_predicted_actionable BOOLEAN NOT NULL DEFAULT FALSE,
    ground_truth VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN' CHECK (ground_truth IN ('UNKNOWN', 'TRUE', 'FALSE')),
    version INT NOT NULL DEFAULT 1,
    signal_type VARCHAR(50) NOT NULL,
    is_simulated BOOLEAN NOT NULL DEFAULT FALSE,
    jurisdiction_id UUID REFERENCES sentinel.jurisdictions(id) ON DELETE RESTRICT,
    lat DOUBLE PRECISION CHECK (lat >= -90 AND lat <= 90),
    lng DOUBLE PRECISION CHECK (lng >= -180 AND lng <= 180),
    geom GEOGRAPHY(POINT, 4326),
    sighting_time TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    source VARCHAR(255),
    reporter_type VARCHAR(50) DEFAULT 'citizen',
    reporter_fingerprint VARCHAR(128),
    score INT CHECK (score >= 0 AND score <= 100),
    fp_risk_score NUMERIC(5,2) NOT NULL DEFAULT 0.0 CHECK (fp_risk_score >= 0 AND fp_risk_score <= 100),
    credibility_score NUMERIC(5,2) NOT NULL DEFAULT 50.0 CHECK (credibility_score >= 0 AND credibility_score <= 100),
    time_decay_weight NUMERIC(6,4) NOT NULL DEFAULT 1.0,
    cluster_id INT NOT NULL DEFAULT -1,
    distance_km DOUBLE PRECISION DEFAULT 0.0,
    fp_signals JSONB NOT NULL DEFAULT '{}'::jsonb,
    cross_check_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    -- Granular Indoor Hierarchy
    building_name VARCHAR(255),
    wing_block VARCHAR(100),
    floor_number INT,
    unit_room VARCHAR(100),
    nearby_landmarks TEXT,
    exits_noted TEXT,
    indoor_precision VARCHAR(40) NOT NULL DEFAULT 'OUTDOOR_LANDMARK' CHECK (
        indoor_precision IN ('EXACT_UNIT', 'FLOOR_ONLY', 'BUILDING_ONLY', 'OUTDOOR_LANDMARK')
    ),
    message TEXT,
    original_text TEXT,
    lang_detected VARCHAR(64) DEFAULT 'en',
    sha256_hash VARCHAR(64),
    resolved_at TIMESTAMPTZ,
    resolved_by UUID REFERENCES sentinel.users(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_tips_geom ON sentinel.tips USING GIST (geom);
CREATE INDEX idx_tips_case_time ON sentinel.tips (case_id, sighting_time DESC);
CREATE INDEX idx_tips_triage_status ON sentinel.tips (triage_status, ground_truth);

CREATE TABLE sentinel.tip_decisions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tip_id UUID REFERENCES sentinel.tips(id) ON DELETE RESTRICT,
    user_id UUID REFERENCES sentinel.users(id) ON DELETE RESTRICT,
    decision VARCHAR(50) NOT NULL CHECK (decision IN ('CONFIRMED', 'REJECTED', 'ESCALATED', 'VERIFIED_TRUE', 'CONFIRMED_FALSE', 'REOPENED')),
    reason_code VARCHAR(100) NOT NULL,
    note TEXT,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- Immutable Triage & Cross-Check Transition History (no tip is ever silently lost)
CREATE TABLE sentinel.tip_status_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tip_id UUID REFERENCES sentinel.tips(id) ON DELETE RESTRICT,
    from_status VARCHAR(50),
    to_status VARCHAR(50) NOT NULL,
    actor_type VARCHAR(30) NOT NULL CHECK (actor_type IN ('SYSTEM', 'OPERATOR', 'VOLUNTEER')),
    actor_id VARCHAR(128),
    reason_code VARCHAR(100) NOT NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    entry_hash VARCHAR(64) NOT NULL,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- Indoor Building & Chokepoint Registry for Anti-Escape Guidance
CREATE TABLE sentinel.building_chokepoints (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    building_name VARCHAR(255) NOT NULL,
    geom GEOGRAPHY(POINT, 4326),
    total_floors INT DEFAULT 1,
    exits_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    stairwells_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    elevators_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    corridor_avg_m DOUBLE PRECISION NOT NULL DEFAULT 25.0,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- Tactical Volunteer Assignments (Target-First + Exit Containment)
CREATE TABLE sentinel.volunteer_assignments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id VARCHAR(32) REFERENCES sentinel.cases(id) ON DELETE CASCADE,
    tip_id UUID REFERENCES sentinel.tips(id) ON DELETE CASCADE,
    unit_label VARCHAR(80) NOT NULL,
    role_type VARCHAR(40) NOT NULL CHECK (role_type IN ('TARGET_SWEEP', 'ADJACENT_SWEEP', 'EXIT_CONTAINMENT', 'PERIMETER_INTERCEPT')),
    priority_rank INT NOT NULL DEFAULT 1,
    target_building VARCHAR(255),
    target_wing VARCHAR(100),
    target_floor INT,
    target_unit VARCHAR(100),
    exit_chokepoint VARCHAR(255),
    urgency_state VARCHAR(40) NOT NULL,
    window_remaining_sec DOUBLE PRECISION,
    instructions TEXT NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'DISPATCHED' CHECK (status IN ('DISPATCHED', 'EN_ROUTE', 'ON_SITE', 'CLEARED', 'CONFIRMED_SIGHTING')),
    assigned_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMPTZ
);

-- Live Confusion Matrix View over Resolved Tips
CREATE OR REPLACE VIEW sentinel.v_confusion_matrix AS
WITH counts AS (
    SELECT
        case_id,
        COUNT(*) FILTER (WHERE initial_predicted_actionable = TRUE  AND ground_truth = 'TRUE')  AS tp,
        COUNT(*) FILTER (WHERE initial_predicted_actionable = TRUE  AND ground_truth = 'FALSE') AS fp,
        COUNT(*) FILTER (WHERE initial_predicted_actionable = FALSE AND ground_truth = 'FALSE') AS tn,
        COUNT(*) FILTER (WHERE initial_predicted_actionable = FALSE AND ground_truth = 'TRUE')  AS fn,
        COUNT(*) FILTER (WHERE ground_truth = 'UNKNOWN') AS pending_count
    FROM sentinel.tips
    GROUP BY case_id
)
SELECT
    case_id,
    tp, fp, tn, fn, pending_count,
    ROUND(COALESCE(tp::numeric / NULLIF(tp + fp, 0), 0), 4) AS precision_score,
    ROUND(COALESCE(tp::numeric / NULLIF(tp + fn, 0), 0), 4) AS recall_score,
    ROUND(COALESCE(fp::numeric / NULLIF(fp + tn, 0), 0), 4) AS false_positive_rate,
    ROUND(COALESCE((tp + tn)::numeric / NULLIF(tp + fp + tn + fn, 0), 0), 4) AS accuracy_score
FROM counts;

CREATE TABLE sentinel.idempotency_keys (
    key VARCHAR(255) PRIMARY KEY,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- AUDIT LOG (Append Only, Serialized Hash Chain)
CREATE TABLE sentinel.audit_log (
    seq_id BIGSERIAL PRIMARY KEY,
    id UUID UNIQUE DEFAULT gen_random_uuid(),
    entry_hash VARCHAR(64) NOT NULL,
    prev_hash VARCHAR(64) NOT NULL,
    user_id UUID,
    action VARCHAR(255) NOT NULL,
    details JSONB NOT NULL,
    model_version VARCHAR(50),
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- -----------------------------------------------------------------------------
-- ROW LEVEL SECURITY (RLS)
-- -----------------------------------------------------------------------------
ALTER TABLE sentinel.cases ENABLE ROW LEVEL SECURITY;
ALTER TABLE sentinel.triage_config ENABLE ROW LEVEL SECURITY;
ALTER TABLE sentinel.tip_status_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE sentinel.building_chokepoints ENABLE ROW LEVEL SECURITY;
ALTER TABLE sentinel.volunteer_assignments ENABLE ROW LEVEL SECURITY;
ALTER TABLE sentinel.jurisdictions ENABLE ROW LEVEL SECURITY;
ALTER TABLE sentinel.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE sentinel.user_jurisdictions ENABLE ROW LEVEL SECURITY;
ALTER TABLE sentinel.refresh_tokens ENABLE ROW LEVEL SECURITY;
ALTER TABLE sentinel.tips ENABLE ROW LEVEL SECURITY;
ALTER TABLE sentinel.tip_decisions ENABLE ROW LEVEL SECURITY;
ALTER TABLE sentinel.idempotency_keys ENABLE ROW LEVEL SECURITY;
ALTER TABLE sentinel.audit_log ENABLE ROW LEVEL SECURITY;

ALTER TABLE sentinel.cases FORCE ROW LEVEL SECURITY;
ALTER TABLE sentinel.triage_config FORCE ROW LEVEL SECURITY;
ALTER TABLE sentinel.tip_status_history FORCE ROW LEVEL SECURITY;
ALTER TABLE sentinel.building_chokepoints FORCE ROW LEVEL SECURITY;
ALTER TABLE sentinel.volunteer_assignments FORCE ROW LEVEL SECURITY;
ALTER TABLE sentinel.jurisdictions FORCE ROW LEVEL SECURITY;
ALTER TABLE sentinel.users FORCE ROW LEVEL SECURITY;
ALTER TABLE sentinel.user_jurisdictions FORCE ROW LEVEL SECURITY;
ALTER TABLE sentinel.refresh_tokens FORCE ROW LEVEL SECURITY;
ALTER TABLE sentinel.tips FORCE ROW LEVEL SECURITY;
ALTER TABLE sentinel.tip_decisions FORCE ROW LEVEL SECURITY;
ALTER TABLE sentinel.idempotency_keys FORCE ROW LEVEL SECURITY;
ALTER TABLE sentinel.audit_log FORCE ROW LEVEL SECURITY;

-- Explicit RLS Policies driven by transaction settings
CREATE POLICY select_jurisdictions ON sentinel.jurisdictions 
    FOR SELECT TO sentinel_app 
    USING (true); -- Usually public info within app context

CREATE POLICY select_users ON sentinel.users 
    FOR SELECT TO sentinel_app 
    USING (true);

CREATE POLICY own_jurisdictions ON sentinel.user_jurisdictions
    FOR SELECT TO sentinel_app
    USING (user_id = nullif(current_setting('app.user_id', true), '')::uuid);

CREATE POLICY select_tokens ON sentinel.refresh_tokens 
    FOR SELECT TO sentinel_app 
    USING (user_id = nullif(current_setting('app.user_id', true), '')::uuid);

CREATE POLICY insert_tokens ON sentinel.refresh_tokens 
    FOR INSERT TO sentinel_app 
    WITH CHECK (user_id = nullif(current_setting('app.user_id', true), '')::uuid);

CREATE POLICY update_tokens ON sentinel.refresh_tokens 
    FOR UPDATE TO sentinel_app 
    USING (user_id = nullif(current_setting('app.user_id', true), '')::uuid);

CREATE POLICY tip_jurisdiction ON sentinel.tips
    FOR SELECT TO sentinel_app
    USING (
        jurisdiction_id IN (
            SELECT jurisdiction_id FROM sentinel.user_jurisdictions 
            WHERE user_id = nullif(current_setting('app.user_id', true), '')::uuid
        )
    );

CREATE POLICY tip_decisions_access ON sentinel.tip_decisions 
    FOR SELECT TO sentinel_app 
    USING (
        user_id = nullif(current_setting('app.user_id', true), '')::uuid
    );

CREATE POLICY select_audit ON sentinel.audit_log FOR SELECT TO sentinel_app USING (true);
CREATE POLICY all_idempotency ON sentinel.idempotency_keys TO sentinel_app USING (true) WITH CHECK (true);
CREATE POLICY cases_access ON sentinel.cases TO sentinel_app USING (true) WITH CHECK (true);
CREATE POLICY triage_config_access ON sentinel.triage_config TO sentinel_app USING (true) WITH CHECK (true);
CREATE POLICY tip_history_access ON sentinel.tip_status_history TO sentinel_app USING (true) WITH CHECK (true);
CREATE POLICY chokepoints_access ON sentinel.building_chokepoints TO sentinel_app USING (true) WITH CHECK (true);
CREATE POLICY volunteer_assign_access ON sentinel.volunteer_assignments TO sentinel_app USING (true) WITH CHECK (true);

-- Grants
GRANT SELECT ON sentinel.jurisdictions TO sentinel_app;
GRANT SELECT, INSERT ON sentinel.users TO sentinel_app;
GRANT UPDATE (failed_logins, locked_until, mfa_enabled, mfa_secret, updated_at) ON sentinel.users TO sentinel_app;
GRANT SELECT ON sentinel.user_jurisdictions TO sentinel_app;
GRANT SELECT, INSERT, UPDATE ON sentinel.refresh_tokens TO sentinel_app;
GRANT SELECT, INSERT, UPDATE ON sentinel.cases TO sentinel_app;
GRANT SELECT, INSERT, UPDATE ON sentinel.triage_config TO sentinel_app;
GRANT SELECT, INSERT, UPDATE ON sentinel.tips TO sentinel_app;
GRANT SELECT, INSERT ON sentinel.tip_decisions TO sentinel_app;
GRANT SELECT, INSERT ON sentinel.tip_status_history TO sentinel_app;
GRANT SELECT, INSERT, UPDATE ON sentinel.building_chokepoints TO sentinel_app;
GRANT SELECT, INSERT, UPDATE ON sentinel.volunteer_assignments TO sentinel_app;
GRANT SELECT ON sentinel.v_confusion_matrix TO sentinel_app;
GRANT SELECT, INSERT ON sentinel.idempotency_keys TO sentinel_app;
GRANT SELECT ON sentinel.audit_log TO sentinel_app; 

-- -----------------------------------------------------------------------------
-- AUDIT LOG PROTECTIONS
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION sentinel.block_audit_modification()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'Audit log is append-only. Modification/Truncation is forbidden.';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_block_audit_update
BEFORE UPDATE OR DELETE OR TRUNCATE ON sentinel.audit_log
FOR EACH STATEMENT EXECUTE FUNCTION sentinel.block_audit_modification();

REVOKE TRUNCATE ON sentinel.audit_log FROM sentinel_app;

-- ADVISORY LOCK FUNCTION FOR AUDIT LOG SERIALIZATION
CREATE OR REPLACE FUNCTION sentinel.insert_audit_entry(
    p_action VARCHAR,
    p_details JSONB,
    p_model_version VARCHAR
) RETURNS UUID AS $$
DECLARE
    v_prev_hash VARCHAR(64);
    v_entry_hash VARCHAR(64);
    v_id UUID;
    v_seq_id BIGINT;
    v_lock_key CONSTANT BIGINT := 123456789;
    v_uid UUID;
    v_ts TIMESTAMPTZ;
BEGIN
    PERFORM pg_advisory_xact_lock(v_lock_key);
    
    v_uid := nullif(current_setting('app.user_id', true), '')::uuid;
    v_id := gen_random_uuid();
    v_ts := CURRENT_TIMESTAMP;

    SELECT entry_hash INTO v_prev_hash FROM sentinel.audit_log ORDER BY seq_id DESC LIMIT 1;
    IF v_prev_hash IS NULL THEN
        v_prev_hash := 'genesis';
    END IF;
    
    -- Insert first to get seq_id
    INSERT INTO sentinel.audit_log (id, user_id, action, details, model_version, prev_hash, entry_hash, created_at)
    VALUES (v_id, v_uid, p_action, COALESCE(p_details, '{}'::jsonb), p_model_version, v_prev_hash, 'temp_hash', v_ts)
    RETURNING seq_id INTO v_seq_id;
    
    -- Calculate new hash covering all fields, delimited
    v_entry_hash := encode(sha256(convert_to(concat_ws('|', 
        v_prev_hash, 
        v_seq_id::text, 
        v_id::text,
        COALESCE(v_uid::text, ''), 
        p_action, 
        COALESCE(p_model_version, ''), 
        (SELECT COALESCE(jsonb_object_agg(key, value ORDER BY key), '{}'::jsonb) FROM jsonb_each(COALESCE(p_details, '{}'::jsonb)))::text,
        v_ts::text
    ), 'UTF8')), 'hex');
    
    -- Update with actual hash
    UPDATE sentinel.audit_log SET entry_hash = v_entry_hash WHERE seq_id = v_seq_id;
    
    RETURN v_id;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER SET search_path = sentinel, pg_temp;

REVOKE ALL ON FUNCTION sentinel.insert_audit_entry(varchar, jsonb, varchar) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION sentinel.insert_audit_entry TO sentinel_app;

-- -----------------------------------------------------------------------------
-- V3.5 FIELD RESPONDERS, BLUEPRINTS & REPORTER REPUTATION TABLES
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sentinel.volunteers (
    id VARCHAR(64) PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    specialty VARCHAR(120) DEFAULT 'Field Responder',
    lat DOUBLE PRECISION NOT NULL CHECK (lat >= -90 AND lat <= 90),
    lng DOUBLE PRECISION NOT NULL CHECK (lng >= -180 AND lng <= 180),
    current_floor INT DEFAULT 0,
    speed_kmh DOUBLE PRECISION DEFAULT 12.0,
    status VARCHAR(32) NOT NULL DEFAULT 'AVAILABLE',
    updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS sentinel.building_blueprints (
    id VARCHAR(160) PRIMARY KEY,
    building_name VARCHAR(120) NOT NULL,
    floor_number INT DEFAULT 0,
    width_m DOUBLE PRECISION DEFAULT 40.0,
    height_m DOUBLE PRECISION DEFAULT 24.0,
    blueprint_json JSONB NOT NULL,
    updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS sentinel.reporter_reputation (
    reporter_hash VARCHAR(64) PRIMARY KEY,
    total_verified INT NOT NULL DEFAULT 0,
    verified_true_count INT NOT NULL DEFAULT 0,
    confirmed_false_count INT NOT NULL DEFAULT 0,
    reputation_score NUMERIC(5,2) NOT NULL DEFAULT 50.0,
    updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS sentinel.operatives (
    op_id VARCHAR(64) PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    role VARCHAR(64) NOT NULL DEFAULT 'officer',
    password_hash TEXT NOT NULL,
    is_active INT NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    last_login_at TIMESTAMPTZ
);

GRANT SELECT, INSERT, UPDATE ON sentinel.volunteers TO sentinel_app;
GRANT SELECT, INSERT, UPDATE ON sentinel.building_blueprints TO sentinel_app;
GRANT SELECT, INSERT, UPDATE ON sentinel.reporter_reputation TO sentinel_app;
GRANT SELECT, INSERT, UPDATE ON sentinel.operatives TO sentinel_app;
