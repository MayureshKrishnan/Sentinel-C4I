"""
Sentinel Full Neural Computer Vision & Biometrics Engine (OpenCV YuNet + SFace ONNX).
Performs:
1. CNN Face Detection (YuNet) & 5-point facial landmark alignment
2. Deep Biometric Face Recognition (SFace 128-D cosine & L2 matching)
3. Face-anchored torso HSV attire color verification against case dossier
4. 64-bit perceptual dHash duplicate/spam frame detection
"""

import base64
import os
from typing import Any, Dict, List, Optional, Tuple
import cv2
import numpy as np

MODELS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models")
YUNET_PATH = os.path.join(MODELS_DIR, "face_detection_yunet_2023mar.onnx")
SFACE_PATH = os.path.join(MODELS_DIR, "face_recognition_sface_2021dec.onnx")

SFACE_COSINE_THRESHOLD = 0.363
SFACE_L2_THRESHOLD = 1.128


def decode_bgr_image(image_b64: str) -> np.ndarray:
    payload = image_b64.split(",", 1)[-1].strip()
    raw = base64.b64decode(payload, validate=True)
    arr = np.frombuffer(raw, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Unable to decode image bytes")
    return img


def compute_dhash(img_bgr: np.ndarray, hash_size: int = 8) -> str:
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    resized = cv2.resize(gray, (hash_size + 1, hash_size), interpolation=cv2.INTER_AREA)
    diff = resized[:, 1:] > resized[:, :-1]
    bits = "".join("1" if b else "0" for b in diff.flatten())
    return f"{int(bits, 2):016x}"


def hamming_distance_hex(h1: str, h2: str) -> int:
    if not h1 or not h2:
        return 64
    return (int(h1, 16) ^ int(h2, 16)).bit_count()


def _detect_hog_person_torso(img_bgr: np.ndarray) -> Optional[np.ndarray]:
    """Use OpenCV HOG pedestrian detector (when supported by cv2 build) to isolate torso box."""
    h_img, w_img = img_bgr.shape[:2]
    if h_img < 96 or w_img < 64 or not hasattr(cv2, "HOGDescriptor"):
        return None
    try:
        hog = cv2.HOGDescriptor()
        hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())
        scale = min(1.0, 480.0 / max(h_img, w_img))
        proc = cv2.resize(img_bgr, (max(64, int(w_img * scale)), max(128, int(h_img * scale))))
        rects, weights = hog.detectMultiScale(proc, winStride=(8, 8), padding=(8, 8), scale=1.05)
        if len(rects) == 0:
            return None
        best_idx = int(np.argmax(weights))
        x, y, w, h = [int(v / scale) for v in rects[best_idx]]
        y1 = min(h_img - 1, max(0, y + int(h * 0.20)))
        y2 = min(h_img, max(y1 + 8, y + int(h * 0.62)))
        x1 = min(w_img - 1, max(0, x + int(w * 0.20)))
        x2 = min(w_img, max(x1 + 8, x + int(w * 0.80)))
        return img_bgr[y1:y2, x1:x2]
    except Exception:
        return None


def _grabcut_foreground_mask(crop_bgr: np.ndarray) -> np.ndarray:
    """Quick 2-iter GrabCut foreground mask on center torso crop to suppress background clutter."""
    h, w = crop_bgr.shape[:2]
    if h < 20 or w < 20:
        return np.ones((h, w), dtype=bool)
    try:
        mask = np.zeros((h, w), np.uint8)
        rect = (max(1, int(w * 0.12)), max(1, int(h * 0.08)), max(4, int(w * 0.76)), max(4, int(h * 0.84)))
        bgd, fgd = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
        cv2.grabCut(crop_bgr, mask, rect, bgd, fgd, 2, cv2.GC_INIT_WITH_RECT)
        fg = (mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD)
        if np.sum(fg) >= (0.15 * h * w):
            return fg
    except Exception:
        pass
    return np.ones((h, w), dtype=bool)


