"""
Waits until the Tatkal booking window opens, then signals the agent to start.

Tatkal window times (IST):
  AC classes (1A, 2A, 3A, CC, EC, 3E): 10:00 AM, one day before journey
  Non-AC classes (SL, 2S):             11:00 AM, one day before journey

Strategy: Pre-login 15 minutes early (community-tested sweet spot) to avoid
session expiry and ensure stable connection when window opens.
"""

import asyncio
from datetime import datetime, timedelta
import pytz

IST = pytz.timezone("Asia/Kolkata")

AC_CLASSES = {"1A", "2A", "3A", "CC", "EC", "3E"}

# 15 minutes before window — enough time for login + CAPTCHA retries
# without risking session timeout (IRCTC sessions last ~20 min)
PRE_LOGIN_SECONDS = 900


def tatkal_open_time(journey_date_str: str, travel_class: str) -> datetime:
    journey_date = datetime.strptime(journey_date_str, "%Y-%m-%d").date()
    booking_date = journey_date - timedelta(days=1)

    hour = 10 if travel_class in AC_CLASSES else 11
    naive = datetime(booking_date.year, booking_date.month, booking_date.day, hour, 0, 0)
    return IST.localize(naive)


async def wait_for_prelogin(journey_date_str: str, travel_class: str) -> datetime:
    """
    Sleep until PRE_LOGIN_SECONDS before the Tatkal window.
    Returns the exact window-open datetime so the caller can do a final wait.
    """
    open_time = tatkal_open_time(journey_date_str, travel_class)
    start_time = open_time - timedelta(seconds=PRE_LOGIN_SECONDS)
    now = datetime.now(IST)

    if now >= open_time:
        print("[!] Tatkal window already open — starting immediately.")
        return open_time

    if now < start_time:
        wait_secs = (start_time - now).total_seconds()
        print(f"[+] Tatkal window opens at {open_time.strftime('%Y-%m-%d %H:%M:%S IST')}")
        print(f"[+] Pre-login starts at {start_time.strftime('%H:%M:%S IST')} (15 min early)")
        print(f"[+] Sleeping {wait_secs:.0f}s ({wait_secs/60:.1f} min)...")
        await asyncio.sleep(wait_secs)

    print("[+] Pre-login window reached — logging in now.")
    return open_time


async def wait_for_window(open_time: datetime) -> None:
    """Final countdown to exact window opening. Call after login is done."""
    now = datetime.now(IST)
    remaining = (open_time - now).total_seconds()
    if remaining > 0:
        print(f"[+] Logged in. Waiting {remaining:.1f}s for window to open...")
        await asyncio.sleep(remaining)
    print("[+] Tatkal window is OPEN — booking now!")
