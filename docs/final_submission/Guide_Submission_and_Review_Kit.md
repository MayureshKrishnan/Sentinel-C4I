# SENTINEL V3.6 — Project Guide Submission & Review Readiness Kit
**Deadline Target:** 20th December 2026 (100% Implementation + Paper + Report)  
**Next Major Review:** 2nd Week of January 2027  
**Project Guide:** Prof. Supriya Bobade (Department of ECS, SIES GST)  
**Team:** Mayuresh Krishnan (`123A7031`), Kaustubh Deshmukh (`123A7012`), Atharva Mote (`123A7035`)

---

## 1. Ready-to-Send Email / Message to Prof. Supriya Bobade (Due before Dec 20)

**Subject:** Major Project Review & Research Paper Draft Submission — SENTINEL (BE ECS Group: Mayuresh, Kaustubh, Atharva)

> Respected Prof. Supriya Bobade Ma'am,  
>  
> In accordance with the department instructions for the 20th December 2026 milestone, we are pleased to share that **100% of our Major Project software implementation, security hardening, automated testing, and cloud deployment for SENTINEL V3.6** is completed and live at:  
> - **Live Web Platform:** https://sentinel-c4i.vercel.app  
> - **GitHub Repository (with CI tests):** https://github.com/MayureshKrishnan/Sentinel-C4I  
>  
> Along with this email, we are submitting:  
> 1. **IEEE Research Paper Draft** (`IEEE_Research_Paper.tex` / `.md` — ready for Overleaf IEEE PDF review and corrections), featuring our 7-signal false-positive triage, Confusion Matrix Logistic Regression calibration, OpenCV YuNet+SFace biometrics, OpenCV A\* indoor containment, PuLP MILP responder optimization, and our measured N=40 benchmark reducing False Positive Rate from **100.0% to 5.6%** (`93.8%` precision, `1.13 ms` triage latency).  
> 2. **Final Major Project Report Draft** (`Final_Major_Project_Report.tex` / `.md` — updated with all implemented modules, schema, test cases, and benchmark tables).  
> 3. **Academic Poster Draft** (`Academic_Poster.html`, exportable to A3/A1 PDF).  
>  
> Kindly review our research paper draft and let us know any corrections or target conference/journal venues you recommend for publication before the January 2027 review. We will bring our updated logbook for signature during our next follow-up slot.  
>  
> Warm regards,  
> Mayuresh Krishnan (`123A7031`), Kaustubh Deshmukh (`123A7012`), Atharva Mote (`123A7035`)  
> BE ECS, SIES Graduate School of Technology  

---

## 2. Semester VIII 100-Mark Scoring Checklist

| Evaluation Component | Marks | Status in Repo | Action Needed from Your Team |
| :--- | :---: | :--- | :--- |
| **Project Completion & Report Writing** | **50** | Code 100% live + [Final_Major_Project_Report.tex](Final_Major_Project_Report.tex) & `.md` ready | Compile PDF in Overleaf / Word & take UI screenshots (`dashboard.html`, `volunteer_mobile.html`, Confusion Matrix) |
| **Research Paper Publication** | **20** | [IEEE_Research_Paper.tex](IEEE_Research_Paper.tex) & `.md` ready with real N=40 benchmarks | Send PDF to Prof. Supriya Bobade today for review -> submit to an IEEE Xplore / Scopus / Springer student conference |
| **Poster Presentation** | **10** | [Academic_Poster.html](Academic_Poster.html) ready | Open in browser -> Ctrl+P -> Save as Landscape A3 PDF -> print/mount for Jan review |
| **Regular Follow-ups with Guide** | **10** | Weekly milestone log entries below | Record dates & get Prof. Supriya Bobade's signatures in `SIES_Logbook_Sentinel.docx` |
| **Competitions / Events** | **10** | Strong national-level demo live at `sentinel-c4i.vercel.app` | Register team in at least 1 competition (Mumbai Univ. Avishkar, SIES Innovations/Project Expo, Smart India / IEEE Poster Track) |

---

## 3. Recommended Logbook Entries (Aug–Dec 2026 Backfill Check)

