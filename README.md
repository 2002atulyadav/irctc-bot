# IRCTC Tatkal Booking Agent

A single-prompt AI agent that automates Tatkal ticket booking on IRCTC. You describe what you need in plain English, and the agent handles login, train search, passenger details, CAPTCHA solving, and payment — timed to execute the moment the Tatkal window opens.

## How It Works

```
"Book 1 Tatkal AC 3-tier from Mumbai to Delhi on 16 May for Atul Yadav"
```

1. **Claude parses** the prompt into structured booking parameters (stations, date, class, quota, passengers)
2. **Scheduler waits** until 2 minutes before the Tatkal window, then pre-logs into IRCTC
3. **At window open** (10:00 AM IST for AC, 11:00 AM for non-AC), Playwright automates the entire booking flow
4. **2Captcha** solves the login CAPTCHA automatically
5. **At payment**, the agent pauses for you to approve UPI / enter OTP on your phone

## Prerequisites

- Python 3.10+
- An [IRCTC account](https://www.irctc.co.in)
- A [2Captcha API key](https://2captcha.com) (~$3 for 1000 solves)
- An [Anthropic API key](https://console.anthropic.com)

## Setup

```bash
# Clone and enter the project
cd /path/to/irctc

# Create virtual environment and install dependencies
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Install Playwright browser
python -m playwright install chromium

# Create your environment file
cp .env.example .env
```

Edit `.env` with your credentials:

```env
IRCTC_USERNAME=your_irctc_username
IRCTC_PASSWORD=your_irctc_password
TWO_CAPTCHA_API_KEY=your_2captcha_key
ANTHROPIC_API_KEY=your_anthropic_api_key
UPI_ID=yourname@upi
```

Update passenger details in `config.py`:

```python
PASSENGERS = [
    {
        "name": "YOUR NAME",           # As on Aadhaar / Railway ID
        "age": 25,
        "gender": "M",                 # M / F / T
        "berth_preference": "LB",      # LB / MB / UB / SL / WS / NO
        "id_type": "AADHAAR",
        "id_number": "XXXXXXXXXXXX",   # Required for Tatkal
    }
]
```

## Usage

### Production Mode (waits for Tatkal window)

```bash
python agent.py "Book 1 Tatkal AC 3-tier from Mumbai to Delhi on 16 May for Atul Yadav"
```

The agent will sleep until the Tatkal window opens, then execute the booking automatically.

### Test Mode (book immediately)

```bash
python agent.py --now "Book 1 General sleeper from Pune to Goa on 20 May"
```

Use `--now` with a General quota ticket to verify that selectors and login work before a real Tatkal run.

## Prompt Examples

```bash
# AC 3-tier Tatkal
python agent.py "Book Tatkal 3AC from New Delhi to Mumbai Central on 18 May for Rahul Sharma"

# Sleeper class
python agent.py "Book 1 Tatkal sleeper from Chennai to Bangalore on 20 May"

# Specific train
python agent.py "Book Tatkal 2AC on train 12301 from Delhi to Howrah on 22 May for 2 passengers"

# Multiple passengers (add profiles to config.py first)
python agent.py "Book 2 Tatkal AC 3-tier from Lucknow to Delhi on 25 May"
```

## Tatkal Window Times

| Class | Window Opens | Booking Day |
|-------|-------------|-------------|
| AC (1A, 2A, 3A, CC, EC, 3E) | 10:00 AM IST | 1 day before journey |
| Non-AC (SL, 2S) | 11:00 AM IST | 1 day before journey |

The agent logs in 2 minutes before the window and fires the search at the exact opening time.

## Project Structure

```
├── agent.py            # Main entry point — CLI + orchestrator
├── parser.py           # Claude API — natural language → structured params
├── scheduler.py        # Tatkal window timer with pre-login buffer
├── irctc_browser.py    # Playwright automation — login, search, fill, pay
├── captcha.py          # 2Captcha API integration
├── config.py           # Credentials + passenger profiles (reads from .env)
├── requirements.txt
├── .env.example
└── .gitignore
```

## Payment

The agent supports UPI and Net Banking. At the payment step, it pauses and prints:

```
============================================================
  ACTION REQUIRED: Enter OTP / approve payment in your UPI app.
  The agent will wait up to 3 minutes.
============================================================
```

Approve the payment on your phone, and the agent will detect the confirmation page and print your PNR.

## Known Limitations

- **IRCTC DOM changes**: IRCTC occasionally updates their website. If selectors break, you'll need to inspect the page and update `irctc_browser.py`.
- **Anti-bot detection**: IRCTC may detect automation. The agent runs in headed (non-headless) mode with a real user agent to reduce detection risk.
- **OTP is manual**: Payment OTP cannot be automated — you must approve it on your phone within 3 minutes.
- **Single session**: The agent runs one booking at a time.

## Tips for Success

1. **Do a dry run first** — Use `--now` with a General quota ticket a day before to verify login and selectors work.
2. **Stable internet** — Use a wired connection or strong WiFi during the Tatkal window.
3. **Keep your phone ready** — You'll need to approve UPI or enter OTP within ~60 seconds.
4. **Pre-fill config.py** — Double-check passenger names match your ID proof exactly.

## Disclaimer

This tool is for personal use only. Ensure you comply with IRCTC's terms of service. The authors are not responsible for any misuse, failed bookings, or account restrictions.
