"""Turn one cancelled booking into one suggestion for the agent."""

from dataclasses import replace
from datetime import date

from . import ai
from .rules import (
    Booking, Flight, Option, draft_note, fare_treatment, find_options, request_limit,
    three_together_splits, valid_flights,
)


def seating(flight: Flight, travelers: int) -> str:
    """What the seat counts prove, and nothing more. The data has no seat map."""
    if travelers == 1:
        return "One seat."
    block = flight.adjacent_seats
    if block >= travelers:
        return f"All {travelers} can sit side by side."
    if block == 1:
        return f"No two open seats are side by side, so all {travelers} sit apart."
    if travelers - block == 1:
        return f"{block} sit side by side and 1 sits apart. The one apart should be an adult."
    return (
        f"At most {block} sit side by side. Check the seat map for the other {travelers - block},"
        " and keep every child beside an adult."
    )


def show(booking: Booking, option: Option) -> dict:
    return {
        "kind": option.kind,
        "last_person_lands": option.last_arrival.isoformat(),
        "flights": [
            {
                "flight": f.flight_id,
                "travelers": n,
                "departs": f.departure_datetime.isoformat(),
                "arrives": f.arrival_datetime.isoformat(),
                "status": f.flight_status,
                "weather_risk": f.weather_risk,
                "open_seats": f.open_seats,
                "most_side_by_side": f.adjacent_seats,
                "seating": seating(f, n),
                "fare_class_open": f.fare_class_open,
                "fare": fare_treatment(booking, f, n),
            }
            for f, n in option.legs
        ],
    }


def handoff(booking: Booking, asked_for: str, limit: str) -> dict:
    return {
        "to": "Revenue Management",
        "status": "draft, not sent",
        "confirmation_number": booking.confirmation_number,
        "party_size": booking.party_size,
        "asked_for": asked_for,
        "limit": limit,
        "tell_passenger": "Nothing is booked yet, and approval is not guaranteed.",
    }


def to_confirm(booking: Booking, chosen: Option, split: Option | None) -> list[str]:
    items = ["The passenger accepts the flight", "The fare is explained and any charge is agreed"]
    if split or chosen.kind == "split":
        items.append("The party agrees to stay together or split, and to who flies on which flight")
    if booking.party_size > 1 and not chosen.side_by_side:
        if chosen.kind == "together":
            items.append("The party agrees to the seating, because they cannot all sit side by side")
        if booking.children is None:
            items.append("How many children are in the party, and that each is with an adult")
    if booking.onward_flight:
        items.append(f"The onward connection {booking.onward_flight}, which this service cannot check")
    if booking.agent_note:
        items.append(f"The note on the booking: {booking.agent_note}")
    items.append("The final booking and note are correct")
    return items


def choices(booking: Booking, flights: list[Flight]) -> list[Option]:
    """The options the model may pick from."""
    return three_together_splits(booking, flights) or find_options(booking, flights)


def suggest(
    booking: Booking,
    flights: list[Flight],
    request_date: date,
    children: int | None = None,
    travel_date: date | None = None,
    origin: str | None = None,
    destination: str | None = None,
    ask=ai.ask_model,
) -> dict:
    if children is not None:
        booking = replace(booking, children=children)
    asked_for = (
        f"{origin or booking.origin} to {destination or booking.destination}"
        f" on {travel_date or 'the next available date'}"
    )
    result = {
        "confirmation_number": booking.confirmation_number,
        "party_size": booking.party_size,
        "suggestion_status": "no_option_found",
        "suggestion": None,
        "handoff": None,
    }
    limit = request_limit(booking, request_date, travel_date, origin, destination)
    if limit:
        result["limit"] = limit[0]
        result["handoff"] = handoff(booking, asked_for, limit[0])
        if not limit[1]:
            return result

    options = find_options(booking, flights)
    if not options:
        result["handoff"] = result["handoff"] or handoff(booking, asked_for, "No flight works.")
        return result

    picked = ai.pick(booking, choices(booking, flights), ask)
    chosen = picked["option"]
    together = next((o for o in options if o.kind == "together"), None)
    beside = next((o for o in options if o.side_by_side), None)
    split = next((o for o in options if o.kind == "split"), None)

    result.update(
        suggestion_status="split_party_confirm" if chosen.kind == "split" else "ready_to_confirm",
        suggestion=show(booking, chosen),
        reason=picked["reason"],
        picked_by=picked["picked_by"],
        valid_flights_found=len(valid_flights(booking, flights)),
        draft_note=draft_note(booking),
        agent_must_confirm=to_confirm(booking, chosen, split),
        # The family chooses, so the agent sees the alternatives too [spec section 6].
        alternatives={
            "soonest_on_one_flight": show(booking, together) if together and together != chosen else None,
            "all_side_by_side": show(booking, beside) if beside and beside != chosen else None,
            "best_split": show(booking, split) if split and split != chosen else None,
        },
    )
    return result
