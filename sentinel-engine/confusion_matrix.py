"""
Sentinel Confusion Matrix & Cross-Check Trade-Off Analytics Engine.
Tracks resolved tip outcomes against initial triage predictions and simulates
how threshold and cross-check rules shift False Positives (FP) vs False Negatives (FN).
"""

from typing import Any, Dict, List


class ConfusionMatrixTracker:
    @staticmethod
    def _safe_div(num: float, den: float) -> float:
        return round(num / den, 4) if den > 0 else 0.0

    def compute_metrics(self, tips: List[Dict[str, Any]]) -> Dict[str, Any]:
        tp = fp = tn = fn = 0
        pending = {"ACTIONABLE": 0, "NEEDS_CROSS_CHECK": 0, "QUARANTINED": 0, "TOTAL": 0}

        for t in tips:
            gt = (t.get("ground_truth") or "UNKNOWN").upper()
            pred_pos = bool(t.get("initial_predicted_actionable"))
            if "initial_predicted_actionable" not in t or t.get("initial_predicted_actionable") is None:
                pred_pos = t.get("triage_status") in ("ACTIONABLE", "VERIFIED_TRUE") or t.get("tier") == "HIGH"

            if gt == "TRUE":
                if pred_pos:
                    tp += 1
                else:
                    fn += 1
            elif gt == "FALSE":
                if pred_pos:
                    fp += 1
                else:
                    tn += 1
            else:
                pending["TOTAL"] += 1
                status = t.get("triage_status") or (
                    "ACTIONABLE" if t.get("tier") == "HIGH" else ("QUARANTINED" if t.get("tier") == "REJECTED" else "NEEDS_CROSS_CHECK")
                )
                if status in pending:
                    pending[status] += 1

        resolved_total = tp + fp + tn + fn
        precision = self._safe_div(tp, tp + fp)
        recall = self._safe_div(tp, tp + fn)
        fpr = self._safe_div(fp, fp + tn)
        accuracy = self._safe_div(tp + tn, resolved_total)
        f1 = self._safe_div(2 * precision * recall, precision + recall)

        return {
            "matrix": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
            "resolved_total": resolved_total,
            "pending": pending,
            "metrics": {
                "precision": precision,
                "recall": recall,
                "false_positive_rate": fpr,
                "accuracy": accuracy,
                "f1_score": f1,
                "precision_pct": round(precision * 100, 1),
                "recall_pct": round(recall * 100, 1),
                "fpr_pct": round(fpr * 100, 1),
                "accuracy_pct": round(accuracy * 100, 1),
                "f1_pct": round(f1 * 100, 1),
            },
        }

    def simulate_threshold_tradeoffs(
        self,
        tips: List[Dict[str, Any]],
        quarantine_fp_threshold: float = 60.0,
        require_distinct_corroboration: bool = True,
        thresholds: List[int] = None,
    ) -> List[Dict[str, Any]]:
        """
        Re-evaluates resolved tips under candidate actionable credibility thresholds
        to show operators how tightening or loosening thresholds trades off FP vs FN.
        """
        candidate_thresholds = thresholds or [40, 50, 60, 70, 80, 90]
        resolved = [t for t in tips if (t.get("ground_truth") or "").upper() in ("TRUE", "FALSE")]
        rows = []

        for thresh in candidate_thresholds:
            tp = fp = tn = fn = 0
            for t in resolved:
                gt_true = (t.get("ground_truth") or "").upper() == "TRUE"
                cred = float(t.get("credibility_score") if t.get("credibility_score") is not None else t.get("final_score") or 0)
                fp_risk = float(t.get("fp_risk_score") or 0)
                cc = t.get("cross_check_summary") or {}
                distinct_rep = int(cc.get("distinct_reporters", 1))
                trusted = t.get("signal_type") in ("CCTV Match",) or t.get("reporter_type") in ("transit", "volunteer")

                corrob_ok = (not require_distinct_corroboration) or (distinct_rep >= 2) or (trusted and fp_risk < 25.0)
                pred_pos = (cred >= thresh) and (fp_risk < quarantine_fp_threshold) and corrob_ok

                if gt_true:
                    if pred_pos:
                        tp += 1
                    else:
                        fn += 1
                else:
                    if pred_pos:
                        fp += 1
                    else:
                        tn += 1

            prec = self._safe_div(tp, tp + fp)
            rec = self._safe_div(tp, tp + fn)
            fpr = self._safe_div(fp, fp + tn)
            rows.append({
                "threshold": thresh,
                "tp": tp,
                "fp": fp,
                "tn": tn,
                "fn": fn,
                "precision_pct": round(prec * 100, 1),
                "recall_pct": round(rec * 100, 1),
                "fpr_pct": round(fpr * 100, 1),
            })

        return rows
