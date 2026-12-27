"""The waiting list behind the agent page: what to show, and what happens on Confirm."""

import os
from collections import Counter
from dataclasses import replace
from datetime import date, datetime
from types import SimpleNamespace

import httpx

from . import ai, store
from .rules import Flight, Option, recheck
from .suggest import suggest

ROW_FIELDS = (
    "booking_id", "lead_passenger_name", "party_size", "origin_airport", "destination_airport",
    "earliest_acceptable_departure", "cancellation_time", "cancelled_flight_no", "fare_class",
    "waiver_eligible", "onward_connection_flight_no", "travels_with_infant",
    "needs_wheelchair_assist", "agent_note",
)


class Refused(Exception):
    """Confirm was refused. The message is for the agent."""


def request_date() -> date:
    """The storm lists are from November 2026, so the date can be set to match them."""
    return date.fromisoformat(os.environ.get("REQUEST_DATE") or date.today().isoformat())


def seats_confirmed(confirmations: list[dict]) -> Counter:
    """Seats promised on this page, per flight. The flights table doesn't know about them yet."""
    count = Counter()
    for c in confirmations:
        for leg in c["flights"]:
            count[leg["flight"]] += leg["travelers"]
    return count


def seats_left(flights: list[Flight], confirmed: Counter) -> list[Flight]:
    left = []
    for f in flights:
        seats = max(0, f.open_seats - confirmed[f.flight_id])
        left.append(replace(f, open_seats=seats, adjacent_seats=min(f.adjacent_seats, seats)))
    return left


def problems(row: dict, result: dict, left: dict[str, Flight]) -> list[str]:
    """Why a saved suggestion can no longer be confirmed. Empty means it still holds."""
    if not result["suggestion"]:
        return []
    legs = result["suggestion"]["flights"]
    booking = store.to_booking(row)
    old = Option(tuple(
        (SimpleNamespace(flight_id=leg["flight"], departure_datetime=datetime.fromisoformat(leg["departs"])), leg["travelers"])
        for leg in legs
    ))
    found = recheck(booking, old, left)
    if not found:
        for leg in legs:
            block = left[leg["flight"]].adjacent_seats
            if leg["most_side_by_side"] >= leg["travelers"] > block:
                found.append(f"{leg['flight']}: only {block} seats side by side now, {leg['travelers']} needed")
    return found




def show_row(row: dict, saved: dict | None, flights: dict[str, Flight], confirmed: Counter) -> dict:
    shown = {k: row[k] for k in ROW_FIELDS}
    shown.update(suggestion_status=None, result=None, suggested_at=None, problems=[])
    if saved is None:
        shown["problems"] = ["No suggestion has been made yet"]
        return shown
    result = saved["result"]
    left = {f.flight_id: f for f in seats_left(list(flights.values()), confirmed)}
    shown.update(
        suggestion_status=result["suggestion_status"], result=result, suggested_at=saved["created_at"],
        problems=problems(row, result, left),
    )
    for leg in (result["suggestion"] or {"flights": []})["flights"]:
        now = flights.get(leg["flight"])
        if now:  # seat counts and status as they are now, not when the suggestion was made
            leg.update(open_seats=now.open_seats, most_side_by_side=now.adjacent_seats, status=now.flight_status)
        leg["confirmed_here"] = confirmed[leg["flight"]]
    return shown


def waiting() -> list[dict]:
    """Every booking not yet confirmed, newest cancellation first."""
    confirmations = store.get_confirmations()
    done = {c["booking_id"] for c in confirmations}
    confirmed = seats_confirmed(confirmations)
    flights = {f.flight_id: f for f in store.get_all_flights()}
    saved = store.get_suggestions()
    return [
        show_row(row, saved.get(row["booking_id"]), flights, confirmed)
        for row in store.get_booking_rows()
        if row["booking_id"] not in done
    ]


def one_waiting(booking_id: str) -> dict | None:
    return next((r for r in waiting() if r["booking_id"] == booking_id), None)


def new_suggestion(booking_id: str) -> dict | None:
    """Ask the model again, counting the seats already confirmed on this page."""
    booking = store.get_booking(booking_id)
    if booking is None:
        return None
    flights = store.get_flights(booking.origin, booking.destination)
    left = seats_left(flights, seats_confirmed(store.get_confirmations()))
    store.save_suggestions([suggest(booking, left, request_date(), ask=ai.ask_model)])
    return one_waiting(booking_id)


def confirm(booking_id: str, suggested_at: str, seconds_open: float | None) -> dict:
    """Record the agent's decision, after checking the seats again. Books nothing."""
    row = one_waiting(booking_id)
    if row is None:
        raise Refused("This booking is not on the waiting list. It may already be confirmed.")
    if row["suggested_at"] != suggested_at:
        raise Refused("The suggestion changed while you were looking at it. Check the new one.")
    if row["problems"]:
        raise Refused("; ".join(row["problems"]))
    result = row["result"]
    if not result["suggestion"]:
        raise Refused("No flight met the rules, so there is nothing to confirm.")
    try:
        return store.add_confirmation({
            "booking_id": booking_id,
            "suggestion_status": row["suggestion_status"],
            "flights": [
                {k: leg[k] for k in ("flight", "travelers", "departs", "arrives")}
                | {"includes_lead_passenger": i == 0}
                for i, leg in enumerate(result["suggestion"]["flights"])
            ],
            "agreed": result["agent_must_confirm"],
            "seconds_open": seconds_open,
        })
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 409:
            raise Refused("Another agent has just confirmed this booking.") from e
        raise


def confirmed_list() -> list[dict]:
    names = {r["booking_id"]: r["lead_passenger_name"] for r in store.get_booking_rows()}
    return [{**c, "lead_passenger_name": names.get(c["booking_id"])} for c in store.get_confirmations()]
