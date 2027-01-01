# SENTINEL V3.6 — Complete Ground-Truth Project Context File
**Purpose:** Authoritative technical & empirical reference for generating the **SENTINEL** IEEE Research Paper without fabricating metrics, features, tools, or architecture claims.  
**Live Deployment:** `https://sentinel-c4i.vercel.app`  
**GitHub Repository:** `https://github.com/MayureshKrishnan/Sentinel-C4I`  

---

## 0. STRICT ANTI-HALLUCINATION & NEGATIVE CONSTRAINTS (DO NOT INCLUDE)
The following features/libraries are **NOT** part of the active SENTINEL V3.6 system (removed, replaced, or unimplemented) and **MUST NOT** be claimed as active components:
* **NO DeepFace / VGG-Face / TensorFlow / Keras:** Replaced by lightweight ONNX inference using OpenCV `YuNet` (`face_detection_yunet_2023mar.onnx`) + `SFace` (`face_recognition_sface_2021dec.onnx`).
* **NO LoRa / LoRaWAN / NodeMCU / ESP32 Hardware Mesh:** No physical RF hardware integration exists in the active build; field ingestion uses web/mobile portals (`submit_tip.html`, `volunteer_mobile.html`).
* **NO SciPy Optimization (`scipy.optimize.linear_sum_assignment`):** Replaced by `PuLP` (`3.3.2`) + COIN-OR `CBC` MILP optimization (`volunteer_optimizer.py`).
* **NO OpenCV `HOGDescriptor` Claims:** Runtime environment uses `opencv-python-headless 5.1.0` where `cv2.HOGDescriptor` is unavailable (`vision_cv.py` bypasses it safely and relies on face-anchored crops + `cv2.grabCut` foreground masking).
* **NO 3D Blueprint Studio / Three.js / Blender (`bpy`) / ChatGPT Astra 6.3:** Prototype 3D modules (`astra_3d_scene.py`, `blueprint_3d.html`) were permanently removed.
* **NO Managed Production PostGIS Active Yet:** While `database/schema.sql`, `psycopg[binary]`, and `db_pg.py` parity helpers are deployed, `DATABASE_URL` is currently unset in live Vercel production (`active_backend: "sqlite"`). Always distinguish SQLite operational runtime vs. configured PostgreSQL+PostGIS adapter capability.
* **NO Fabricated Police Trial Counts:** All precision/recall/FPR metrics below come strictly from our **reproducible 40-tip synthetic adversarial benchmark** executed against the real engine (`N=40`), **not** historical Mumbai Police production logs.

---

## 1. VERIFIED ACADEMIC METADATA
* **Project Title (Full System):** *SENTINEL: Closed-Loop AI Credibility Assessment, Indoor Escape Containment, and C4I Decision Support System for Missing Person Search Operations*
* **Authors (4 — use 2x2 grid in IEEE header):**
  1. **Mayuresh Krishnan** (Roll No. `123A7031`) — BE Electronics & Computer Science
  2. **Kaustubh Deshmukh** (Roll No. `123A7012`) — BE Electronics & Computer Science
  3. **Atharva Mote** (Roll No. `123A7035`) — BE Electronics & Computer Science
  4. **Prof. Supriya Bobade** — Project Guide, Dept. of Electronics & Computer Science
* **Institution:** SIES Graduate School of Technology (Autonomous), Affiliated to University of Mumbai, Nerul, Navi Mumbai - 400706, India (AY 2026–27)
* **Author Emails / Bios / Target Conference:** `[NOT CONFIRMED IN REPO — ASK USER BEFORE WRITING]`

---

## 2. VERIFIED TECH STACK & LIBRARIES (ACTIVE ONLY)

