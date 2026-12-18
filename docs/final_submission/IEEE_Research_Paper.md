# SENTINEL: A Closed-Loop False-Positive Resilient C4I Framework with Spatio-Temporal Triage, Indoor A* Guidance, and Evidentiary Forensics for Missing Person Response

**Authors:** Mayuresh Krishnan¹, Kaustubh Deshmukh², Atharva Mote³, Prof. Supriya Bobade⁴  
**Affiliation:** Department of Electronics and Computer Science, SIES Graduate School of Technology (Autonomous), University of Mumbai, Nerul, Navi Mumbai 400706, India

---

## Abstract
Emergency missing person search operations depend heavily on crowdsourced civilian tips during the critical Golden Window, yet police control rooms are routinely degraded by false-positive noise, uncorroborated rumors, impossible geographic claims, repetitive spam bursts, and vernacular language barriers. Once a high-probability sighting occurs inside a multi-storey complex, unguided floor-by-floor sweeps further allow the subject to escape before containment. We present **SENTINEL**, a full-stack Command, Control, Communications, Computers, and Intelligence (C4I) platform integrating: (1) a seven-signal False-Positive Triage Engine coupled with adaptive spatio-temporal DBSCAN clustering and Tobler anisotropic kinematic gating; (2) a live Confusion Matrix tracker with Bayesian reporter reputation feedback and Logistic Regression threshold calibration; (3) an OpenCV distance-transform A\* blueprint pathfinder paired with a PuLP CBC Mixed-Integer Linear Programming (MILP) volunteer-task optimizer and live mobile GPS responder telemetry; (4) YuNet and SFace 128-D neural biometrics alongside perceptual dHash deduplication and GrabCut torso clothing matching; and (5) vernacular Devanagari Marathi, Hindi, and Romanized Hinglish NLP with Section 63 Bharatiya Sakshya Adhiniyam (BSA), 2023 SHA-256 evidentiary certificates. Empirical evaluation over a 40-tip adversarial benchmark demonstrates a reduction in False Positive Rate from **100.0%** (naive score gating) to **5.6%** while achieving **93.8% precision** at **1.13 ms** mean triage latency and optimal **24.46 ms** MILP responder allocation.

**Keywords:** Missing Person Response, False-Positive Triage, Confusion Matrix Calibration, Spatio-Temporal DBSCAN, Tobler Isochrone, Indoor A\* Pathfinding, MILP Dispatch, Biometric Verification, Bharatiya Sakshya Adhiniyam Section 63.

---

## 1. Introduction
During missing person and disaster search-and-rescue (SAR) operations, the first 24–48 hours form the critical Golden Window. Unvetted civilian tips suffer from panic bias, spoofing, stale recollections, and duplicate spam. Furthermore, dense urban hubs like the Mumbai Metropolitan Region introduce high-speed rail/highway exits and vernacular Marathi/Hindi/Hinglish reports, while multi-storey apartment sightings fail when responders sweep blindly without floor/exit containment guidance. Finally, digital trails risk inadmissibility in Indian courts unless certified under **Section 63 of the Bharatiya Sakshya Adhiniyam (BSA), 2023**. SENTINEL V3.6 addresses all four gaps in a unified deployed architecture (`https://sentinel-c4i.vercel.app`).

---

## 2. Literature Comparison

| Study / System | Primary Mechanism | FP Triage & Calibration | Indoor Guidance & Legal |
| :--- | :--- | :--- | :--- |
| Goodchild & Glennon (2010) | Crowdsourced VGI Web GIS | Manual operator triage | None |
| Castillo et al. (2011) | Social Text Credibility Features | Static supervised classifier | None |
| Chainey & Ratcliffe (2013) | Retrospective Crime GIS Mapping | None | None |
| Shalev et al. (2014) | Missing Person Geo-Profiling | Isotropic circles | None |
| **SENTINEL V3.6 (Proposed)** | **7-Signal Physics + Adaptive DBSCAN + ONNX CV** | **Live Confusion Matrix + LogReg Calibration** | **OpenCV A\* + PuLP MILP + BSA Sec-63** |

---

## 3. System Architecture & Mathematical Models

### 3.1 Anisotropic Tobler Kinematics
Pedestrian walking speed $v(\theta)$ over terrain slope $\theta$ (degrees) uses Tobler's Hiking Function with exhaustion decay $\lambda_e = 0.06\text{ h}^{-1}$:
$$v(\theta) = 6 \cdot e^{-3.5|\tan(\pi\theta/180) + 0.05|}, \qquad D(\phi_i, \Delta t) = \frac{v(\theta_{\phi_i})}{\lambda_e}(1 - e^{-\lambda_e\Delta t})$$
Slopes are fetched via coordinate-cached Open-Elevation DEM sampling with a 60s offline circuit breaker. Speeds above $6\text{ km/h}$ trigger correlation with 17 Mumbai Suburban Railway stations and 5 NHAI FASTag toll plazas; speeds $>110\text{ km/h}$ are rejected by the hard physics gate.

