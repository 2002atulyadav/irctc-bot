"""
User configuration.
Reads from environment variables first, falls back to hardcoded values below.
Set values in a .env file or export them before running.
"""

import os
from dotenv import load_dotenv

load_dotenv()

IRCTC_USERNAME = os.getenv("IRCTC_USERNAME", "")
IRCTC_PASSWORD = os.getenv("IRCTC_PASSWORD", "")

TWO_CAPTCHA_API_KEY = os.getenv("TWO_CAPTCHA_API_KEY", "")

# Passenger profiles (add as many as needed)
PASSENGERS = [
    {
        "name": "ATUL YADAV",          # As on Aadhaar / Railway ID
        "age": 23,
        "gender": "M",                 # M / F / T
        "berth_preference": "LB",      # LB / MB / UB / SL / WS / NO
        "id_type": "AADHAAR",          # AADHAAR / PAN / VOTER_ID / DRIVING_LICENSE / PASSPORT
        "id_number": "",               # Required for Tatkal
    }
]

# Payment
PAYMENT_METHOD = "UPI"                 # UPI / NETBANKING / CARD / WALLET
UPI_ID = os.getenv("UPI_ID", "")       # e.g. yourname@upi  (required if PAYMENT_METHOD = "UPI")

# Browser
HEADLESS = False                       # Keep False — IRCTC detects headless browsers
SLOW_MO_MS = 50                        # Milliseconds between actions (human-like pacing)