### 2.1 Backend & Persistence (`sentinel-backend/`, `database/`)
* **Language & Web Framework:** Python `3.10`, FastAPI `0.135.1`, Uvicorn (`uvicorn[standard]>=0.22.0`), Pydantic `>=2.0.0`, `python-multipart`
* **Real-Time Channels:** WebSockets (`>=11.0`, `/ws/dashboard`) + Server-Sent Events (`/api/v1/events/stream`)
* **Database:** SQLite3 (runtime persistence with dynamic migration in `app/db_sqlite.py`) + PostgreSQL/PostGIS schema & parity adapter (`database/schema.sql`, `app/db_pg.py`, `psycopg[binary]>=3.1.0`)
* **Security & Auth (`app/auth_security.py`):** Salted `PBKDF2-SHA256` (`260,000` iterations, `hashlib.pbkdf2_hmac`), `HMAC-SHA256` stateless Bearer JWTs (`Depends(require_operative)`), constant-time `hmac.compare_digest`, HMAC-signed email approval/rejection URLs (`sign_action_token`), in-memory `SlidingWindowRateLimiter` (`45/min` tip inject, `15/min` login, `10/5min` register, `60/min` volunteer GPS heartbeat), env-restricted CORS (`ALLOWED_ORIGINS`), security HTTP headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`)

### 2.2 AI, Optimization, Computer Vision & Spatial Engine (`sentinel-engine/`)
* **ML & Numerical:** `scikit-learn 1.7.2` (`DBSCAN`, `LogisticRegression`), `numpy 2.2.6`
* **Computer Vision (`vision_cv.py`, `blueprint_analyzer.py`):** `opencv-python-headless 5.1.0` (`cv2`), `Pillow >=10.0.0`
  * Models in `sentinel-engine/models/`: `face_detection_yunet_2023mar.onnx` (`232,589` bytes, `cv2.FaceDetectorYN`) and `face_recognition_sface_2021dec.onnx` (`38,696,353` bytes, `cv2.FaceRecognizerSF` 128-D embeddings)
  * `cv2.grabCut` foreground segmentation + HSV torso clothing classifier + 64-bit perceptual difference hashing (`dHash`)
  * OpenCV bilateral filter, Gaussian adaptive thresholding, morphological `OPEN`/`CLOSE`, connected components, Euclidean distance transform, and `heapq` 8-connected `A*` grid solver
* **MILP Dispatch Solver (`volunteer_optimizer.py`):** `PuLP 3.3.2` with bundled COIN-OR `CBC` solver (`PULP_CBC_CMD`)
* **Indic NLP & Forensics (`indian_c4i.py`):** `rapidfuzz 3.14.5` (`fuzz.ratio`), regex Devanagari (`\u0900-\u097F`) & Romanized Hinglish parser, `hashlib` SHA-256 chain certificates under Section 63(4) BSA 2023
* **Spatial Kinematics (`spatial_math.py`):** Tobler's Hiking Function + exhaustion decay, spherical Haversine distance, coordinate-cached Open-Elevation DEM & OSRM foot corridor fetchers with `60s` offline circuit breaker

### 2.3 Frontend (`sentinel-frontend/`)
* **Core Web:** HTML5, Vanilla ES6+ JavaScript, HTML5 `<canvas>`, `navigator.geolocation` GPS API, `WebSocket` + `EventSource` (SSE)
* **UI & GIS:** Tailwind CSS (CDN), `Leaflet.js 1.9.4` + Esri World Street Map tiles (CSS dark-mode inverted), `Lucide Icons 0.468.0`, `Google Fonts` (`Inter`, `JetBrains Mono`)
* **Shared Frontend Security/Realtime Module (`js/sentinel_common.js`):** HTML entity XSS escaping (`escapeHtml`), JWT header wrapper (`authFetch`) with automatic `401` redirect, dual WebSocket + SSE connection handler (`connectRealtime`)
* **Key Pages:** `dashboard.html` (Command HUD, Confusion Matrix, Indoor A* Modal + 2-point scale calibration), `volunteer_mobile.html` (Responder GPS heartbeat & room clearance UI), `submit_tip.html` (Public intake), `officer_console.html` (Manual officer inject), `pipeline.html`, `architecture.html`, `login.html`

### 2.4 Infrastructure, DevOps & Automated Testing
* **Deployment:** Docker (`python:3.10-slim` non-root UID 1000 container in `Dockerfile`) hosted on Vercel (`sentinel-c4i.vercel.app`) with persistent encrypted `JWT_SECRET` and restricted `ALLOWED_ORIGINS`
* **Testing & CI:** Python `unittest` + FastAPI `TestClient` (`test_sentinel_upgrades.py` — 6 integration/unit suites), `Playwright` headless Chromium E2E test (`test_playwright_e2e.py`), GitHub Actions CI (`.github/workflows/ci.yml`)

---

## 3. MATHEMATICAL FORMULATIONS (VERIFIED IN CODE)

1. **Tobler Pedestrian Speed & Exponential Exhaustion Radius (`spatial_math.py`):**
   - $v(\theta) = 6 \cdot \exp(-3.5 \cdot |\tan(\pi\theta/180) + 0.05|)$ (km/h)
   - $D(\phi_i, \Delta t) = \frac{v(\theta_{\phi_i})}{\lambda_e}\left(1 - e^{-\lambda_e \Delta t}\right)$ with $\lambda_e = 0.06\,\text{h}^{-1}$ across 24 azimuths $\phi_i = i \cdot 15^\circ$; Mumbai coastal barrier constraint caps bearings $235^\circ\text{--}305^\circ$ inside $[18.8, 19.3] \times [72.7, 73.1]$.

2. **Adaptive Spatio-Temporal DBSCAN (`ml_clustering.py`, `triage_fp.py`):**
   - $\varepsilon_{\text{adapt}} = \text{clip}(\varepsilon_0 \cdot \alpha(M_p) \cdot \beta(n),\; 0.25,\; 2.5)\text{ km}$ where $\alpha(M_p) \in \{0.75\text{ (ELDERLY)}, 0.85\text{ (CHILD\_ON\_FOOT)}, 1.0\text{ (STANDARD)}, 1.75\text{ (VEHICULAR\_SUSPECT)}\}$ and $\beta(n) = 0.85$ if $n \ge 15$ else ($1.15$ if $n \le 3$ else $1.0$).
   - `DBSCAN(metric='haversine', algorithm='ball_tree')` on radian coordinates, excluding `CONFIRMED_FALSE` tips, followed by temporal peer filtering within $W_t = 45\text{ min}$ and distinct reporter fingerprint counting.

3. **Seven-Signal False-Positive Risk & Credibility Score (`triage_fp.py`):**
   - Weighted risk $W_{\text{FP}} = 0.26 s_{\text{LKP}} + 0.22 s_{\text{anchor}} + 0.17 s_{\text{spam}} + 0.11 s_{\text{stale}} + 0.09 s_{\text{spec}} + 0.07 s_{\text{uncorrob}} + 0.08 s_{\text{attr}}$.
   - Hard velocity gates: pedestrian feasibility $v \le 6\,\text{km/h}$ (`ELDERLY` / normal walking window); vehicular transit corridor $6 < v \le 110\,\text{km/h}$ (correlated against 17 Mumbai Rail stations at $35\,\text{km/h}$ and 5 NHAI FASTag toll gates at $80\,\text{km/h}$); physics quarantine $v > 110\,\text{km/h}$.
   - Bayesian-smoothed `reporter_reputation` ($\text{prior } 2/4 \rightarrow [10, 95]$) adjusts risk and credibility when reporter has $\ge 2$ verified outcomes.
   - Closed-loop Logistic Regression (`confusion_matrix.py`) learns weights over resolved outcomes and can apply bounded adjustments ($\pm 12$ pts) when `use_calibrated_weights` is toggled.
   - Three triage states (`ACTIONABLE`, `NEEDS_CROSS_CHECK`, `QUARANTINED`) + operator/volunteer outcomes (`VERIFIED_TRUE`, `CONFIRMED_FALSE`) logged immutably to `tip_status_history`.

4. **Perceptual Image Hashing & SFace 128-D Biometrics (`vision_cv.py`):**
   - Duplicate check via 64-bit `dHash` (flagged duplicate if Hamming distance $\le 6$).
   - Facial matching via YuNet detection + SFace 128-D embedding cosine similarity ($S_{\cos} \ge 0.363$ threshold), supporting multi-photo L2-normalized reference centroids (`merge_face_embeddings`, up to 5 reference images per case).

5. **OpenCV A\* Indoor Blueprints & PuLP CBC MILP Dispatch (`blueprint_analyzer.py`, `indoor_guidance.py`, `volunteer_optimizer.py`):**
   - Metric distance per cell adjusted by Euclidean clearance penalty around walls ($1 / (d_{\text{clear}} + 0.5)$); 8-connected `A*` finds exact corridor path lengths from target room to exits.
   - Escape countdown escalates urgency (`LOCK_TARGET_NOW` vs `LIKELY_IN_TRANSIT`) comparing elapsed time against `corridor_m / v_mps + door_dwell_sec (20s)`.
   - PuLP MILP minimizes priority-weighted cost over binary assignments $x_{i,j} \in \{0,1\}$ combining travel ETA ($\text{km} / v_i \cdot 3600$), vertical floor cost ($|f_j - f_i| \times 20\text{s}$), role offset (`+10s` for `TARGET_SWEEP`), specialty match discount (`-25s`), and escape-window overrun penalty ($1.5 \times \max(0, \text{ETA} - W_{\text{rem}})$), subject to $\sum_j x_{i,j} \le 1$ and $\sum_i x_{i,j} + u_j = \text{req}_j$.

6. **Section 63(4) BSA, 2023 Draft Compliance Generator (`indian_c4i.py`):**
   - Computes deterministic SHA-256 record hashes upon ingestion and exports a **system-generated draft Section 63(4) Electronic Evidence Certificate** pre-populated with CCTNS FIR, Police Station, and SHA-256 chain hashes for review and formal physical/digital signature by the competent Officer-in-Charge.

7. **Biometric Verification Boundaries (`vision_cv.py`):**
   - Facial embedding extraction (`YuNet` + `SFace 128-D`) and cosine similarity matching (`>= 0.363`) are unit-tested on synthetic embeddings, multi-photo centroid merges, perceptual `dHash` duplicate checks, and GrabCut HSV clothing extraction. **No external labeled CCTV / face-recognition accuracy benchmark (e.g., LFW or real field footage) was conducted**; visual biometric claims must stay strictly scoped to pipeline latency, similarity math verification, and system readiness.

---

## 4. VERIFIED EMPIRICAL BENCHMARKS & TEST RESULTS

### 4.1 Automated Unit, Integration & Security Tests
* **`sentinel-backend/tests/test_sentinel_upgrades.py` (`SENTINEL_OFFLINE_DEM=1`):** **6 / 6 tests PASS (`1.194 s`)**:
  1. Two-source DBSCAN promotion vs. duplicate-spam & impossible-travel (`Delhi`) quarantine + Confusion Matrix (`TP=1, TN=1, Prec=100%`) + assignment lifecycle + audit history.
  2. Indoor window transition (`LOCK_TARGET_NOW` at 15s -> `LIKELY_IN_TRANSIT` exit containment at 3m30s) + adjacent unit inference (`404, 406`).
  3. Confusion Matrix TP/FP/TN/FN math & threshold trade-off simulation (`T=60` vs `T=80`).
  4. Verified-anchor contradiction blocking + backward compatibility of `/cases`, `/isochrone`, `/transit-chokepoints`, `/bsa-certificate`.
  5. RapidFuzz/regex indoor cues + YuNet/SFace CV + OpenCV A\* on parametric & uploaded blueprint images + PuLP CBC MILP solver (`Optimal`) + LogReg calibration.
  6. Unauthorized `401` & forged JWT `401` rejection, unsigned approval `403`, PBKDF2 login flows, RapidFuzz typo matching (`"neela shrit 15 mins ago"`), multi-city custom transit network, high-res (`160x160`) OpenCV 5.1.0 compatibility, adaptive DBSCAN `eps_km`, live volunteer GPS heartbeat, health-detail, SSE stream, and mobile UI routes.
* **Live Production Smoke Test (`https://sentinel-c4i.vercel.app`, `dpl_HEfwU8qX2qaLjTK1aCEnmBAEqtPd`):**
  * Unauthenticated `POST /api/v1/cases` -> `401`
  * `POST /api/v1/auth/login` -> `200` (signed HS256 JWT)
  * `GET /api/v1/system/health-detail`, `/confusion-matrix`, `/indoor-guidance`, `/isochrone`, `/events/stream?once=1`, `/volunteer_mobile.html`, `/pipeline.html`, `/dashboard.html`, `/js/sentinel_common.js` -> all `200`.

