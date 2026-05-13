"""
IRCTC Tatkal Booking Agent
--------------------------
Usage:
    python agent.py "Book 1 Tatkal AC 3-tier from Mumbai to Delhi on 16 May"
    python agent.py --now "..."    # Skip scheduler, book immediately (for testing)
"""

import asyncio
import argparse
from datetime import date

from parser import parse_booking_prompt
from scheduler import wait_for_prelogin, wait_for_window
from irctc_browser import IRCTCSession


def print_booking_summary(booking: dict) -> None:
    print("\n" + "=" * 60)
    print("  BOOKING SUMMARY")
    print("=" * 60)
    for k, v in booking.items():
        print(f"  {k:<20}: {v}")
    print("=" * 60 + "\n")


async def run(prompt: str, skip_scheduler: bool = False) -> None:
    # 1. Parse natural language → structured booking
    print("[+] Parsing booking request...")
    booking = parse_booking_prompt(prompt, today=date.today())
    print_booking_summary(booking)

    # Validate config before waiting
    from config import IRCTC_USERNAME, IRCTC_PASSWORD
    if not IRCTC_USERNAME or not IRCTC_PASSWORD:
        print("[!] ERROR: Set IRCTC_USERNAME and IRCTC_PASSWORD in .env")
        return

    open_time = None
    if not skip_scheduler:
        # 2a. Wait until 15 min before window, then login
        open_time = await wait_for_prelogin(booking["journey_date"], booking["travel_class"])
    else:
        print("[!] --now flag set — skipping scheduler.")

    # 3. Browser automation
    async with IRCTCSession() as session:
        await session.login()

        # 2b. If scheduled, do final countdown after login
        if open_time is not None:
            await wait_for_window(open_time)

        await session.search_trains(booking)
        await session.select_train_and_class(booking)
        await session.fill_passengers(booking)
        await session.review_and_pay()


def main() -> None:
    parser = argparse.ArgumentParser(description="IRCTC Tatkal Booking Agent")
    parser.add_argument("prompt", help="Natural language booking request")
    parser.add_argument(
        "--now",
        action="store_true",
        help="Skip the scheduler and book immediately (for testing)",
    )
    args = parser.parse_args()

    asyncio.run(run(args.prompt, skip_scheduler=args.now))


if __name__ == "__main__":
    main()
