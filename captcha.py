"""
2Captcha solver for IRCTC image CAPTCHAs.
"""

import base64
import time
import httpx
from config import TWO_CAPTCHA_API_KEY

BASE = "https://2captcha.com"


def _post(path: str, **kwargs) -> dict:
    r = httpx.post(BASE + path, **kwargs, timeout=30)
    r.raise_for_status()
    return r.json()


def _get(path: str, **params) -> dict:
    r = httpx.get(BASE + path, params=params, timeout=30)
    r.raise_for_status()
    return r.json()


def solve_image_captcha(image_bytes: bytes, case_sensitive: bool = False) -> str:
    """Submit image to 2Captcha and return solved text."""
    b64 = base64.b64encode(image_bytes).decode()

    resp = _post("/in.php", data={
        "key": TWO_CAPTCHA_API_KEY,
        "method": "base64",
        "body": b64,
        "regsense": 1 if case_sensitive else 0,
        "json": 1,
    })

    if resp.get("status") != 1:
        raise RuntimeError(f"2Captcha submission failed: {resp}")

    task_id = resp["request"]

    # Poll until solved (usually 10-20 seconds)
    for _ in range(30):
        time.sleep(5)
        result = _get("/res.php", key=TWO_CAPTCHA_API_KEY, action="get", id=task_id, json=1)
        if result.get("status") == 1:
            return result["request"]
        if result.get("request") != "CAPCHA_NOT_READY":
            raise RuntimeError(f"2Captcha error: {result}")

    raise TimeoutError("2Captcha did not solve within 150 seconds")