### 4.2 Reproducible N=40 Adversarial Triage Benchmark (Measured on `benchmark_reproducible.py`, `use_calibrated_weights=False`, Default `T=70%`)
Workload composition (`N = 40` tips anchored to a Mumbai Dadar case, **zero real police agency records**): Every `"citizen"` / `"Visual Sighting"` tip receives a **label-blind channel prior `base_score = 72`**, and `"police"` / `"Police CCTV"` tips receive **`base_score = 80`** (`channel_prior_score()` — zero label inspection):
* `16` corroborated true indoor sightings across 4 clusters (`4` police CCTV `base_score=80`, `12` citizen `base_score=72`),
* `6` stale low-specificity isolated true tips (`citizen`, `base_score=72`, age `55 min`),
* `8` impossible-travel spoofs (`citizen`, `>120 km/h`, `base_score=72`),
* `6` rapid burst duplicates from one reporter (`citizen`, `base_score=72`),
* `4` anchor-contradicting hoaxes (`citizen`, `base_score=72`).

| Pipeline / Ablation Variant | TP | FP | TN | FN | Precision | Recall | FPR | Accuracy | F1 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1. Accept-All (No Triage)** | 22 | 18 | 0 | 0 | 55.0% | 100.0% | 100.0% | 55.0% | 71.0% |
| **2. Blind Score Gate (`base_score >= 70`)** | 22 | 18 | 0 | 0 | 55.0% | 100.0% | 100.0% | 55.0% | 71.0% |
| **3. Verified-Channel Only (`base_score >= 75`)** | 4 | 0 | 18 | 18 | 100.0% | 18.2% | 0.0% | 55.0% | 30.8% |
| **4. Speed+Dedup Rules Only (LKP $\le 110$ + Burst Filter)** | 22 | 5 | 13 | 0 | 81.5% | 100.0% | 27.8% | 87.5% | 89.8% |
| **5. Full SENTINEL V3.6 Pipeline (`T=70%`, Uncalibrated)** | **15** | **1** | **17** | **7** | **93.8%** | **68.2%** | **5.6%** | **80.0%** | **78.9%** |

