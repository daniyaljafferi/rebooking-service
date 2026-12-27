"""Flight, fare and party rules from SPEC.md. No AI and no network here.

Clause numbers refer to the Storm Travel Waiver Fare Rules Bulletin.
"Ours" marks a decision made in the spec, not in the bulletin.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta

WINDOW_START = date(2026, 11, 18)
WINDOW_END = date(2026, 11, 23)
WAIVER_LINE = "STORM WAIVER DEN NOV26"


@dataclass(frozen=True)
class Booking:
    confirmation_number: str
    party_size: int
    origin: str
    destination: str
    waiver_eligible: bool
    fare_class: str
    fare_paid_usd: float
    earliest_acceptable_departure: datetime
    children: int | None = None  # None: not known, the agent must check
    must_sit_together: bool = False
    land_before_hour: int | None = None  # local hour at the destination
    onward_flight: str | None = None
    agent_note: str | None = None


@dataclass(frozen=True)
class Flight:
    flight_id: str
    origin: str
    destination: str
    flight_status: str
    departure_datetime: datetime
    arrival_datetime: datetime
    open_seats: int
    adjacent_seats: int  # most open seats side by side
    fare_class_open: str
    open_fare_usd: float  # per person
    weather_risk: bool = False


@dataclass(frozen=True)
class Option:
    """One way to move the whole party: a list of (flight, travelers)."""

    legs: tuple[tuple[Flight, int], ...]

    @property
    def kind(self) -> str:
        return "together" if len(self.legs) == 1 else "split"

    @property
    def side_by_side(self) -> bool:
        """Everyone on one flight, in one block of seats."""
        return self.kind == "together" and self.legs[0][0].adjacent_seats >= self.legs[0][1]

    @property
    def last_arrival(self) -> datetime:
        return max(f.arrival_datetime for f, _ in self.legs)

    @property
    def arrival_gap(self):
        return self.last_arrival - min(f.arrival_datetime for f, _ in self.legs)


def why_not_valid(booking: Booking, flight: Flight) -> str | None:
    """Return the first rule the flight breaks, or None if it is valid."""
    if not WINDOW_START <= flight.departure_datetime.date() <= WINDOW_END:
        return "departs outside 18 to 23 November [2.1]"
    if (flight.origin, flight.destination) != (booking.origin, booking.destination):
        return "different airports [2.2]"
    if flight.flight_status.strip().lower() not in ("scheduled", "delayed"):
        return f"status is {flight.flight_status} [2.3]"
    if flight.departure_datetime < booking.earliest_acceptable_departure:
        return "departs before the passenger can travel [2.4]"
    return None


def lands_in_time(booking: Booking, flight: Flight) -> bool:
    """Keep an agent note such as 'Land before 9pm local'. [Ours]"""
    if booking.land_before_hour is None:
        return True
    same_day = flight.arrival_datetime.date() == flight.departure_datetime.date()
    return same_day and flight.arrival_datetime.hour < booking.land_before_hour


def valid_flights(booking: Booking, flights: list[Flight]) -> list[Flight]:
    """Valid flights with at least one open seat, earliest departure first."""
    found = [f for f in flights if f.open_seats > 0 and why_not_valid(booking, f) is None]
    return sorted(found, key=lambda f: (f.departure_datetime, f.flight_id))


def split_allowed(groups: tuple[int, int], party_size: int, children: int | None) -> bool:
    """Can the party form these groups with every child beside an adult? [Ours]

    children=None means the agent has not said. The split is then allowed, and
    the caller must ask the agent to confirm it.
    """
    if not children:
        return True
    adults = party_size - children
    if groups == (3, 1):
        return adults >= 2  # one adult flies alone, one stays with the children
    return adults >= 2 and children <= 2  # one adult in each pair


def best_split(valid: list[Flight], children: int | None) -> Option | None:
    """Best split for a party of four: 3+1 unless 2+2 lands everyone sooner. [Ours]"""

    def best(groups: tuple[int, int]) -> Option | None:
        if not split_allowed(groups, 4, children):
            return None
        big, small = groups
        options = [
            Option(((a, big), (b, small)))
            for a in valid
            for b in valid
            if a != b and a.open_seats >= big and b.open_seats >= small
        ]
        return min(options, key=lambda o: (o.last_arrival, o.arrival_gap), default=None)

    three_one, two_two = best((3, 1)), best((2, 2))
    if three_one and two_two:
        return two_two if two_two.last_arrival < three_one.last_arrival else three_one
    return three_one or two_two


def find_options(
    booking: Booking, flights: list[Flight], max_together: int = 5
) -> list[Option]:
    """Every option the family can choose from. Splits cover parties of four only. [Q5]"""
    valid = [f for f in valid_flights(booking, flights) if lands_in_time(booking, f)]
    one_flight = [Option(((f, booking.party_size),)) for f in valid if f.open_seats >= booking.party_size]
    options = one_flight[:max_together]
    # Never let the cut above hide the first flight that seats everyone side by side.
    beside = next((o for o in one_flight if o.side_by_side), None)
    if beside and beside not in options:
        options.append(beside)
    if booking.party_size == 4 and valid and valid[0].open_seats < 4:
        split = best_split(valid, booking.children)
        if split:
            options.append(split)
    return options


def three_together_splits(booking: Booking, flights: list[Flight], limit: int = 5) -> list[Option]:
    """Three side by side on the best flight, and the fourth on another valid flight.

    Applies to a party of four whose best available flight has a largest block of
    exactly three seats. Best available means the soonest valid flight with at
    least three open seats, unless all four can sit side by side on a flight that
    lands within 24 hours of it. An empty list means the rule doesn't apply.
    [Acceptance criteria]
    """
    if booking.party_size != 4 or not split_allowed((3, 1), 4, booking.children):
        return []
    valid = [f for f in valid_flights(booking, flights) if lands_in_time(booking, f)]
    best = next((f for f in valid if f.open_seats >= 3), None)
    if best is None or best.adjacent_seats != 3:
        return []
    if any(
        f.adjacent_seats >= 4 and f.arrival_datetime - best.arrival_datetime <= timedelta(hours=24)
        for f in valid
    ):
        return []
    splits = [Option(((best, 3), (f, 1))) for f in valid if f != best]
    return sorted(splits, key=lambda o: (o.arrival_gap, o.last_arrival))[:limit]


def fare_treatment(booking: Booking, flight: Flight, travelers: int) -> dict:
    if booking.waiver_eligible:
        return {
            "rule": "Section 3",
            "fare_difference_due_usd": 0.0,
            "refund_usd": 0.0,
            "change_fee_usd": 0.0,
            "booking_fare_carried_over_usd": booking.fare_paid_usd,
            "clauses": ["3.1", "3.2", "3.3", "3.4"],
        }
    # fare_paid_usd covers the whole booking and the open fare is per person. Our reading [Q1, Q3].
    share_paid = booking.fare_paid_usd / booking.party_size
    due = round(max(0.0, flight.open_fare_usd - share_paid) * travelers, 2)
    return {
        "rule": "Section 4",
        "fare_difference_due_usd": due,
        "change_fee_usd": None,  # the bulletin gives no amount [Q3]
        "clauses": ["4.1"],
    }


def draft_note(booking: Booking) -> str | None:
    """The waiver line, for eligible bookings only. [3.6, 4.4]"""
    return f"{WAIVER_LINE} {booking.confirmation_number}" if booking.waiver_eligible else None


def request_limit(
    booking: Booking,
    request_date: date,
    travel_date: date | None = None,
    origin: str | None = None,
    destination: str | None = None,
) -> tuple[str, bool] | None:
    """Return (limit hit, may we still show valid flights), or None if in scope."""
    if request_date > WINDOW_END:
        return "The request was made after 23 November [2.5].", False
    if (origin and origin != booking.origin) or (destination and destination != booking.destination):
        clause = "2.2, 2.5" if booking.waiver_eligible else "2.2, 4.3"
        return f"The request is for a different airport [{clause}].", True
    if travel_date and not WINDOW_START <= travel_date <= WINDOW_END:
        return "The requested travel date is outside 18 to 23 November [2.1, 2.5].", True
    return None


def recheck(booking: Booking, option: Option, latest: dict[str, Flight]) -> list[str]:
    """Problems found just before booking. An empty list means go ahead. [Ours]"""
    problems = []
    for old, travelers in option.legs:
        now = latest.get(old.flight_id)
        if now is None:
            problems.append(f"{old.flight_id} is no longer listed")
        elif reason := why_not_valid(booking, now):
            problems.append(f"{old.flight_id}: {reason}")
        elif now.departure_datetime != old.departure_datetime:
            problems.append(f"{old.flight_id}: departure time changed")
        elif now.open_seats < travelers:
            problems.append(f"{old.flight_id}: {now.open_seats} seats left, {travelers} needed")
    return problems
