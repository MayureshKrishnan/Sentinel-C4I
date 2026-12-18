# FINAL MAJOR PROJECT REPORT (STAGE-II)

**TITLE OF THE PROJECT:**  
**SENTINEL: Closed-Loop AI Credibility Assessment, Indoor Escape Containment, and C4I Decision Support System for Missing Person Search Operations**

**Project Group (Department of Electronics and Computer Science):**
1. **Mayuresh Krishnan** (Roll No. `123A7031`)
2. **Kaustubh Deshmukh** (Roll No. `123A7012`)
3. **Atharva Mote** (Roll No. `123A7035`)

**Under the Guidance of:** Prof. Supriya Bobade  
**Institution:** SIES Graduate School of Technology (Autonomous), Affiliated to University of Mumbai, Nerul, Navi Mumbai - 400 706 (AY 2026-27)  
**Live Deployment:** `https://sentinel-c4i.vercel.app`

---

## ABSTRACT
In critical missing person operations during the first 24–48 hour Golden Window, control rooms receive high-volume crowdsourced tips dominated by false positives, impossible travel speeds, duplicate spam, and vernacular language reports. Furthermore, once a sighting pinpoints an apartment block, blind room-by-room searches fail to contain exits before the subject leaves. **SENTINEL V3.6** solves these challenges via an end-to-end C4I platform combining: (1) a 7-signal False-Positive Triage Engine + adaptive ST-DBSCAN + Tobler anisotropic kinematics; (2) live Confusion Matrix metrics, Bayesian reporter reputation, and persisted Logistic Regression calibration; (3) OpenCV YuNet+SFace 128-D multi-photo biometrics, GrabCut torso color matching, and dHash deduplication; (4) OpenCV distance-transform A\* blueprint routing, 2-point scale calibration, PuLP CBC MILP responder optimization, and live Mobile Responder GPS streaming; (5) Devanagari Marathi/Hindi/Hinglish NLP with RapidFuzz matching & relative time parsing; and (6) Section 63 BSA 2023 SHA-256 evidentiary certificates with CCTNS linkage. On a 40-tip adversarial benchmark, SENTINEL cuts False Positive Rate from **100.0%** to **5.6%** while achieving **93.8% precision** in **1.13 ms**.

---

## CHAPTER 1: INTRODUCTION
### 1.1 Need & Problem Context
Existing police/rescue pipelines rely on disconnected phone logs and unvetted text reports without velocity sanity checks, biometric comparison, vernacular Indic support, indoor exit containment, or statutory BSA Section 63 hash provenance.

### 1.2 Objectives Completed (100% by Dec 20, 2026)
1. **7-Signal False-Positive Triage & Audit Trail**: Separates `ACTIONABLE`, `NEEDS_CROSS_CHECK`, and `QUARANTINED` tips while recording immutable transition logs.
2. **Confusion Matrix & Closed-Loop Learning**: Computes TP/FP/TN/FN, Precision, Recall, FPR, Accuracy, FP-vs-FN threshold curves, reporter reputation, and Logistic Regression calibration.
3. **Indoor Containment & Anti-Escape Guidance**: Prioritizes exact Wing/Floor/Unit, tracks remaining movement window (`LOCK_TARGET_NOW` vs `LIKELY_IN_TRANSIT`), computes OpenCV A\* exit distances, and solves optimal responder assignments via PuLP CBC MILP.
4. **Full Neural Computer Vision**: YuNet face localization + SFace 128-D centroid cosine matching + perceptual dHash + GrabCut HSV clothing verification.
5. **Multi-Modal Kinematics & Vernacular NLP**: Coordinate-cached Open-Elevation Tobler polygons + 17 Mumbai rail nodes + 5 FASTag tolls + RapidFuzz Marathi/Hindi/Hinglish extraction.
6. **Production Security & Live Telemetry**: PBKDF2-SHA256 auth, HS256 JWT route protection, rate limiting, XSS sanitization, WebSocket+SSE live channels, and CI/CD automation.

---

## CHAPTER 2: LITERATURE SURVEY & RESEARCH GAPS

| Reference | Contribution | Key Limitation Solved by SENTINEL V3.6 |
| :--- | :--- | :--- |
| Goodchild & Glennon (2010) | Crowdsourced VGI Disaster Maps | No physics gating or spam suppression |
| Castillo et al. (2011) | Social Rumor Classification | Static model; no Confusion Matrix feedback loop |
| Chainey & Ratcliffe (2013) | Retrospective Crime Heatmaps | No real-time kinematic polygon decay |
| Shalev et al. (2014) | Missing Person Geo-Profiling | Ignores multi-storey indoor containment & rail corridors |
| NIST SP 800-207 (2020) | Zero Trust Principles | Operationalized via PBKDF2 + HS256 JWT + signed email links |

---

