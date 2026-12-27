"""The web service and the agent page, plus a command line for trying one booking.

    uvicorn rebooking.app:app
    python -m rebooking.app BKG-10050 2026-11-18
"""

import json
import sys
from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import desk, store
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


class Confirm(BaseModel):
    suggested_at: str  # which suggestion the agent was looking at
    seconds_open: float | None = Field(None, ge=0, lt=1_000_000)


@app.get("/", include_in_schema=False)
def page() -> FileResponse:
    return FileResponse(Path(__file__).with_name("page.html"), headers={"Cache-Control": "no-store"})


@app.get("/bookings")
def waiting_bookings() -> dict:
    return {"request_date": desk.request_date(), "bookings": desk.waiting()}


@app.post("/bookings/{booking_id}/suggestion")
def new_suggestion(booking_id: str) -> dict:
    row = desk.new_suggestion(booking_id)
    if row is None:
        raise HTTPException(404, f"{booking_id} is not waiting")
    return row


@app.post("/bookings/{booking_id}/confirm")
def confirm(booking_id: str, body: Confirm) -> dict:
    try:
        return desk.confirm(booking_id, body.suggested_at, body.seconds_open)
    except desk.Refused as e:
        raise HTTPException(409, str(e)) from e


@app.get("/confirmations")
def confirmations() -> list[dict]:
    return desk.confirmed_list()


@app.delete("/confirmations/{booking_id}", status_code=204)
def put_back(booking_id: str) -> None:
    """Undo a wrong click. The booking returns to the waiting list."""
    store.delete_confirmation(booking_id)


if __name__ == "__main__":
    print(json.dumps(suggest_flight(Request(booking_id=sys.argv[1], request_date=sys.argv[2])), indent=2))