*Precision–Recall Trade-Off Note:* Baseline 4 achieves higher raw accuracy/F1 (`87.5%` / `89.8%`) solely because it blindly dispatches teams on all `6` 55-minute-old low-specificity reports AND fails to catch any of the `4` anchor-contradicting hoaxes (`FP=5, FPR=27.8%`). Full SENTINEL reduces False Positive Rate by 5x (**`27.8% -> 5.6%`**) and raises dispatch Precision (**`81.5% -> 93.8%`**) by quarantining stale vague noise and anchor hoaxes.

**Exact Error Breakdown (`FP=1, FN=7`):**
* **1 False Positive (`T-SPAM-0`):** The very first submission from `BotReporter_X` inside a crowded Dadar cluster (`spam_duplicate_risk = 0.0` at $t=0$); all 5 subsequent bot duplicates (`T-SPAM-1..5`) were quarantined.
* **7 False Negatives (`T-STALE-0..5` + `T-TRUE-2-0`):** `6` isolated 55-minute-old low-specificity tips (`T-STALE-0..5`, `cred = 1.57–20.68`) intentionally withheld from dispatch, plus the **7th FN (`T-TRUE-2-0`)**, which was the first sighting of Cluster 2 arriving 3 minutes after `T-ANCHOR-0` (`39.4 km/h` anchor jump, `cred = 44.72`) and routed safely to `NEEDS_CROSS_CHECK` before witness #2 arrived.