1. **Week 1–2 (Architecture & Stage-I Review):** Finalized 3-tier C4I design (`sentinel-frontend`, `sentinel-backend`, `sentinel-engine`) and CCTNS / BSA 2023 Sec-63 compliance scope.
2. **Week 3–4 (Spatial & Indic Engine):** Implemented Tobler anisotropic kinematics, Mumbai Rail (17 nodes) + FASTag (5 gates), and Devanagari Marathi/Hinglish NLP.
3. **Week 5–6 (False-Positive Triage & Confusion Matrix):** Built 7-signal FP risk scorer, adaptive ST-DBSCAN, Confusion Matrix (TP/FP/TN/FN) panel, and Logistic Regression weight calibration.
4. **Week 7–8 (Computer Vision & Indoor Guidance):** Integrated OpenCV YuNet+SFace ONNX biometrics, perceptual dHash, distance-transform A\* blueprint solver, and PuLP CBC MILP dispatch.
5. **Week 9–10 (Security, Mobile GPS, Testing & Paper):** Hardened PBKDF2-SHA256 + HS256 JWT auth, SSE + live mobile GPS responder (`/volunteer_mobile.html`), ran 6/6 integration tests + Playwright E2E CI + N=40 benchmark, and drafted IEEE research paper.

---

## 4. 5-Minute Live Demo Script for Jan 2027 Project Review

1. **Login (`login.html` -> `ADMIN-MASTER`):** Explain PBKDF2-SHA256 password verification and HMAC-SHA256 JWT issuance (point out unauthenticated API requests return `401`).
2. **Command Dashboard (`dashboard.html`):** Select `CASE-01` -> show Tobler anisotropic isochrone + Mumbai Rail/FASTag chokepoints.
3. **Public Tip & False-Positive Demo (`submit_tip.html`):**
   - Submit an impossible-travel tip (`Delhi` or rapid duplicate spam) -> immediately flagged **QUARANTINED** (`FP Risk > 85%`) so volunteers aren't wasted!
   - Submit two independent corroborating Marathi/Hinglish indoor tips (`Shanti Niketan Apartments, Floor 4, Room 405`) -> elevated to **ACTIONABLE**, triggering **OpenCV A\*** + **PuLP MILP** unit assignments!
4. **Confusion Matrix & Mobile Responder (`volunteer_mobile.html`):** Verify a tip (`VERIFIED_TRUE`), watch Precision/Recall/FPR update live + click `ML Calibrate`, and send a live mobile GPS ping from `volunteer_mobile.html`.
5. **BSA Section 63 Certificate:** Click `BSA Certificate` -> show tamper-evident SHA-256 chain hash ready for court submission.

---

## 5. High-Probability Examiner Viva Questions & Crisp Answers

- **Q: How do you prevent fake/spam tips from triggering false dispatches?**  
  *A:* Every tip runs through adaptive ST-DBSCAN + 7 weighted signals (LKP max speed >110 km/h, anchor contradiction, 15-min burst/Jaccard similarity, staleness, specificity, attribute match, single-source risk) + Bayesian reporter reputation. On our 40-tip adversarial benchmark, FPR drops from 100.0% to **5.6%**.
- **Q: How do you stop responders from sweeping unrelated apartment floors blindly?**  
  *A:* Indoor tips are locked by building/wing/floor/unit with an anti-escape countdown (`LOCK_TARGET_NOW` vs `LIKELY_IN_TRANSIT`). OpenCV distance-transform A\* computes exact corridor exit distances, and PuLP CBC MILP assigns responders simultaneously to Room 405 AND the nearest exits.
- **Q: Why use YuNet + SFace instead of DeepFace/VGG-Face?**  
  *A:* YuNet+SFace ONNX models (`~39 MB` total) run cleanly in 36 ms on CPU without heavy TensorFlow GPU memory bloat, supporting 128-D multi-photo centroid averaging and perceptual dHash duplicate image blocking.
- **Q: Why Section 63 BSA instead of Section 65B IEA?**  
  *A:* Effective July 1, 2024, India's Bharatiya Sakshya Adhiniyam (BSA), 2023 replaced Section 65B with Section 63 for digital record admissibility; our system hashes every tip via SHA-256 at ingestion for automated certificate export.
