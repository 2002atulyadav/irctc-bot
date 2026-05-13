"""
CAPTCHA solver with multiple backends:
  1. EasyOCR (free, local, ~60-70% accuracy)
  2. 2Captcha API (paid, ~95% accuracy)
  3. Manual fallback (pauses for user input)
"""

import base64
import time
import httpx
from config import TWO_CAPTCHA_API_KEY

BASE = "https://2captcha.com"

# Try importing easyocr at module level (optional dependency)
try:
    import easyocr
    _ocr_reader = easyocr.Reader(["en"], gpu=False)
except ImportError:
    _ocr_reader = None


def solve_with_easyocr(image_bytes: bytes) -> str | None:
    if _ocr_reader is None:
        return None
    import tempfile, os
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
        f.write(image_bytes)
        tmp_path = f.name
    try:
        results = _ocr_reader.readtext(tmp_path, detail=0)
        if results:
            text = "".join(results).strip()
            if len(text) >= 4:
                return text
    finally:
        os.unlink(tmp_path)
    return None


def solve_with_2captcha(image_bytes: bytes, case_sensitive: bool = False) -> str:
    if not TWO_CAPTCHA_API_KEY:
        raise RuntimeError("2Captcha API key not configured")

    b64 = base64.b64encode(image_bytes).decode()
    resp = httpx.post(BASE + "/in.php", data={
        "key": TWO_CAPTCHA_API_KEY,
        "method": "base64",
        "body": b64,
        "regsense": 1 if case_sensitive else 0,
        "json": 1,
    }, timeout=30).json()

    if resp.get("status") != 1:
        raise RuntimeError(f"2Captcha submission failed: {resp}")

    task_id = resp["request"]

    for _ in range(30):
        time.sleep(5)
        result = httpx.get(BASE + "/res.php", params={
            "key": TWO_CAPTCHA_API_KEY, "action": "get", "id": task_id, "json": 1,
        }, timeout=30).json()

        if result.get("status") == 1:
            return result["request"]
        if result.get("request") != "CAPCHA_NOT_READY":
            raise RuntimeError(f"2Captcha error: {result}")

    raise TimeoutError("2Captcha did not solve within 150 seconds")


def solve_manual(image_bytes: bytes) -> str:
    import tempfile, os, subprocess
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
        f.write(image_bytes)
        tmp_path = f.name
    try:
        subprocess.run(["open", tmp_path], check=False)
    except Exception:
        pass
    print(f"\n[!] CAPTCHA image saved to: {tmp_path}")
    answer = input("[?] Enter CAPTCHA text: ").strip()
    os.unlink(tmp_path)
    return answer


def solve_image_captcha(image_bytes: bytes, case_sensitive: bool = False) -> str:
    """
    Try solvers in order: EasyOCR → 2Captcha → Manual.
    Returns the CAPTCHA text.
    """
    # 1. Try free local OCR first
    if _ocr_reader is not None:
        print("[+] Trying EasyOCR (local)...")
        result = solve_with_easyocr(image_bytes)
        if result:
            print(f"[+] EasyOCR result: {result}")
            return result
        print("[!] EasyOCR failed, falling back...")

    # 2. Try 2Captcha
    if TWO_CAPTCHA_API_KEY:
        print("[+] Solving via 2Captcha...")
        return solve_with_2captcha(image_bytes, case_sensitive)

    # 3. Manual fallback
    print("[!] No automated solver available — manual input required.")
    return solve_manual(image_bytes)
