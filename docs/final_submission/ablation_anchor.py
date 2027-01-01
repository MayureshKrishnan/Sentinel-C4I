"""Place in sentinel-backend/tests/ and run: python ablation_anchor.py"""
import runpy
g = runpy.run_path("benchmark_reproducible.py", run_name="bench")
flags = [
    t["fp_signals"]["impossible_travel_lkp"] < 1.0
    and t["fp_signals"]["spam_duplicate_risk"] < 0.70
    and t["fp_signals"]["impossible_travel_anchor"] < 0.95
    for t in g["eval_tips"]
]
print("Speed+Dedup+Anchor:", g["eval_flags"](flags))