### 3.2 Seven-Signal False-Positive Engine & Adaptive DBSCAN
Cluster radius adapts by subject mobility profile $M_p$ and cluster density $n$:
$$\varepsilon_{\text{adapt}} = \text{clip}(\varepsilon_0 \cdot \alpha(M_p) \cdot \beta(n),\; 0.25,\; 2.5)\text{ km}$$
False-positive risk combines seven weighted signals ($s_1$ LKP impossibility $0.26$, $s_2$ anchor contradiction $0.22$, $s_3$ burst/Jaccard spam $0.17$, $s_4$ staleness $0.11$, $s_5$ low specificity $0.09$, $s_6$ dossier conflict $0.08$, $s_7$ lack of corroboration $0.07$) plus Bayesian-smoothed reporter reputation offset $\Delta_{\text{rep}}$. Tips resolve into `ACTIONABLE`, `NEEDS_CROSS_CHECK`, or `QUARANTINED`.

### 3.3 Biometric CV, Vernacular NLP, Indoor A* & PuLP MILP
- **Vision CV:** 64-bit `dHash` deduplication ($\le 6$ bits), YuNet face detection, SFace 128-D multi-photo centroid cosine matching, and GrabCut foreground-segmented HSV torso color extraction.
- **Indic NLP:** Extracts Devanagari Marathi, Hindi, and Hinglish landmarks/attire, relative timestamps (`"10 mins ago"`), indoor room/floor/wing cues, and RapidFuzz typo-tolerant matches.
- **Indoor Escape Containment:** OpenCV distance-transform A\* computes wall-buffered exit distances; PuLP COIN-OR CBC MILP assigns $U$ responders across target room sweeps (`TARGET_SWEEP`) and nearest exit chokepoints (`EXIT_CONTAINMENT`), transitioning urgency from `LOCK_TARGET_NOW` to `LIKELY_IN_TRANSIT`.

---

## 4. Empirical Results ($N=40$ Benchmark)

### 4.1 Confusion Matrix vs. Naive Thresholding
Evaluated across 40 mixed sightings (16 corroborated true indoor tips, 6 stale low-specificity tips, 8 impossible-travel spoofs, 6 rapid bot duplicates, and 4 anchor conflicts):

| Method | TP | FP | TN | FN | Precision | Recall | FPR | Accuracy |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Naive Threshold ($\text{score} \ge 70$) | 4 | 18 | 0 | 18 | 18.2% | 18.2% | 100.0% | 10.0% |
| **SENTINEL V3.6 Engine** | **15** | **1** | **17** | **7** | **93.8%** | **68.2%** | **5.6%** | **80.0%** |

*LogReg calibration converged across all 40 resolved samples (`mean_true_prob = 74.6%`, `mean_false_prob = 25.4%`), penalizing `spam_duplicate_risk` ($-1.798$), `low_specificity_risk` ($-1.450$), `uncorroborated_risk` ($-1.021$), and impossible travel ($-0.887, -0.882$).*

### 4.2 Threshold Sensitivity Sweep

| Actionable Threshold | FP | FN | Precision | Recall | FPR |
| :--- | :---: | :---: | :---: | :---: | :---: |
| $T = 50\%\text{--}70\%$ | 3 | 7 | 83.3% | 68.2% | 16.7% |
| $T = 80\%$ | 1 | 15 | 87.5% | 31.8% | 5.6% |
| $T = 85\%$ | 0 | 21 | 100.0% | 4.5% | 0.0% |

### 4.3 Measured Latency Profile

| Module | Workload Description | Latency (ms) |
| :--- | :--- | :---: |
| Triage + Adaptive DBSCAN | 7-signal scoring + ST-DBSCAN clustering | **1.13** |
| Tobler Anisotropic Isochrone | 24-vertex polygon computation | **0.14** |
| Mumbai Rail + FASTag Chokepoints | 17 rail stations + 5 FASTag plazas | **0.06** |
| Indic NLP + Relative Time | Devanagari/Hinglish + indoor entity extract | **1.75** |
| OpenCV Distance-Transform A\* | 40m x 24m floorplan, 3 exits (`13.07 m` min) | **24.57** |
| PuLP CBC MILP Optimizer | 4 responders x 3 indoor tasks (`231.9 s` ETA) | **24.46** |
| Vision CV Pipeline | YuNet/SFace + GrabCut HSV + dHash | **36.17** |
| BSA Sec-63 Certificate | SHA-256 chain verification certificate | **0.48** |

---

## 5. Conclusion
SENTINEL V3.6 eliminates false-positive dispatcher overload (cutting FPR from 100.0% to 5.6%) while unifying spatial kinematics, neural biometrics, indoor exit containment, and Section 63 BSA evidentiary compliance in an operational C4I platform verified across automated tests and live cloud deployment.