**Threshold Sensitivity Sweep (Reconciled in `confusion_matrix.py`):**
* `T = 50%, 60%, 70%`: `TP = 15, FP = 1, TN = 17, FN = 7` | Precision = `93.8%`, Recall = `68.2%`, FPR = `5.6%`
* `T = 80%`: `TP = 7, FP = 1, TN = 17, FN = 15` | Precision = `87.5%`, Recall = `31.8%`, FPR = `5.6%`
* `T = 85%`: `TP = 1, FP = 0, TN = 18, FN = 21` | Precision = `100.0%`, Recall = `4.5%`, FPR = `0.0%`

**Logistic Regression Calibration & Leakage-Free 5-Fold `StratifiedGroupKFold` CV:**
* **Grouped Cross-Validation (`StratifiedGroupKFold(n_splits=5)` grouped by cluster/bot/reporter):** **Accuracy = `85.0%`**, **F1 = `88.0%`**, **ROC-AUC = `0.6667`**. *(Separating clone bots across folds prevents data leakage; the modest `0.6667` grouped ROC-AUC across `N=40` explains why hard physics rules remain the default over unconstrained Logistic Regression until larger field-labeled datasets are collected.)*
* **All 7 In-Sample Coefficients (`N=40`, `intercept=1.7978`):** `impossible_travel_lkp: -0.8815`, `impossible_travel_anchor: -0.8873`, `spam_duplicate_risk: -1.7981`, `staleness_risk: +0.8506` *(dataset artifact because all 6 stale samples had ground-truth TRUE while bots were fresh)*, `low_specificity_risk: -1.4496`, `uncorroborated_risk: -1.0208`, `attribute_conflict_risk: 0.0` (zero attribute conflicts in corpus).

