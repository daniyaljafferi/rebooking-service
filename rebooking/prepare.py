"""Ask the model for a suggestion for every waiting booking, and save the answers.

    python -m rebooking.prepare          # only bookings without a suggestion
    python -m rebooking.prepare --all    # every waiting booking again

The free model takes up to a minute and allows 50 calls a day, so ten bookings
share one call. Agents then see every suggestion as soon as the page opens.
"""

import sys
from concurrent.futures import ThreadPoolExecutor

import httpx

from . import ai, store
from .desk import request_date, seats_confirmed, seats_left
from .suggest import choices, suggest

BATCH = 10
AT_ONCE = 4


def ask_batch(batch: list[tuple]) -> dict[str, tuple]:
    """{booking_id: answer}. Bookings the model failed on are left out."""
    try:
        answers = ai.ask_model_many(batch, timeout=240)
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as e:
        print(f"  one call failed: {type(e).__name__}", flush=True)
        return {}
    return {b.confirmation_number: a for (b, _), a in zip(batch, answers) if a}


def main() -> None:
    confirmations = store.get_confirmations()
    skip = {c["booking_id"] for c in confirmations}
    if "--all" not in sys.argv:
        skip |= set(store.get_suggestions())
    flights = seats_left(store.get_all_flights(), seats_confirmed(confirmations))
    left = {
        r["booking_id"]: store.to_booking(r) for r in store.get_booking_rows() if r["booking_id"] not in skip
    }

    def save(bookings, answers) -> None:
        def answer(booking, options):
            return answers[booking.confirmation_number]  # KeyError: the rules pick instead

        if bookings:
            store.save_suggestions([suggest(b, flights, request_date(), ask=answer) for b in bookings])

    by_model = 0
    for _ in range(2):  # a second try for bookings the model missed
        cases = [(b, options) for b in left.values() if (options := choices(b, flights))]
        batches = [cases[i:i + BATCH] for i in range(0, len(cases), BATCH)]
        with ThreadPoolExecutor(AT_ONCE) as pool:
            for answers in pool.map(ask_batch, batches):
                # Saved as each call returns, so stopping early loses nothing.
                save([left.pop(id) for id in answers], answers)
                by_model += len(answers)
                print(f"  {by_model} picked by the model", flush=True)
    save(list(left.values()), {})
    print(f"done: {by_model} picked by the model, {len(left)} by the rules or without a flight")


if __name__ == "__main__":
    main()
