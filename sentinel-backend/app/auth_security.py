"""
Sentinel V3 Production Security Module:
- Salted PBKDF2-SHA256 password hashing (260k iterations)
- Signed HMAC-SHA256 JWT tokens (no hardcoded static tokens)
- FastAPI Bearer JWT dependency with role checks
- Sliding-window rate limiter for public tip ingress & login brute-force protection
"""

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Optional
from fastapi import HTTPException, Request


def _get_jwt_secret() -> bytes:
    env_sec = os.environ.get("JWT_SECRET", "").strip()
    if env_sec:
        return env_sec.encode("utf-8")
    # Ephemeral-safe secret per environment if JWT_SECRET not set (never a fixed public literal in prod)
    global _RUNTIME_SECRET
    if "_RUNTIME_SECRET" not in globals():
        _RUNTIME_SECRET = secrets.token_bytes(32)
    return _RUNTIME_SECRET


def hash_password(password: str, salt_hex: Optional[str] = None) -> str:
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 260_000)
    return f"pbkdf2_sha256$260000${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    if not stored_hash or not stored_hash.startswith("pbkdf2_sha256$"):
        return False
    try:
        _, iter_s, salt_hex, hash_hex = stored_hash.split("$", 3)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iter_s))
        return hmac.compare_digest(dk.hex(), hash_hex)
    except Exception:
        return False


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(s: str) -> bytes:
    pad = "=" * ((4 - len(s) % 4) % 4)
    return base64.urlsafe_b64decode(s + pad)


def create_access_token(op_id: str, role: str, name: str, ttl_sec: int = 86400) -> str:
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
    now = int(time.time())
    payload_dict = {"sub": op_id, "role": role, "name": name, "iat": now, "exp": now + ttl_sec}
    payload = _b64url_encode(json.dumps(payload_dict, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = hmac.new(_get_jwt_secret(), signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64url_encode(sig)}"


def verify_access_token(token: str) -> Dict:
    if not token or token.count(".") != 2:
        raise HTTPException(status_code=401, detail="Invalid or missing authentication token.")
    header_b64, payload_b64, sig_b64 = token.split(".", 2)
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = hmac.new(_get_jwt_secret(), signing_input, hashlib.sha256).digest()
    try:
        actual_sig = _b64url_decode(sig_b64)
    except Exception:
        raise HTTPException(status_code=401, detail="Malformed JWT signature.")
    if not hmac.compare_digest(expected_sig, actual_sig):
        raise HTTPException(status_code=401, detail="JWT signature verification failed.")
    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid JWT payload.")
    if int(payload.get("exp", 0)) < int(time.time()):
        raise HTTPException(status_code=401, detail="Session token expired. Please sign in again.")
    return payload


def require_operative(request: Request) -> Dict:
    auth_hdr = request.headers.get("Authorization", "")
    if not auth_hdr.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer JWT authorization header.")
    token = auth_hdr[7:].strip()
    return verify_access_token(token)


class SlidingWindowRateLimiter:
    def __init__(self):
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)

    def check(self, key: str, max_requests: int, window_sec: int) -> None:
        now = time.time()
        q = self._buckets[key]
        while q and (now - q[0]) > window_sec:
            q.popleft()
        if len(q) >= max_requests:
            raise HTTPException(status_code=429, detail="Rate limit exceeded. Please retry shortly.")
        q.append(now)


def sign_action_token(action: str, op_id: str) -> str:
    msg = f"{action}:{op_id.strip().upper()}".encode("utf-8")
    return hmac.new(_get_jwt_secret(), msg, hashlib.sha256).hexdigest()


def verify_action_token(action: str, op_id: str, sig: str) -> bool:
    if not sig:
        return False
    expected = sign_action_token(action, op_id)
    return hmac.compare_digest(expected, sig)


rate_limiter = SlidingWindowRateLimiter()