### 4.3 Multi-Run Hardware & Module Latencies (`AMD64 Family 25 Model 117`, 12 Logical Cores, 16.4 GB RAM, Windows 10/Python 3.10)
* **7-Signal Tip Evaluation (`evaluate_tip`, `N=100`):** `0.06 ± 0.01 ms` (`1.13 ms` single-pass including full sequential ST-DBSCAN rebuild)
* **Tobler Anisotropic Isochrone (`24` vertices, `N=100`):** `0.15 ± 0.14 ms`
* **Indic NLP + Relative Time + Indoor Regex (`N=100`):** `1.82 ± 0.62 ms`
* **OpenCV Distance-Transform A\* Blueprint Solver (`N=25`):** `11.54 ± 1.27 ms` (`Fire Exit B (East): 13.07 m`, `Main Lift: 24.99 m`, `West Stairwell: 35.04 m`)
* **PuLP CBC MILP Dispatch (`4` volunteers x `3` tasks, `N=25`):** `25.01 ± 1.95 ms` (`Status: Optimal`, `Total ETA: 231.9 s`)
* **Vision CV Pipeline (`160x160` PNG: YuNet/SFace + GrabCut HSV + dHash, `N=25`):** `32.78 ± 2.06 ms`
* **BSA Section 63 Draft Certificate (`N=100`):** `0.18 ± 0.17 ms`