## CHAPTER 3: SYSTEM ARCHITECTURE & DATABASE DESIGN
- **Frontend (`sentinel-frontend/`)**: Asymmetric Command HUD (`dashboard.html`), Public Citizen Portal (`submit_tip.html`), Mobile Field GPS Terminal (`volunteer_mobile.html`), Officer Override Console (`officer_console.html`), Pipeline View (`pipeline.html`), Architecture View (`architecture.html`), and shared XSS/JWT module (`js/sentinel_common.js`).
- **Backend (`sentinel-backend/app/`)**: FastAPI (`main.py`), cryptographic auth & rate limiter (`auth_security.py`), SQLite operational persistence (`db_sqlite.py`), and PostgreSQL+PostGIS repository adapter (`db_pg.py`) synced with `database/schema.sql`.
- **Engine (`sentinel-engine/`)**: `spatial_math.py`, `ml_clustering.py`, `triage_fp.py`, `confusion_matrix.py`, `indoor_guidance.py`, `blueprint_analyzer.py`, `volunteer_optimizer.py`, `vision_cv.py`, and `indian_c4i.py`.

---

## CHAPTER 4: IMPLEMENTATION & SECURITY HARDENING
- **Database Tables**: `cases`, `tips`, `tip_status_history`, `triage_config`, `volunteers`, `volunteer_assignments`, `building_blueprints`, `operatives`, and `reporter_reputation`.
- **Security Controls**: Salted PBKDF2-SHA256 (`260,000` iterations), Bearer JWT `require_operative` guards on write/command routes, HMAC-signed email approvals, SlidingWindowRateLimiter (`45 req/min` inject, `15 req/min` login), env-restricted CORS, and `escapeHtml()` XSS sanitization.
- **Mobile Responder Workflow**: Responders open `/volunteer_mobile.html` to stream `navigator.geolocation` coordinates and update room sweeps (`ON_SITE`, `CLEARED`, `CONFIRMED_SIGHTING`) in real time.

---

## CHAPTER 5: TESTING, EMPIRICAL BENCHMARKS & DEPLOYMENT VERIFICATION

### 5.1 Test Cases Executed (`6/6` Passing in `1.341 s` + Live Production Checks)

| Test ID | Scope Verified | Result |
| :--- | :--- | :--- |
| TC-01 | Burst spam quarantine, impossible LKP rejection, 2-source DBSCAN promotion | **PASS** |
| TC-02 | Indoor anti-escape transition (`LOCK_TARGET_NOW` vs `LIKELY_IN_TRANSIT`) & adjacent units | **PASS** |
| TC-03 | Confusion Matrix math (TP/FP/TN/FN) & FP-vs-FN threshold trade-off sweep | **PASS** |
| TC-04 | Confirmed-anchor spatio-temporal conflict & legacy API backward compatibility | **PASS** |
| TC-05 | YuNet/SFace biometrics, dHash, OpenCV A\* blueprint, PuLP MILP, LogReg calibration | **PASS** |
| TC-06 | Unauthenticated `401`, forged JWT `401`, RapidFuzz NLP, GPS heartbeat, DEM cache, SSE | **PASS** |
| CI-E2E | GitHub Actions CI + Playwright headless Chromium E2E (`test_playwright_e2e.py`) | **CONFIGURED** |
| LIVE-PROD | Live Vercel check (`https://sentinel-c4i.vercel.app`) `401` guard + `200` routes | **PASS** |

### 5.2 Empirical Benchmark ($N=40$ Mixed Adversarial Workload)

| System | TP | FP | TN | FN | Precision | Recall | FPR | Accuracy |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Baseline Naive Gate ($\text{score} \ge 70$) | 4 | 18 | 0 | 18 | 18.2% | 18.2% | 100.0% | 10.0% |
| **SENTINEL V3.6** | **15** | **1** | **17** | **7** | **93.8%** | **68.2%** | **5.6%** | **80.0%** |

*Measured latencies:* Triage+DBSCAN **1.13 ms**, Tobler Isochrone **0.14 ms**, Transit Network **0.06 ms**, Indic NLP **1.75 ms**, OpenCV Blueprint A\* **24.57 ms**, PuLP MILP **24.46 ms**, Vision CV **36.17 ms**, BSA Sec-63 **0.48 ms**.

---

## CHAPTER 6: CONCLUSION & FUTURE SCOPE
All core features, false-positive defenses, indoor guidance optimization, security controls, automated tests, and cloud deployment are 100% complete ahead of the December 20, 2026 deadline. Future scope includes cross-floor 3D stairwell graph linking, transformer-based Indic NER, and provisioning managed Neon/Supabase `DATABASE_URL` in Vercel Storage for persistent cloud PostGIS clustering.

---

## REFERENCES
1. M. F. Goodchild & J. A. Glennon (2010), *Crowdsourcing Geographic Information for Disaster Response*, Int. J. Digital Earth.
2. C. Castillo et al. (2011), *Information Credibility on Twitter*, Proc. WWW.
3. S. Chainey & J. Ratcliffe (2013), *GIS and Crime Mapping*, Wiley.
4. W. Tobler (1993), *Non-Isotropic Geographic Modeling*, NCGIA Tech. Rep. 93-1.
5. K. Shalev et al. (2014), *Geographic Profiling in Missing Persons Investigations*, J. Investigative Psychol. Offender Profiling.
6. S. Rose et al. (2020), *Zero Trust Architecture*, NIST SP 800-207.
7. Ministry of Law and Justice, India (2023), *Bharatiya Sakshya Adhiniyam, Section 63*.
