"""
Playwright automation layer for IRCTC website.
All browser interactions live here.

Optimized based on community-tested patterns:
- CAPTCHA retry loop (up to 5 attempts)
- Realistic human-like delays to avoid bot detection
- Pre-filled passenger data for speed
- UPI-first payment for fastest checkout
"""

import random
import asyncio
from datetime import datetime
from playwright.async_api import async_playwright, Page, BrowserContext

from config import (
    IRCTC_USERNAME, IRCTC_PASSWORD, PASSENGERS,
    SLOW_MO_MS, HEADLESS, PAYMENT_METHOD, UPI_ID,
)
from captcha import solve_image_captcha

IRCTC_HOME = "https://www.irctc.co.in/nget/train-search"

QUOTA_LABELS = {
    "TATKAL": "Tatkal",
    "PREMIUM_TATKAL": "Premium Tatkal",
    "GENERAL": "General",
}

MAX_CAPTCHA_RETRIES = 5


def _human_delay() -> float:
    """Random delay between 100-400ms to mimic human interaction."""
    return random.uniform(0.1, 0.4)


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
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-dev-shm-usage",
            ],
        )
        self.context = await self._browser.new_context(
            viewport={"width": 1366, "height": 768},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/125.0.0.0 Safari/537.36"
            ),
            locale="en-IN",
            timezone_id="Asia/Kolkata",
        )
        self.page = await self.context.new_page()

        # Stealth: mask webdriver and automation signals
        await self.page.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
            Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
            Object.defineProperty(navigator, 'languages', {get: () => ['en-IN', 'en-US', 'en']});
            window.chrome = { runtime: {} };
        """)
        return self

    async def __aexit__(self, *_):
        if self._browser:
            await self._browser.close()
        if self._pw:
            await self._pw.stop()

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #

    async def _wait_and_click(self, selector: str, timeout: int = 10_000) -> None:
        el = self.page.locator(selector)
        await el.wait_for(state="visible", timeout=timeout)
        await asyncio.sleep(_human_delay())
        await el.click()

    async def _wait_and_fill(self, selector: str, value: str, timeout: int = 10_000) -> None:
        el = self.page.locator(selector)
        await el.wait_for(state="visible", timeout=timeout)
        await asyncio.sleep(_human_delay())
        await el.fill(value)

    async def _safe_click(self, selector: str) -> bool:
        """Click if element exists, return whether it was clicked."""
        try:
            el = self.page.locator(selector)
            if await el.is_visible():
                await el.click()
                return True
        except Exception:
            pass
        return False

    # ------------------------------------------------------------------ #
    # Login with CAPTCHA retry
    # ------------------------------------------------------------------ #

    async def login(self) -> None:
        print("[+] Navigating to IRCTC...")
        await self.page.goto(IRCTC_HOME, wait_until="networkidle", timeout=30_000)
        await asyncio.sleep(1)

        # Dismiss any popups/alerts
        await self._safe_click("button:has-text('OK')")
        await self._safe_click("button.btn-primary")

        # Open login dialog
        await self._wait_and_click("a.search_btn.loginText, a:has-text('LOGIN')")
        await self.page.wait_for_selector("input#userId", timeout=10_000)

        for attempt in range(1, MAX_CAPTCHA_RETRIES + 1):
            print(f"[+] Login attempt {attempt}/{MAX_CAPTCHA_RETRIES}...")

            await self._wait_and_fill("input#userId", IRCTC_USERNAME)
            await asyncio.sleep(_human_delay())
            await self._wait_and_fill("input#pwd", IRCTC_PASSWORD)

            # Solve CAPTCHA
            captcha_img = self.page.locator("app-captcha img.captcha-img, app-captcha img")
            await captcha_img.wait_for(timeout=8_000)
            await asyncio.sleep(0.5)
            img_bytes = await captcha_img.screenshot()

            answer = solve_image_captcha(img_bytes, case_sensitive=True)
            print(f"[+] CAPTCHA answer: {answer}")
            await self._wait_and_fill("input#captcha", answer)

            await asyncio.sleep(_human_delay())
            await self._wait_and_click("button.search_btn.train_Search, button:has-text('SIGN IN')")

            # Check for success or CAPTCHA error
            try:
                # Wait for either login success or error message
                result = await self.page.wait_for_selector(
                    "span.loginName, span.welcome-user, .loginError, .alert-danger, app-login .error",
                    timeout=8_000,
                )
                result_text = await result.inner_text()

                if "invalid" in result_text.lower() or "captcha" in result_text.lower():
                    print(f"[!] CAPTCHA/login failed: {result_text.strip()}")
                    # Refresh CAPTCHA for next attempt
                    await self._safe_click("app-captcha .refresh, app-captcha img")
                    await asyncio.sleep(1)
                    continue
                else:
                    print(f"[+] Logged in successfully as {result_text.strip()}.")
                    return

            except Exception:
                # Check if we actually logged in (header might have changed)
                if await self.page.locator("span.loginName, span.welcome-user").is_visible():
                    print("[+] Logged in successfully.")
                    return
                print(f"[!] Login attempt {attempt} — uncertain result, retrying...")
                await self._safe_click("app-captcha .refresh")
                await asyncio.sleep(1)

        raise RuntimeError(f"Login failed after {MAX_CAPTCHA_RETRIES} CAPTCHA attempts")

    # ------------------------------------------------------------------ #
    # Train Search
    # ------------------------------------------------------------------ #

    async def search_trains(self, booking: dict) -> None:
        from_st = booking["from_station"]
        to_st = booking["to_station"]
        print(f"[+] Searching: {from_st} → {to_st} on {booking['journey_date']}")

        # Ensure we're on the search page
        if "train-search" not in self.page.url:
            await self.page.goto(IRCTC_HOME, wait_until="networkidle", timeout=20_000)
            await asyncio.sleep(1)

        # From station
        await self._fill_station("p-autocomplete#origin input, input[aria-controls='pr_id_1_list']", from_st)
        await asyncio.sleep(0.5)

        # To station
        await self._fill_station("p-autocomplete#destination input, input[aria-controls='pr_id_2_list']", to_st)
        await asyncio.sleep(0.5)

        # Date
        await self._set_journey_date(booking["journey_date"])
        await asyncio.sleep(0.3)

        # Class dropdown
        travel_class = booking["travel_class"]
        class_dropdown = self.page.locator("p-dropdown#journeyClass, p-dropdown[formcontrolname='journeyClass']")
        await class_dropdown.click()
        await asyncio.sleep(0.3)
        await self.page.locator(f"li:has-text('{travel_class}'), p-dropdownitem:has-text('{travel_class}')").first.click()
        await asyncio.sleep(0.3)

        # Quota dropdown
        quota_label = QUOTA_LABELS.get(booking["quota"], "Tatkal")
        quota_dropdown = self.page.locator("p-dropdown#journeyQuota, p-dropdown[formcontrolname='journeyQuota']")
        await quota_dropdown.click()
        await asyncio.sleep(0.3)
        await self.page.locator(f"li:has-text('{quota_label}'), p-dropdownitem:has-text('{quota_label}')").first.click()
        await asyncio.sleep(0.3)

        # Accessibility checkbox (if visible — "Person with Disability" / "Flexible With Date")
        await self._safe_click("p-checkbox[inputid='divConc498']")

        # Search
        await self._wait_and_click(
            "button.search_btn.train_Search, button:has-text('Search'), button[type='submit']"
        )

        # Wait for results
        await self.page.wait_for_selector(
            "app-train-list, .train-list, .bull-back",
            timeout=30_000,
        )
        print("[+] Train list loaded.")

    async def _fill_station(self, selector: str, station: str) -> None:
        input_el = self.page.locator(selector).first
        await input_el.click()
        await asyncio.sleep(0.2)
        await input_el.fill("")
        await asyncio.sleep(0.1)

        # Type station name character by character for autocomplete to trigger
        for char in station[:4]:
            await input_el.press(char)
            await asyncio.sleep(0.08)

        # Wait for dropdown suggestions
        await self.page.wait_for_selector(
            "ul.ui-autocomplete-items li, .ng-option, p-autocomplete-panel li",
            timeout=5_000,
        )
        await asyncio.sleep(0.3)

        # Click first matching suggestion
        first_option = self.page.locator(
            "ul.ui-autocomplete-items li, .ng-option, p-autocomplete-panel li"
        ).first
        await first_option.click()

    async def _set_journey_date(self, date_str: str) -> None:
        dt = datetime.strptime(date_str, "%Y-%m-%d")

        # Click date input to open calendar
        date_input = self.page.locator("p-calendar input, input[name='jDate']").first
        await date_input.click()
        await asyncio.sleep(0.3)

        # Navigate calendar to correct month/year
        target_month = dt.strftime("%B")  # e.g. "May"
        target_year = str(dt.year)

        for _ in range(12):
            header = await self.page.locator(
                ".ui-datepicker-title, .p-datepicker-title"
            ).first.inner_text()
            if target_month.lower() in header.lower() and target_year in header:
                break
            await self._wait_and_click(
                ".ui-datepicker-next, .p-datepicker-next-icon, button[data-pc-section='nextbutton']"
            )
            await asyncio.sleep(0.3)

        # Click the day
        day = str(dt.day)
        day_cells = self.page.locator(
            f"td:not(.ui-datepicker-other-month) a:has-text('{day}'), "
            f"td:not(.p-datepicker-other-month) span:has-text('{day}')"
        )
        # Match exact day number
        for i in range(await day_cells.count()):
            cell_text = (await day_cells.nth(i).inner_text()).strip()
            if cell_text == day:
                await day_cells.nth(i).click()
                break

    # ------------------------------------------------------------------ #
    # Train & Class Selection
    # ------------------------------------------------------------------ #

    async def select_train_and_class(self, booking: dict) -> None:
        train_no = booking.get("train_number")
        travel_class = booking["travel_class"]

        if train_no:
            print(f"[+] Looking for train {train_no}...")
            train_row = self.page.locator(f".train-list .train-row:has-text('{train_no}'), app-train-avl-enq:has-text('{train_no}')").first
        else:
            print("[+] No train specified — picking first available.")
            train_row = self.page.locator(".train-list .train-row, app-train-avl-enq").first

        await train_row.scroll_into_view_if_needed()
        await asyncio.sleep(0.3)

        # Click the availability cell for the desired class
        class_cell = train_row.locator(f".cls-type:has-text('{travel_class}'), td:has-text('{travel_class}')").first
        await class_cell.click()
        await asyncio.sleep(0.5)

        # Wait for availability info, then click "Book Now"
        book_btn = self.page.locator("button:has-text('Book Now')").first
        await book_btn.wait_for(state="visible", timeout=10_000)
        await asyncio.sleep(_human_delay())
        await book_btn.click()

        await self.page.wait_for_selector(
            "app-passenger, app-passenger-page, .passenger-info",
            timeout=15_000,
        )
        print("[+] Passenger page loaded.")

    # ------------------------------------------------------------------ #
    # Passenger Details
    # ------------------------------------------------------------------ #

    async def fill_passengers(self, booking: dict) -> None:
        num = min(booking.get("num_passengers", 1), len(PASSENGERS))
        print(f"[+] Filling details for {num} passenger(s)...")

        for i in range(num):
            p = PASSENGERS[i]

            # Add passenger row if needed (first row already exists)
            if i > 0:
                await self._safe_click("span:has-text('+ Add Passenger'), button:has-text('Add Passenger')")
                await asyncio.sleep(0.5)

            # Name
            name_inputs = self.page.locator("input[formcontrolname='passengerName'], input[placeholder*='Name']")
            await name_inputs.nth(i).fill(p["name"])
            await asyncio.sleep(_human_delay())

            # Age
            age_inputs = self.page.locator("input[formcontrolname='passengerAge'], input[placeholder*='Age']")
            await age_inputs.nth(i).fill(str(p["age"]))
            await asyncio.sleep(_human_delay())

            # Gender
            gender_selects = self.page.locator("select[formcontrolname='passengerGender'], select.gender-select")
            await gender_selects.nth(i).select_option(p["gender"])
            await asyncio.sleep(_human_delay())

            # Berth preference
            berth_selects = self.page.locator("select[formcontrolname='passengerBerthChoice'], select.berth-select")
            if await berth_selects.nth(i).is_visible():
                await berth_selects.nth(i).select_option(p["berth_preference"])

            # ID proof (required for Tatkal)
            if booking["quota"] in ("TATKAL", "PREMIUM_TATKAL"):
                id_selects = self.page.locator("select[formcontrolname='passengerIdType']")
                if await id_selects.count() > i:
                    await id_selects.nth(i).select_option(label=p["id_type"])
                    await asyncio.sleep(_human_delay())

                id_inputs = self.page.locator("input[formcontrolname='passengerIdNo']")
                if await id_inputs.count() > i:
                    await id_inputs.nth(i).fill(p["id_number"])

        # Mobile number (if visible)
        mobile_input = self.page.locator("input[formcontrolname='mobileNumber'], input#mobileNumber")
        if await mobile_input.is_visible():
            from config import IRCTC_USERNAME
            await mobile_input.fill(IRCTC_USERNAME)

        # "Book only if confirmed berths are allotted" — check to avoid RAC/WL
        await self._safe_click("input#autoUpgradation, p-checkbox[inputid='autoUpgradation']")

        # Agree to terms if checkbox exists
        await self._safe_click("input#agreeTerms, p-checkbox[inputid='agreeTerms']")

        print("[+] Passenger details filled.")

    # ------------------------------------------------------------------ #
    # Review & Payment
    # ------------------------------------------------------------------ #

    async def review_and_pay(self) -> None:
        # CAPTCHA may appear again before payment
        captcha = self.page.locator("app-captcha img.captcha-img, app-captcha img")
        if await captcha.is_visible():
            print("[+] Booking CAPTCHA detected — solving...")
            for attempt in range(MAX_CAPTCHA_RETRIES):
                img_bytes = await captcha.screenshot()
                answer = solve_image_captcha(img_bytes, case_sensitive=True)
                await self._wait_and_fill("input#captcha, input[formcontrolname='captcha']", answer)
                await asyncio.sleep(_human_delay())
                await self._wait_and_click("button:has-text('Continue'), button:has-text('Submit')")
                await asyncio.sleep(2)
                if not await self.page.locator(".captcha-error, .alert-danger:has-text('captcha')").is_visible():
                    break
                print(f"[!] Booking CAPTCHA retry {attempt + 1}...")
                await self._safe_click("app-captcha .refresh")
                await asyncio.sleep(1)

        # Continue to payment
        await self._safe_click("button:has-text('Continue')")
        await self.page.wait_for_selector(
            "app-payment-options, app-payment, .payment-options",
            timeout=20_000,
        )
        print("[+] Payment page loaded.")

        await self._pay()

    async def _pay(self) -> None:
        print(f"[+] Selecting payment method: {PAYMENT_METHOD}")

        if PAYMENT_METHOD == "UPI":
            # UPI is fastest — no redirects to bank site
            await self._safe_click("label:has-text('UPI'), div:has-text('BHIM')")
            await asyncio.sleep(0.5)

            upi_input = self.page.locator("input[placeholder*='UPI'], input[formcontrolname='upiId']")
            if await upi_input.is_visible() and UPI_ID:
                await upi_input.fill(UPI_ID)
                await asyncio.sleep(_human_delay())

            await self._safe_click("button:has-text('Pay'), button:has-text('Submit')")

        elif PAYMENT_METHOD == "NETBANKING":
            await self._safe_click("label:has-text('Net Banking'), div:has-text('Net Banking')")
            await asyncio.sleep(0.5)
            await self._safe_click("button:has-text('Pay'), button:has-text('Make Payment')")

        else:
            print(f"[!] {PAYMENT_METHOD} not auto-handled — complete manually in the browser window.")
            return

        print("\n" + "=" * 60)
        print("  ACTION REQUIRED: Approve payment / enter OTP")
        print("  The agent will wait up to 3 minutes.")
        print("=" * 60 + "\n")

        # Wait for booking confirmation
        try:
            await self.page.wait_for_selector(
                "app-booking-confirmation, text=PNR, .booking-confirmation",
                timeout=180_000,
            )
            # Extract PNR
            pnr_el = self.page.locator("text=/\\d{10}/").first
            pnr = await pnr_el.inner_text() if await pnr_el.is_visible() else "see browser"
            print(f"\n{'=' * 60}")
            print(f"  TICKET BOOKED! PNR: {pnr}")
            print(f"{'=' * 60}\n")

            # Screenshot for records
            await self.page.screenshot(path="booking_confirmation.png", full_page=True)
            print("[+] Screenshot saved: booking_confirmation.png")

        except Exception:
            print("[!] Booking confirmation not detected — check the browser window.")
            await self.page.screenshot(path="booking_status.png", full_page=True)
            print("[+] Current page screenshot saved: booking_status.png")