def extract_dominant_attire_colors(img_bgr: np.ndarray, face_box: Optional[Tuple[int, int, int, int]] = None) -> Tuple[List[str], str]:
    """Extract dominant garment colors from face-anchored, HOG-person-anchored, or GrabCut torso crop."""
    h_img, w_img = img_bgr.shape[:2]
    crop_mode = "GRABCUT_CENTER"
    if face_box is not None:
        fx, fy, fw, fh = face_box
        y1 = min(h_img - 1, max(0, int(fy + fh * 1.1)))
        y2 = min(h_img, max(y1 + 8, int(fy + fh * 3.8)))
        x1 = min(w_img - 1, max(0, int(fx - fw * 0.6)))
        x2 = min(w_img, max(x1 + 8, int(fx + fw * 1.6)))
        crop = img_bgr[y1:y2, x1:x2]
        crop_mode = "FACE_ANCHORED_TORSO"
    else:
        hog_crop = _detect_hog_person_torso(img_bgr)
        if hog_crop is not None and hog_crop.size > 0:
            crop = hog_crop
            crop_mode = "HOG_PERSON_TORSO"
        else:
            crop = img_bgr[int(h_img * 0.22):int(h_img * 0.85), int(w_img * 0.20):int(w_img * 0.80)]

    if crop.size == 0:
        crop = img_bgr

    resized = cv2.resize(crop, (96, 96))
    fg_mask = _grabcut_foreground_mask(resized) if crop_mode == "GRABCUT_CENTER" else np.ones((96, 96), dtype=bool)
    hsv = cv2.cvtColor(resized, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]  # OpenCV H: 0..179, S/V: 0..255
    total = int(np.sum(fg_mask)) or (96 * 96)

    counts = {
        "Black": int(np.sum(fg_mask & (v < 52))),
        "White": int(np.sum(fg_mask & (s < 45) & (v > 195))),
        "Grey": int(np.sum(fg_mask & (s < 45) & (v >= 52) & (v <= 195))),
        "Red": int(np.sum(fg_mask & (s >= 70) & (v >= 50) & ((h < 10) | (h >= 165)))),
        "Brown": int(np.sum(fg_mask & (s >= 55) & (v >= 40) & (v < 145) & (h >= 10) & (h < 22))),
        "Yellow": int(np.sum(fg_mask & (s >= 70) & (v >= 110) & (h >= 22) & (h < 36))),
        "Green": int(np.sum(fg_mask & (s >= 55) & (v >= 45) & (h >= 36) & (h < 84))),
        "Blue": int(np.sum(fg_mask & (s >= 55) & (v >= 45) & (h >= 84) & (h < 132))),
    }
    sorted_colors = sorted(counts.items(), key=lambda x: x[1], reverse=True)
    return [c for c, cnt in sorted_colors if (cnt / max(1, total)) >= 0.14][:3], crop_mode


def merge_face_embeddings(embeddings: List[List[float]]) -> Optional[List[float]]:
    """Average and L2-normalize multiple SFace 128-D embeddings across angles."""
    valid = [np.asarray(e, dtype=np.float32) for e in (embeddings or []) if e]
    if not valid:
        return None
    stacked = np.vstack([v / max(1e-6, np.linalg.norm(v)) for v in valid])
    mean_vec = np.mean(stacked, axis=0)
    norm = float(np.linalg.norm(mean_vec))
    return (mean_vec / max(1e-6, norm)).tolist()


