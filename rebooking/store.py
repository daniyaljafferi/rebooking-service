"""Read and write the two Supabase tables. Needs the secret key: the tables are closed to everyone else."""

import os
import re
from datetime import datetime

import httpx

from .rules import Booking, Flight

BOOKINGS = "cancelled_bookings"
FLIGHTS = "flight_seat_availability"
NUMBERS = {"two": 2, "three": 3, "four": 4}


def request(method: str, table: str, **kwargs):
    response = httpx.request(
        method,
        f"{os.environ['SUPABASE_URL'].rstrip('/')}/rest/v1/{table}",
        headers={"apikey": os.environ["SUPABASE_SECRET_KEY"], **kwargs.pop("headers", {})},
        timeout=30,
        **kwargs,
    )
    response.raise_for_status()
    return response.json() if response.content else None


def children_in(note: str) -> int | None:
    found = re.search(r"\b(one|two|three|four|\d) child(?:ren)?\b", note, re.I)
    if not found:
        return None
    word = found[1].lower()
    return 1 if word == "one" else NUMBERS.get(word) or int(word)


def land_before(note: str) -> int | None:
    """'Land before 9pm local.' gives 21."""
    found = re.search(r"land before (\d{1,2})\s*(am|pm)", note, re.I)
    return int(found[1]) % 12 + (12 if found[2].lower() == "pm" else 0) if found else None


def to_booking(row: dict) -> Booking:
    note = row["agent_note"] or ""
    return Booking(
        confirmation_number=row["booking_id"],
        party_size=int(row["party_size"]),
        origin=row["origin_airport"],
        destination=row["destination_airport"],
        waiver_eligible=row["waiver_eligible"] in (True, "true"),
        fare_class=row["fare_class"],
        fare_paid_usd=float(row["fare_paid_usd"]),
        earliest_acceptable_departure=datetime.fromisoformat(row["earliest_acceptable_departure"]),
        children=children_in(note),
        must_sit_together="must sit together" in note.lower(),
        land_before_hour=land_before(note),
        onward_flight=row["onward_connection_flight_no"] or None,
        agent_note=note or None,
    )


def to_flight(row: dict) -> Flight:
    return Flight(
        flight_id=row["flight_no"],
        origin=row["origin_airport"],
        destination=row["destination_airport"],
        flight_status=row["flight_status"],
        departure_datetime=datetime.fromisoformat(row["departure_datetime"]),
        arrival_datetime=datetime.fromisoformat(row["arrival_datetime"]),
        open_seats=int(row["open_seats_total"]),
        adjacent_seats=int(row["open_seats_adjacent_max"]),
        fare_class_open=row["fare_class_open"],
        open_fare_usd=float(row["base_fare_usd"]),
        weather_risk=row["weather_risk_flag"] in (True, "true"),
    )


def get_booking(booking_id: str) -> Booking | None:
    rows = request("GET", BOOKINGS, params={"booking_id": f"eq.{booking_id}"})
    return to_booking(rows[0]) if rows else None


def get_flights(origin: str, destination: str) -> list[Flight]:
    rows = request(
        "GET", FLIGHTS,
        params={"origin_airport": f"eq.{origin}", "destination_airport": f"eq.{destination}"},
    )
    return [to_flight(r) for r in rows]
