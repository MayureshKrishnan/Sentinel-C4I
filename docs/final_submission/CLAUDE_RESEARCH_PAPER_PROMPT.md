# Zero-Hallucination Prompt for Generating Complete IEEE Research Paper (For Claude)

Copy and paste the prompt below into Claude **alongside two attachments**:
1. Your target **IEEE Template PDF/Word document** (e.g., the IEEE ProComm 2024 template you uploaded)
2. `docs/final_submission/SENTINEL_COMPLETE_PROJECT_CONTEXT.md` (just generated in this repo)

---

```text
You are an IEEE peer-reviewed academic author and systems researcher helping me write a complete, publication-ready IEEE conference research paper for my final-year Major Project.

I am attaching TWO reference files:
1. My IEEE Paper Format Template (PDF / DOCX) — follow its exact layout, font styling, section numbering rules, caption rules, citation style, and length guidance.
2. `SENTINEL_COMPLETE_PROJECT_CONTEXT.md` — the ONLY authoritative ground-truth specification of my project's architecture, libraries, math equations, API endpoints, security hardening, tests, and measured empirical benchmarks.

=====================================================================
MANDATORY RULE #1 — STOP & ASK IF ANY CONTEXT IS MISSING OR UNCLEAR
=====================================================================
Before writing the full paper, you MUST audit both attached files and immediately STOP to ask me crisp clarifying questions if ANY detail is missing, ambiguous, contradictory, or unverified, including:
- Target conference / journal name & submission track (or whether I am targeting standard numbered IEEE Conference `IEEEtran` vs. unnumbered IEEE ProComm styling from the template).
- Desired final page count (e.g., 6 pages standard vs. 8 pages max).
- Whether the "About the Authors" biographies & photos from the template should be kept or omitted for this submission.
- Co-author email IDs and exact order/affiliation formatting.
- Any real-world agency pilot data vs. strictly framing the results as the verified N=40 reproducible adversarial benchmark (you MUST NOT assume real police deployment numbers).
- Which screenshots/diagrams I plan to insert (`Figure 1`..`Figure N`) vs. which matplotlib charts/TikZ/SVG figures you should design placeholders or Python scripts for.

DO NOT guess, fill in, or fabricate ANY missing parameter. Wait for my answers first if anything in the checklist above is unspecified.

=====================================================================
MANDATORY RULE #2 — ZERO HALLUCINATION & STRICT NEGATIVE LIST
=====================================================================
- ONLY describe technologies, libraries, model files, endpoints, math equations, and benchmark numbers explicitly documented in `SENTINEL_COMPLETE_PROJECT_CONTEXT.md`.
- NEVER include removed, replaced, or unimplemented technologies (explicitly forbidden: DeepFace, VGG-Face, TensorFlow, LoRa/LoRaWAN, NodeMCU, ESP32, SciPy `linear_sum_assignment`, OpenCV `HOGDescriptor`, Three.js, Blender `bpy`, Astra 3D, or claiming live production PostGIS when `DATABASE_URL` uses SQLite unless configured).
- State clearly in Experimental Evaluation that all Confusion Matrix (TP/FP/TN/FN), threshold sweep, LogReg weight, and CPU latency metrics come from the reproducible N=40 adversarial benchmark and 6/6 automated verification suites defined in the context file.
- Every citation `[1]`, `[2]` must correspond to a verifiable, real published paper/statute matching the reference section, with NO active blue hyperlinks inside References (per template rule).

=====================================================================
DELIVERABLE STRUCTURE (AFTER CLARIFICATIONS ARE ANSWERED)
=====================================================================
Once I answer your clarifying questions, produce the complete, camera-ready paper content structured strictly to the attached template rules:
1. Title + 2x2 Author Grid (4 authors: Mayuresh Krishnan, Kaustubh Deshmukh, Atharva Mote, Prof. Supriya Bobade — Department of ECS, SIES Graduate School of Technology).
2. Abstract (150–200 words, single paragraph, no abbreviations/citations, bold-italic per template) + Index Terms (4–6 keywords, alphabetical).
3. Introduction (Golden Window problem, false-positive flood, blind indoor sweeps, Indic/BSA-63 gaps, 5 crisp contributions).
4. Related Work & Comparative Literature Table (contrasting VGI, social credibility, retrospective crime GIS, radial geo-profiling against SENTINEL V3.6).
5. System Architecture & Mathematical Formulation:
   - 3-Tier Architecture overview + Figure 1 placement/description
   - Anisotropic Tobler Kinematics & exhaustion decay equations + DEM caching
   - Adaptive ST-DBSCAN + 7-Signal False-Positive Risk equation + Bayesian reputation
   - Confusion Matrix & Logistic Regression closed-loop calibration
   - YuNet + SFace 128-D multi-photo centroids + GrabCut HSV + dHash perceptual deduplication
   - OpenCV Distance-Transform A* indoor solver + PuLP CBC MILP responder assignment formulation
   - Vernacular Indic NLP (`rapidfuzz`) + Section 63(4) BSA 2023 SHA-256 chain + PBKDF2/HS256 JWT security
6. Implementation & Verification Details (FastAPI endpoints, WS+SSE live sync, Volunteer Mobile GPS terminal, Docker/Vercel deployment, 6/6 test suite + live HTTP checks).
7. Experimental Results & Quantitative Evaluation:
   - Table comparing Baseline Naive Gate vs. SENTINEL V3.6 (`N=40`: FPR 100.0% -> 5.6%, Precision 18.2% -> 93.8%, Acc 10.0% -> 80.0%)
   - Threshold Sensitivity Sweep Table (`T=50..85%`) & Figure placement
   - LogReg Learned Feature Coefficients analysis
   - Measured Single-Pass CPU Latency Table (`1.13 ms` triage, `24.57 ms` A*, `24.46 ms` PuLP MILP, `36.17 ms` CV, `0.48 ms` BSA-63) & honest Threat-to-Validity / Limitations subsection (synthetic N=40 vs field trial, SQLite default unless `DATABASE_URL` set, offline DEM fallback).
8. Conclusion & Future Scope.
9. References formatted strictly per IEEE style.

First step right now: Read both attached documents, confirm you understand every constraint, list every unclear or missing detail from the template or context file as numbered questions, and WAIT for my reply before drafting the full paper.
```
