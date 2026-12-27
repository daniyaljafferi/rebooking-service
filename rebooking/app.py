"""The web service, plus a command line for trying one booking.

    uvicorn rebooking.app:app
    python -m rebooking.app BKG-10050 2026-11-18
"""

import json
import sys
from datetime import date

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from . import store
from .suggest import suggest

app = FastAPI(title="Rebooking suggestions")


class Request(BaseModel):
    booking_id: str
    request_date: date
    children: int | None = None  # overrides the count read from the agent note
    travel_date: date | None = None
    origin: str | None = None
    destination: str | None = None


@app.post("/suggest")
def suggest_flight(request: Request) -> dict:
    booking = store.get_booking(request.booking_id)
    if booking is None:
        raise HTTPException(404, f"No cancelled booking {request.booking_id}")
    flights = store.get_flights(booking.origin, booking.destination)
    return suggest(booking, flights, **request.model_dump(exclude={"booking_id"}))


if __name__ == "__main__":
    print(json.dumps(suggest_flight(Request(booking_id=sys.argv[1], request_date=sys.argv[2])), indent=2))
