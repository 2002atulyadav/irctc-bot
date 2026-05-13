# IRCTC Tatkal Booking Agent

A single-prompt AI agent that automates Tatkal ticket booking on IRCTC. Describe what you need in plain English, and the agent handles login, train search, passenger details, CAPTCHA solving, and payment — timed to execute the moment the Tatkal window opens.

## How It Works

```
"Book 1 Tatkal AC 3-tier from Mumbai to Delhi on 16 May for Atul Yadav"
```

1. **Claude parses** the prompt into structured booking parameters
2. **Scheduler waits** until 15 minutes before the Tatkal window, then pre-logs into IRCTC
3. **At window open** (10:00 AM IST for AC, 11:00 AM for non-AC), Playwright automates the booking
4. **CAPTCHA** is solved automatically (EasyOCR local → 2Captcha API → manual fallback)
5. **At payment**, the agent pauses for you to approve UPI / enter OTP

## Features

- **CAPTCHA retry loop** — up to 5 attempts with automatic refresh on failure
- **3-tier CAPTCHA solving** — EasyOCR (free) → 2Captcha (paid) → manual input
- **Anti-bot stealth** — masks WebDriver flag, spoofs plugins/languages, realistic delays
- **Pre-login strategy** — logs in 15 min early (community-tested sweet spot)
- **UPI-first payment** — fastest checkout, bypasses bank redirects
- **Screenshot on completion** — saves confirmation page for records
- **Booking CAPTCHA handling** — solves the second CAPTCHA that appears before payment

## Prerequisites

- Python 3.10+
- [IRCTC account](https://www.irctc.co.in) (Aadhaar-verified for Tatkal)
- [Anthropic API key](https://console.anthropic.com)
- Optional: [2Captcha API key](https://2captcha.com) (~$3 for 1000 solves)

## Setup

```bash
cd /path/to/irctc

python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Install Playwright browser
python -m playwright install chromium

# Configure credentials
cp .env.example .env
```

Edit `.env`:

```env
IRCTC_USERNAME=your_irctc_username
IRCTC_PASSWORD=your_irctc_password
ANTHROPIC_API_KEY=your_anthropic_api_key
TWO_CAPTCHA_API_KEY=your_2captcha_key    # Optional if using EasyOCR
UPI_ID=yourname@upi
```

Update passenger details in `config.py`:

```python
PASSENGERS = [
    {
        "name": "YOUR NAME",           # Exactly as on Aadhaar
        "age": 25,
        "gender": "M",                 # M / F / T
        "berth_preference": "LB",      # LB / MB / UB / SL / WS / NO
        "id_type": "AADHAAR",
        "id_number": "XXXXXXXXXXXX",
    }
]
```

## Usage

### Production (waits for Tatkal window)

```bash
python agent.py "Book 1 Tatkal AC 3-tier from Mumbai to Delhi on 16 May for Atul Yadav"
```

### Test Mode (book immediately)

```bash
python agent.py --now "Book 1 General sleeper from Pune to Goa on 20 May"
```

### Prompt Examples

```bash
python agent.py "Book Tatkal 3AC from New Delhi to Mumbai on 18 May for Rahul Sharma"
python agent.py "Book 1 Tatkal sleeper from Chennai to Bangalore on 20 May"
python agent.py "Book Tatkal 2AC on train 12301 from Delhi to Howrah on 22 May"
python agent.py "Book 2 Tatkal 3AC from Lucknow to Delhi on 25 May"
```

## Tatkal Window Times

| Class | Window Opens | Booking Day |
|-------|-------------|-------------|
| AC (1A, 2A, 3A, CC, EC, 3E) | 10:00 AM IST | 1 day before journey |
| Non-AC (SL, 2S) | 11:00 AM IST | 1 day before journey |

## CAPTCHA Strategy

The agent tries solvers in order:

| Solver | Cost | Accuracy | Speed |
|--------|------|----------|-------|
| EasyOCR (local) | Free | ~60-70% | Instant |
| 2Captcha API | ~$0.003/solve | ~95% | 10-20s |
| Manual (fallback) | Free | 100% | You type it |

If EasyOCR fails, it falls back to 2Captcha. If no API key is set, it opens the CAPTCHA image and prompts you to type it. Failed CAPTCHAs are retried up to 5 times.

## Project Structure

```
├── agent.py            # CLI + orchestrator
├── parser.py           # Claude API — prompt → structured params
├── scheduler.py        # Tatkal window timer (15 min pre-login)
├── irctc_browser.py    # Playwright automation with retry logic
├── captcha.py          # 3-tier CAPTCHA solver
├── config.py           # Credentials + passenger profiles
├── requirements.txt
├── .env.example
└── .gitignore
```

## Tips for Success

1. **Dry run first** — Use `--now` with General quota a day before to verify selectors
2. **Wired internet** — Use fiber/ethernet, not mobile data
3. **Phone ready** — Approve UPI within 60 seconds
4. **Aadhaar verified** — IRCTC mandates Aadhaar/DigiLocker for Tatkal (as of July 2025)
5. **Don't run multiple tabs** — IRCTC's anti-bot flags concurrent sessions
6. **Keep browser visible** — `HEADLESS = False` is required; IRCTC blocks headless browsers

## Known Limitations

- **IRCTC DOM changes** — selectors may need updating when IRCTC redesigns their site
- **OTP is manual** — payment OTP cannot be automated
- **Single session** — one booking at a time per IRCTC account

## Disclaimer

This tool is for personal use and educational purposes only. Use at your own risk and ensure compliance with IRCTC's terms of service.
