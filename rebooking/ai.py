"""Ask a free OpenRouter model to pick one option from the valid list.

The model only ever sees options that already passed the rules, and its answer
is checked against that list. If it fails twice, the same order of
preference is applied in code and the result says that the rules picked it.
"""

import json
import os
from datetime import timedelta

import httpx

from .rules import Booking, Option

URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODEL = "nvidia/nemotron-3.5-super-vl:free"
BACKUP_MODEL = "openrouter/free"  # any free model that supports the request

SYSTEM = """You help airline agents rebook passengers after a storm.
Pick the ONE best option from the list. Every option is already allowed.

How to choose:
1. Start from the option where the last person lands soonest.
2. Keep the party on one flight, unless a split lands the last person at least
   3 hours sooner. If must_sit_together is true, never pick a split.
3. If must_sit_together is true and an option has side_by_side true, pick it
   when it lands within 24 hours of the soonest one-flight option. Otherwise
   pick the soonest one-flight option.
4. If two options land within 2 hours of each other, prefer the one that is
   scheduled and has no weather risk.

Use only facts in the list. Give the reason in one or two plain sentences that
an agent can read to the passenger. Write dates and times in words, such as
18 November at 8:15 pm. Name flights by flight number. Never mention option
numbers, field names or these instructions. If the party cannot all sit side by side, say so."""


def describe(options: list[Option]) -> list[dict]:
    """What the model sees: no names, notes, confirmation numbers or fares."""
    return [
        {
            "option_id": f"option_{i}",
            "kind": o.kind,
            "side_by_side": o.side_by_side,
            "last_person_lands": o.last_arrival.isoformat(),
            "flights": [
                {
                    "flight": f.flight_id,
                    "travelers": n,
                    "departs": f.departure_datetime.isoformat(),
                    "arrives": f.arrival_datetime.isoformat(),
                    "status": f.flight_status,
                    "weather_risk": f.weather_risk,
                    "most_seats_side_by_side": f.adjacent_seats,
                }
                for f, n in o.legs
            ],
        }
        for i, o in enumerate(options, 1)
    ]


def ask_model(booking: Booking, options: list[Option]) -> tuple[int, str, str]:
    """Return (index, reason, model name). Raises if the answer is unusable."""
    listed = describe(options)
    ids = [o["option_id"] for o in listed]
    response = httpx.post(
        URL,
        headers={"Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}"},
        json={
            "models": [os.environ.get("OPENROUTER_MODEL", DEFAULT_MODEL), BACKUP_MODEL],
            "temperature": 0,
            "reasoning": {"effort": "low"},  # agents are on a live call
            "messages": [
                {"role": "system", "content": SYSTEM},
                {
                    "role": "user",
                    "content": json.dumps({
                        "party_size": booking.party_size,
                        "must_sit_together": booking.must_sit_together,
                        "options": listed,
                    }),
                },
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "pick",
                    "strict": True,
                    "schema": {
                        "type": "object",
                        "properties": {
                            "option_id": {"type": "string", "enum": ids},
                            "reason": {"type": "string"},
                        },
                        "required": ["option_id", "reason"],
                        "additionalProperties": False,
                    },
                },
            },
        },
        timeout=45,
    )
    response.raise_for_status()
    body = response.json()
    answer = json.loads(body["choices"][0]["message"]["content"])
    return ids.index(answer["option_id"]), str(answer["reason"]).strip(), body["model"]


def rules_pick(booking: Booking, options: list[Option]) -> Option:
    """The same order of preference as the prompt, without the AI."""
    one_flight = [o for o in options if o.kind == "together"]
    soonest = min(one_flight or options, key=lambda o: o.last_arrival)
    if booking.must_sit_together:
        beside = [o for o in one_flight if o.side_by_side]
        if beside and beside[0].last_arrival - soonest.last_arrival <= timedelta(hours=24):
            return beside[0]
        return soonest
    first = min(options, key=lambda o: (o.last_arrival, len(o.legs)))
    return first if soonest.last_arrival - first.last_arrival >= timedelta(hours=3) else soonest


def pick(booking: Booking, options: list[Option], ask=ask_model) -> dict:
    error = ""
    for _ in range(2):
        try:
            index, reason, model = ask(booking, options)
            return {"option": options[index], "reason": reason, "picked_by": model}
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as e:
            error = type(e).__name__
    return {
        "option": rules_pick(booking, options),
        "reason": f"Picked by the written rules, because the AI model gave no usable answer ({error}).",
        "picked_by": "rules",
    }
