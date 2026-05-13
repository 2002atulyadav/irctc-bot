"""
Parse a free-form booking prompt into a structured BookingRequest using Claude.
"""

import json
from datetime import date
from dotenv import load_dotenv
import anthropic

load_dotenv()
client = anthropic.Anthropic()

SYSTEM = """
You extract IRCTC train ticket booking details from natural language.
Return ONLY valid JSON with these keys (no extra text):
{
  "from_station": "station name or code",
  "to_station": "station name or code",
  "journey_date": "YYYY-MM-DD",
  "travel_class": "1A | 2A | 3A | SL | CC | 2S | EC | 3E",
  "quota": "TATKAL | PREMIUM_TATKAL | GENERAL",
  "train_number": "optional, null if not specified",
  "passenger_names": ["list of names from prompt, empty if not specified"],
  "num_passengers": 1
}

Rules:
- If quota not mentioned but user says 'tatkal', set quota = TATKAL.
- Infer travel_class from phrases: '3rd AC' / '3-tier' / 'AC 3' → 3A, 'sleeper' → SL, '2nd AC' → 2A, 'first AC' → 1A.
- journey_date: resolve relative dates (today, tomorrow, 'May 16') using today's date provided in the user message.
- num_passengers: count names if listed, else default 1.
"""


def parse_booking_prompt(prompt: str, today: date | None = None) -> dict:
    today = today or date.today()
    user_msg = f"Today is {today.isoformat()}.\n\nBooking request: {prompt}"

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=512,
        system=SYSTEM,
        messages=[{"role": "user", "content": user_msg}],
    )

    raw = message.content[0].text.strip()
    # Strip markdown fences if present
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    return json.loads(raw.strip())
