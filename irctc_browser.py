"""
Playwright automation layer for IRCTC website.
All browser interactions live here.
"""

import re
import time
import asyncio
from datetime import datetime
from playwright.async_api import async_playwright, Page, BrowserContext

from config import IRCTC_USERNAME, IRCTC_PASSWORD, PASSENGERS, SLOW_MO_MS, HEADLESS
from captcha import solve_image_captcha

IRCTC_HOME = "https://www.irctc.co.in/nget/train-search"

# Class code → display label mapping for dropdowns
CLASS_LABELS = {
    "1A": "First AC (1A)",
    "2A": "Second AC (2A)",
    "3A": "Third AC (3A)",
    "SL": "Sleeper (SL)",
    "CC": "Chair Car (CC)",
    "2S": "Second Sitting (2S)",
    "EC": "Executive Chair Car (EC)",
    "3E": "Third AC Economy (3E)",
}

QUOTA_LABELS = {
    "TATKAL": "Tatkal",
    "PREMIUM_TATKAL": "Premium Tatkal",
    "GENERAL": "General",
}


class IRCTCSession:
    def __init__(self):
        self._pw = None
        self._browser = None
        self.context: BrowserContext | None = None
        self.page: Page | None = None

    async def __aenter__(self):
        self._pw = await async_playwright().start()
        self._browser = await self._pw.chromium.launch(
            headless=HEADLESS,
            slow_mo=SLOW_MO_MS,
            args=["--disable-blink-features=AutomationControlled"],
        )
        self.context = await self._browser.new_context(
            viewport={"width": 1280, "height": 900},
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
        )
        self.page = await self.context.new_page()
        # Mask webdriver flag
        await self.page.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )
        return self

    async def __aexit__(self, *_):
        if self._browser:
            await self._browser.close()
        if self._pw:
            await self._pw.stop()

    # ------------------------------------------------------------------ #
    # Login
    # ------------------------------------------------------------------ #

    async def login(self) -> None:
        print("[+] Navigating to IRCTC login...")
        await self.page.goto(IRCTC_HOME, wait_until="networkidle")

        # Click login button in header
        await self.page.click("a.search_btn.loginText")
        await self.page.wait_for_selector("input#userId", timeout=10_000)

        await self.page.fill("input#userId", IRCTC_USERNAME)
        await self.page.fill("input#pwd", IRCTC_PASSWORD)

        # Solve CAPTCHA
        await self._solve_login_captcha()

        await self.page.click("button.search_btn")
        # Wait for login confirmation (header changes to show username)
        await self.page.wait_for_selector("span.loginName", timeout=15_000)
        print("[+] Logged in successfully.")

    async def _solve_login_captcha(self) -> None:
        captcha_img = self.page.locator("app-captcha img")
        await captcha_img.wait_for(timeout=5_000)
        img_bytes = await captcha_img.screenshot()
        print("[+] Solving login CAPTCHA via 2Captcha...")
        answer = solve_image_captcha(img_bytes, case_sensitive=True)
        print(f"[+] CAPTCHA answer: {answer}")
        await self.page.fill("input#captcha", answer)

    # ------------------------------------------------------------------ #
    # Train Search
    # ------------------------------------------------------------------ #

    async def search_trains(self, booking: dict) -> None:
        print(f"[+] Searching: {booking['from_station']} → {booking['to_station']} on {booking['journey_date']}")

        # From station
        await self._fill_station("input[placeholder='From']", booking["from_station"])
        await asyncio.sleep(0.5)
        # To station
        await self._fill_station("input[placeholder='To']", booking["to_station"])
        await asyncio.sleep(0.5)

        # Date picker
        await self._set_journey_date(booking["journey_date"])

        # Quota dropdown
        quota_label = QUOTA_LABELS.get(booking["quota"], "Tatkal")
        await self.page.select_option("select#journeyQuota", label=quota_label)

        # Search
        await self.page.click("button.search_btn")
        await self.page.wait_for_selector("app-train-list", timeout=20_000)
        print("[+] Train list loaded.")

    async def _fill_station(self, selector: str, station: str) -> None:
        await self.page.click(selector)
        await self.page.fill(selector, station)
        await self.page.wait_for_selector(".ng-option", timeout=5_000)
        await self.page.locator(".ng-option").first.click()

    async def _set_journey_date(self, date_str: str) -> None:
        # IRCTC date input is a custom datepicker — easiest to set via JS
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        formatted = dt.strftime("%d/%m/%Y")
        await self.page.evaluate(
            f"""
            const input = document.querySelector('p-calendar input');
            const nativeInputValueSetter = Object.getOwnPropertyDescriptor(
                window.HTMLInputElement.prototype, 'value').set;
            nativeInputValueSetter.call(input, '{formatted}');
            input.dispatchEvent(new Event('input', {{ bubbles: true }}));
            """
        )
        # Close calendar if open
        await self.page.keyboard.press("Escape")

    # ------------------------------------------------------------------ #
    # Train & Class Selection
    # ------------------------------------------------------------------ #

    async def select_train_and_class(self, booking: dict) -> None:
        train_no = booking.get("train_number")
        travel_class = booking["travel_class"]

        if train_no:
            print(f"[+] Looking for train {train_no}...")
            row = self.page.locator(f"text={train_no}").first
            await row.scroll_into_view_if_needed()
        else:
            # Pick first available train
            print("[+] No train specified — picking first available.")
            row = self.page.locator("app-train-avl-enq").first

        # Click the class cell that is available
        class_cell = row.locator(f"text={travel_class}").first
        await class_cell.click()
        print(f"[+] Selected class {travel_class}.")

        # Book Now button
        await self.page.click("button:has-text('Book Now')")
        await self.page.wait_for_selector("app-passenger-page", timeout=15_000)
        print("[+] Passenger page loaded.")

    # ------------------------------------------------------------------ #
    # Passenger Details
    # ------------------------------------------------------------------ #

    async def fill_passengers(self, booking: dict) -> None:
        num = booking.get("num_passengers", 1)
        print(f"[+] Filling details for {num} passenger(s)...")

        for i in range(num):
            p = PASSENGERS[i] if i < len(PASSENGERS) else PASSENGERS[-1]
            idx = i  # 0-based

            # Add passenger row if needed (first row is already there)
            if i > 0:
                await self.page.click("button:has-text('Add Passenger')")
                await asyncio.sleep(0.3)

            base = f"app-passenger-input:nth-child({i + 1}) "

            await self.page.fill(f"{base}input[placeholder='Name']", p["name"])
            await self.page.fill(f"{base}input[placeholder='Age']", str(p["age"]))
            await self.page.select_option(f"{base}select.gender-select", p["gender"])
            await self.page.select_option(f"{base}select.berth-select", p["berth_preference"])

            # Tatkal requires ID proof
            if booking["quota"] in ("TATKAL", "PREMIUM_TATKAL"):
                await self.page.select_option(f"{base}select.id-type", p["id_type"])
                await self.page.fill(f"{base}input[placeholder='ID Number']", p["id_number"])

        print("[+] Passenger details filled.")

    # ------------------------------------------------------------------ #
    # Review & Payment
    # ------------------------------------------------------------------ #

    async def review_and_pay(self) -> None:
        # Agree to terms
        terms_cb = self.page.locator("input[type='checkbox']#agreeTerms")
        if await terms_cb.is_visible():
            await terms_cb.check()

        # Continue to payment
        await self.page.click("button:has-text('Continue')")
        await self.page.wait_for_selector("app-payment", timeout=15_000)
        print("[+] Payment page loaded.")

        await self._pay()

    async def _pay(self) -> None:
        from config import PAYMENT_METHOD, UPI_ID

        print(f"[+] Selecting payment method: {PAYMENT_METHOD}")

        if PAYMENT_METHOD == "UPI":
            await self.page.click("label:has-text('UPI')")
            await asyncio.sleep(0.3)
            await self.page.fill("input[placeholder*='UPI']", UPI_ID)
            await self.page.click("button:has-text('Pay')")
        elif PAYMENT_METHOD == "NETBANKING":
            await self.page.click("label:has-text('Net Banking')")
            await self.page.click("button:has-text('Pay')")
        else:
            print("[!] Payment method not auto-handled — complete manually in browser.")
            return

        # OTP pause — user must enter OTP on their phone/bank page
        print("\n" + "=" * 60)
        print("  ACTION REQUIRED: Enter OTP / approve payment in your UPI app.")
        print("  The agent will wait up to 3 minutes.")
        print("=" * 60 + "\n")

        # Wait for booking confirmation page
        try:
            await self.page.wait_for_selector(
                "app-booking-confirmation, text=PNR",
                timeout=180_000,
            )
            pnr_el = self.page.locator("text=/\\d{10}/").first
            pnr = await pnr_el.inner_text() if await pnr_el.is_visible() else "Unknown"
            print(f"\n[✓] TICKET BOOKED! PNR: {pnr}")
        except Exception:
            print("[!] Booking confirmation not detected — check the browser window.")