class VisionCVEngine:
    merge_face_embeddings = staticmethod(merge_face_embeddings)

    def __init__(self):
        self._has_models = os.path.exists(YUNET_PATH) and os.path.exists(SFACE_PATH)
        self._recognizer = None
        if self._has_models:
            self._recognizer = cv2.FaceRecognizerSF.create(SFACE_PATH, "")

    def _detect_faces(self, img_bgr: np.ndarray) -> Optional[np.ndarray]:
        if not self._has_models:
            return None
        h, w = img_bgr.shape[:2]
        # Scale down overly large images for fast deterministic inference
        scale = 1.0
        proc = img_bgr
        if max(h, w) > 960:
            scale = 960.0 / max(h, w)
            proc = cv2.resize(img_bgr, (int(w * scale), int(h * scale)))
        ph, pw = proc.shape[:2]
        detector = cv2.FaceDetectorYN.create(YUNET_PATH, "", (pw, ph), score_threshold=0.55, nms_threshold=0.3)
        _, faces = detector.detect(proc)
        if faces is None or len(faces) == 0:
            return None
        if scale != 1.0:
            faces[:, :14] = faces[:, :14] / scale
        return faces

    def extract_face_embedding(self, image_b64: str) -> Dict[str, Any]:
        """Detects highest-confidence face via YuNet and returns its 128-D SFace embedding."""
        img_bgr = decode_bgr_image(image_b64)
        faces = self._detect_faces(img_bgr)
        if faces is None or len(faces) == 0 or self._recognizer is None:
            return {"face_detected": False, "face_count": 0, "embedding": None}

        # Pick highest-confidence face (column 14 is detection score)
        best_idx = int(np.argmax(faces[:, 14]))
        best_face = faces[best_idx]
        aligned = self._recognizer.alignCrop(img_bgr, best_face)
        feat = self._recognizer.feature(aligned).flatten().tolist()
        return {
            "face_detected": True,
            "face_count": int(len(faces)),
            "confidence": round(float(best_face[14]), 3),
            "bbox": [int(v) for v in best_face[:4]],
            "embedding": feat,
        }

    def match_face_embeddings(self, emb_a: List[float], emb_b: List[float]) -> Dict[str, Any]:
        a = np.asarray(emb_a, dtype=np.float32).reshape(1, -1)
        b = np.asarray(emb_b, dtype=np.float32).reshape(1, -1)
        if self._recognizer is not None:
            cos_sim = float(self._recognizer.match(a, b, cv2.FaceRecognizerSF_FR_COSINE))
            l2_dist = float(self._recognizer.match(a, b, cv2.FaceRecognizerSF_FR_NORM_L2))
        else:
            na = a / max(1e-6, np.linalg.norm(a))
            nb = b / max(1e-6, np.linalg.norm(b))
            cos_sim = float(np.dot(na.flatten(), nb.flatten()))
            l2_dist = float(np.linalg.norm(na - nb))

        is_match = (cos_sim >= SFACE_COSINE_THRESHOLD) and (l2_dist <= SFACE_L2_THRESHOLD)
        return {
            "cosine_similarity": round(cos_sim, 4),
            "l2_distance": round(l2_dist, 4),
            "biometric_match": is_match,
            "match_confidence_pct": round(max(0.0, min(100.0, (cos_sim / 0.60) * 100.0)), 1),
        }

    def analyze_tip_image(
        self,
        image_b64: Optional[str],
        case_cloth: Optional[str] = None,
        existing_dhashes: Optional[List[str]] = None,
        ref_image_b64: Optional[str] = None,
        ref_embedding: Optional[List[float]] = None,
    ) -> Dict[str, Any]:
        if not image_b64:
            return {"has_image": False}

        try:
            img_bgr = decode_bgr_image(image_b64)
        except Exception as e:
            return {
                "has_image": True,
                "is_valid_image": False,
                "error": f"Invalid image payload: {e}",
                "cv_risk_penalty": 0.45,
            }

        h_px, w = img_bgr.shape[:2]
        gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
        if w < 24 or h_px < 24 or float(np.std(gray)) < 3.0:
            return {
                "has_image": True,
                "is_valid_image": False,
                "error": "Blank or low-information frame rejected",
                "cv_risk_penalty": 0.55,
            }

        dhash = compute_dhash(img_bgr)
        dup_match = any(hamming_distance_hex(dhash, old) <= 5 for old in (existing_dhashes or []) if old)

        # 1. Neural Face Detection + SFace Biometric Embedding
        tip_face = self.extract_face_embedding(image_b64)
        face_box = tuple(tip_face["bbox"]) if tip_face.get("face_detected") else None

        # Compare against case reference embedding (or extract from ref_image_b64 if needed)
        target_ref_emb = ref_embedding
        if target_ref_emb is None and ref_image_b64:
            ref_face = self.extract_face_embedding(ref_image_b64)
            target_ref_emb = ref_face.get("embedding")

        biometric_result = None
        face_conflict_risk = 0.0
        face_match_bonus = 0.0
        if tip_face.get("face_detected") and target_ref_emb:
            biometric_result = self.match_face_embeddings(tip_face["embedding"], target_ref_emb)
            if biometric_result["biometric_match"]:
                face_match_bonus = 1.0
            elif biometric_result["cosine_similarity"] < 0.22:
                face_conflict_risk = 0.85

        # 2. Face/HOG/GrabCut-Anchored Torso Attire Color Matching
        dominant_colors, crop_mode = extract_dominant_attire_colors(img_bgr, face_box=face_box)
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
            attire_conflict_risk = 0.0 if matched_colors else 0.40
        else:
            attire_match_score = 0.5
            attire_conflict_risk = 0.0

        parts = []
        if tip_face.get("face_detected"):
            parts.append(f"YuNet Face ({tip_face['confidence']*100:.0f}%)")
        else:
            parts.append("No Frontal Face")

        if biometric_result:
            tag = "SFace BIOMETRIC MATCH" if biometric_result["biometric_match"] else "SFace MISMATCH"
            parts.append(f"{tag} (cos={biometric_result['cosine_similarity']})")

        parts.append(f"Attire: {', '.join(dominant_colors) or 'Neutral'}")
        if dup_match:
            parts.append("DUPLICATE FRAME")

        return {
            "has_image": True,
            "is_valid_image": True,
            "engine": "OPENCV_YUNET_SFACE_ONNX" if self._has_models else "OPENCV_CV",
            "dimensions": f"{w}x{h_px}",
            "dhash": dhash,
            "is_duplicate_image": dup_match,
            "face_detected": bool(tip_face.get("face_detected")),
            "face_count": int(tip_face.get("face_count", 0)),
            "face_confidence": tip_face.get("confidence"),
            "biometric": biometric_result,
            "face_match_bonus": face_match_bonus,
            "face_conflict_risk": face_conflict_risk,
            "attire_crop_mode": crop_mode,
            "dominant_colors": dominant_colors,
            "matched_dossier_colors": matched_colors,
            "attire_match_score": attire_match_score,
            "attire_conflict_risk": attire_conflict_risk,
            "summary": " | ".join(parts),
        }
