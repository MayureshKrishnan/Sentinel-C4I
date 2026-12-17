"""
Sentinel Lightweight Computer Vision Engine (Pillow + NumPy).
Provides perceptual dHash duplicate-frame detection, RGB->HSV dominant attire
color matching against case dossiers, and optional reference-frame similarity.
"""

import base64
import io
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
from PIL import Image


def _decode_image(image_b64: str) -> Image.Image:
    payload = image_b64.split(",", 1)[-1].strip()
    raw = base64.b64decode(payload, validate=True)
    img = Image.open(io.BytesIO(raw)).convert("RGB")
    return img


def compute_dhash(img: Image.Image, hash_size: int = 8) -> str:
    """64-bit perceptual difference hash for duplicate/re-encoded frame detection."""
    gray = img.convert("L").resize((hash_size + 1, hash_size), Image.Resampling.BILINEAR)
    arr = np.asarray(gray, dtype=np.int16)
    diff = arr[:, 1:] > arr[:, :-1]
    bits = "".join("1" if b else "0" for b in diff.flatten())
    return f"{int(bits, 2):016x}"


def hamming_distance_hex(h1: str, h2: str) -> int:
    if not h1 or not h2:
        return 64
    return (int(h1, 16) ^ int(h2, 16)).bit_count()


