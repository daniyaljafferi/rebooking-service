"""Ask a free OpenRouter model to pick one option from the valid list.

The model only ever sees options that already passed the rules, and its answer
is checked against that list. If it fails twice, the same order of
preference is applied in code and the result says that the rules picked it.
"""

import json
import os
import re
from datetime import timedelta

import httpx

from .rules import Booking, Option

URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODEL = "nvidia/nemotron-3.5-super-vl:free"
BACKUP_MODEL = "openrouter/free"  # any free model that supports the request

SYSTEM = """You help airline agents rebook passengers after a storm.
You get one or more cases. For each case, pick the ONE best option from its own
list. Every option is already allowed. Answer every case, and treat each alone.

How to choose:
1. Start from the option where the last person lands soonest.
2. Keep the party on one flight, unless a split lands the last person at least
   3 hours sooner. If must_sit_together is true, never pick a split.
3. If must_sit_together is true and an option has side_by_side true, pick it
   when it lands within 24 hours of the soonest one-flight option. Otherwise
   pick the soonest one-flight option.
4. If two options land within 2 hours of each other, prefer the one that is
   scheduled and has no weather risk.
5. If every option splits the party, ignore steps 1 to 3. Pick the one where
   the travelers land closest together in time. Say how many travel on each flight.

Use only facts in that case's list. Give the reason in one or two plain
sentences that an agent can read to the passenger. Name every flight you pick. Write dates and times in words, such as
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


def ask_model_many(
    cases: list[tuple[Booking, list[Option]]], timeout: float = 45
) -> list[tuple[int, str, str] | None]:
    """One model call for several bookings. Free models allow few calls a day.

    Returns (index, reason, model name) for each case, or None where the answer
    is missing or unusable. Raises if the whole call fails.
    """
    listed = [describe(options) for _, options in cases]
    names = [f"case_{i}" for i in range(1, len(cases) + 1)]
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
                        "cases": [
                            {
                                "case_id": name,
                                "party_size": booking.party_size,
                                "must_sit_together": booking.must_sit_together,
                                "options": options,
                            }
                            for name, (booking, _), options in zip(names, cases, listed)
                        ]
                    }),
                },
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "picks",
                    "strict": True,
                    "schema": {
                        "type": "object",
                        "properties": {
                            "picks": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "case_id": {"type": "string", "enum": names},
                                        "option_id": {"type": "string"},
                                        "reason": {"type": "string"},
                                    },
                                    "required": ["case_id", "option_id", "reason"],
                                    "additionalProperties": False,
                                },
                            }
                        },
                        "required": ["picks"],
                        "additionalProperties": False,
                    },
                },
            },
        },
        timeout=timeout,
    )
    response.raise_for_status()
    body = response.json()
    picks = {p["case_id"]: p for p in json.loads(body["choices"][0]["message"]["content"])["picks"]}
    return [
        read_pick(picks.get(name), options, body["model"])
        for name, (_, options) in zip(names, cases)
    ]


def read_pick(answer: dict | None, options: list[Option], model: str) -> tuple[int, str, str] | None:
    """Check one answer against its own options. A reason that names any other flight is refused."""
    ids = [f"option_{i}" for i in range(1, len(options) + 1)]
    if not answer or answer["option_id"] not in ids:
        return None
    index, reason = ids.index(answer["option_id"]), str(answer["reason"]).strip()
    named = set(re.findall(r"\bWN\d+\b", reason))
    offered = {f.flight_id for o in options for f, _ in o.legs}
    chosen = {f.flight_id for f, _ in options[index].legs}
    if not reason or not named <= offered or not chosen <= named:
        return None
    return index, reason, model


def ask_model(booking: Booking, options: list[Option]) -> tuple[int, str, str]:
    """Return (index, reason, model name). Raises if the answer is unusable."""
    answer = ask_model_many([(booking, options)])[0]
    if answer is None:
        raise ValueError("unusable answer")
    return answer


def rules_pick(booking: Booking, options: list[Option]) -> Option:
    """The same order of preference as the prompt, without the AI."""
    one_flight = [o for o in options if o.kind == "together"]
    if not one_flight:
        return min(options, key=lambda o: (o.arrival_gap, o.last_arrival))
    soonest = min(one_flight, key=lambda o: o.last_arrival)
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