def _rgb_to_hsv_np(rgb: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    arr = rgb.astype(np.float32) / 255.0
    r, g, b = arr[..., 0], arr[..., 1], arr[..., 2]
    cmax = np.max(arr, axis=-1)
    cmin = np.min(arr, axis=-1)
    delta = cmax - cmin

    h = np.zeros_like(cmax)
    mask = delta > 1e-5
    rm = mask & (cmax == r)
    gm = mask & (cmax == g)
    bm = mask & (cmax == b)
    h[rm] = ((g[rm] - b[rm]) / delta[rm]) % 6.0
    h[gm] = ((b[gm] - r[gm]) / delta[gm]) + 2.0
    h[bm] = ((r[bm] - g[bm]) / delta[bm]) + 4.0
    h_deg = h * 60.0

    s = np.where(cmax > 1e-5, delta / np.maximum(cmax, 1e-5), 0.0)
    v = cmax
    return h_deg, s, v


def extract_dominant_attire_colors(img: Image.Image) -> List[str]:
    """Extracts dominant clothing colors from the center torso/body crop via HSV rules."""
    resized = img.resize((96, 96), Image.Resampling.BILINEAR)
    arr = np.asarray(resized)
    # Focus on central 60% width, middle-to-lower 65% height (subject torso/attire zone)
    crop = arr[22:86, 20:76, :]
    h, s, v = _rgb_to_hsv_np(crop)

    total = crop.shape[0] * crop.shape[1]
    counts: Dict[str, int] = {
        "Black": int(np.sum(v < 0.20)),
        "White": int(np.sum((s < 0.18) & (v > 0.78))),
        "Grey": int(np.sum((s < 0.18) & (v >= 0.20) & (v <= 0.78))),
        "Red": int(np.sum((s >= 0.28) & (v >= 0.20) & ((h < 18) | (h >= 335)))),
        "Brown": int(np.sum((s >= 0.22) & (v >= 0.15) & (v < 0.55) & (h >= 18) & (h < 42))),
        "Yellow": int(np.sum((s >= 0.28) & (v >= 0.45) & (h >= 42) & (h < 72))),
        "Green": int(np.sum((s >= 0.22) & (v >= 0.18) & (h >= 72) & (h < 165))),
        "Blue": int(np.sum((s >= 0.22) & (v >= 0.18) & (h >= 165) & (h < 258))),
    }
    sorted_colors = sorted(counts.items(), key=lambda x: x[1], reverse=True)
    return [c for c, cnt in sorted_colors if (cnt / max(1, total)) >= 0.14][:3]


def _hsv_histogram_descriptor(img: Image.Image) -> np.ndarray:
    resized = img.resize((64, 64), Image.Resampling.BILINEAR)
    arr = np.asarray(resized)
    h, s, v = _rgb_to_hsv_np(arr)
    # 12 hue bins + 4 saturation bins + 4 value bins concatenated
    h_hist, _ = np.histogram(h.flatten(), bins=12, range=(0.0, 360.0))
    s_hist, _ = np.histogram(s.flatten(), bins=4, range=(0.0, 1.0))
    v_hist, _ = np.histogram(v.flatten(), bins=4, range=(0.0, 1.0))
    vec = np.concatenate([h_hist, s_hist, v_hist]).astype(np.float32)
    norm = np.linalg.norm(vec)
    return vec / norm if norm > 1e-6 else vec


class VisionCVEngine:
    def analyze_tip_image(
        self,
        image_b64: Optional[str],
        case_cloth: Optional[str] = None,
        existing_dhashes: Optional[List[str]] = None,
        ref_image_b64: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not image_b64:
            return {"has_image": False}

        try:
            img = _decode_image(image_b64)
        except Exception as e:
            return {
                "has_image": True,
                "is_valid_image": False,
                "error": f"Invalid image payload: {e}",
                "cv_risk_penalty": 0.4,
            }

        w, h_px = img.size
        arr_gray = np.asarray(img.convert("L"), dtype=np.float32)
        std_dev = float(np.std(arr_gray))
        if w < 16 or h_px < 16 or std_dev < 3.0:
            return {
                "has_image": True,
                "is_valid_image": False,
                "error": "Blank or low-information frame rejected",
                "cv_risk_penalty": 0.55,
            }

        dhash = compute_dhash(img)
        dup_match = any(hamming_distance_hex(dhash, old) <= 5 for old in (existing_dhashes or []) if old)

        dominant_colors = extract_dominant_attire_colors(img)
        cloth_l = (case_cloth or "").lower()
        color_aliases = {
            "Blue": ("blue", "navy", "denim"),
            "White": ("white", "cream"),
            "Black": ("black", "dark"),
            "Red": ("red", "maroon"),
            "Yellow": ("yellow", "gold"),
            "Green": ("green", "olive"),
            "Brown": ("brown", "khaki", "tan"),
            "Grey": ("grey", "gray", "silver"),
        }
        dossier_colors = [cname for cname, keys in color_aliases.items() if any(k in cloth_l for k in keys)]
        matched_colors = [c for c in dominant_colors if c in dossier_colors]

        if dossier_colors:
            attire_match_score = round(min(1.0, len(matched_colors) / len(dossier_colors) + (0.2 if matched_colors else 0.0)), 2)
            attire_conflict_risk = 0.0 if matched_colors else 0.45
        else:
            attire_match_score = 0.5
            attire_conflict_risk = 0.0

        visual_similarity_pct = None
        if ref_image_b64:
            try:
                ref_img = _decode_image(ref_image_b64)
                v1 = _hsv_histogram_descriptor(img)
                v2 = _hsv_histogram_descriptor(ref_img)
                visual_similarity_pct = round(float(np.clip(np.dot(v1, v2), 0.0, 1.0)) * 100.0, 1)
            except Exception:
                visual_similarity_pct = None

        summary = f"CV Colors: {', '.join(dominant_colors) or 'Neutral'}"
        if matched_colors:
            summary += f" | Matches Dossier ({', '.join(matched_colors)})"
        elif dossier_colors:
            summary += f" | Dossier expects {', '.join(dossier_colors)}"
        if dup_match:
            summary += " | DUPLICATE FRAME"

        return {
            "has_image": True,
            "is_valid_image": True,
            "dimensions": f"{w}x{h_px}",
            "dhash": dhash,
            "is_duplicate_image": dup_match,
            "dominant_colors": dominant_colors,
            "matched_dossier_colors": matched_colors,
            "attire_match_score": attire_match_score,
            "attire_conflict_risk": attire_conflict_risk,
            "visual_similarity_pct": visual_similarity_pct,
            "summary": summary,
        }
