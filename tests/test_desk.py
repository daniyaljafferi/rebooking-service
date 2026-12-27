"""The agent page's endpoints, against an in-memory stand-in for Supabase. All data is made up."""

from copy import deepcopy

import httpx
import pytest
from fastapi.testclient import TestClient

from rebooking import ai, prepare, store
from rebooking.app import app

client = TestClient(app)


def booking(id, size=1, cancelled="2026-11-16T09:00:00", **extra):
    return {
        "booking_id": id, "party_size": size, "lead_passenger_name": f"Lead {id}", "cancelled_flight_no": "WN1",
        "origin_airport": "DEN", "destination_airport": "PHX", "cancellation_time": cancelled,
        "fare_class": "Anytime", "fare_paid_usd": 400, "waiver_eligible": True,
        "onward_connection_flight_no": None, "travels_with_infant": False, "needs_wheelchair_assist": False,
        "earliest_acceptable_departure": "2026-11-18T08:00:00", "agent_note": None, **extra,
    }


def flight(no, day, seats, beside, status="scheduled"):
    return {
        "flight_no": no, "origin_airport": "DEN", "destination_airport": "PHX",
        "departure_datetime": f"2026-11-{day}T12:00:00", "arrival_datetime": f"2026-11-{day}T14:00:00",
        "open_seats_total": seats, "open_seats_adjacent_max": beside, "fare_class_open": "Anytime",
        "base_fare_usd": 200, "flight_status": status, "weather_risk_flag": False,
    }


@pytest.fixture
def db(monkeypatch):
    tables = {
        store.BOOKINGS: [
            booking("SOLO", cancelled="2026-11-15T09:00:00"),
            booking("FAMILY", 4, agent_note="Party of 4 must sit together."),
            booking("GROUP", 12, cancelled="2026-11-17T09:00:00"),
        ],
        store.FLIGHTS: [flight("WN10", 18, 7, 3), flight("WN20", 19, 2, 1)],
        store.SUGGESTIONS: [],
        store.CONFIRMATIONS: [],
    }

    def request(method, table, params=None, json=None, headers=None):
        params, rows = params or {}, tables[table]
        keys = {k: v[3:] for k, v in params.items() if str(v).startswith("eq.")}
        match = [r for r in rows if all(r[k] == v for k, v in keys.items())]
        if method == "GET":
            match = deepcopy(match)
        if method == "GET":
            field, _, way = params.get("order", "").split(",")[0].partition(".")
            return sorted(match, key=lambda r: r[field], reverse=way == "desc") if field else match
        if method == "DELETE":
            tables[table] = [r for r in rows if r not in match]
            return None
        for row in json if isinstance(json, list) else [json]:
            same = [r for r in rows if r["booking_id"] == row["booking_id"]]
            if same and "on_conflict" not in params:
                raise httpx.HTTPStatusError("409", request=None, response=httpx.Response(409))
            tables[table] = rows = [r for r in rows if r not in same] + [{"confirmed_at": "now", **row}]
        return [row]

    monkeypatch.setattr(store, "request", request)
    monkeypatch.setenv("REQUEST_DATE", "2026-11-18")
    monkeypatch.setattr(ai, "ask_model_many", lambda cases, timeout=0: [(0, "Because.", "test-model")] * len(cases))
    monkeypatch.setattr("sys.argv", ["prepare"])
    prepare.main()
    return tables


def waiting():
    return {b["booking_id"]: b for b in client.get("/bookings").json()["bookings"]}


def confirm(id, **changes):
    return client.post(f"/bookings/{id}/confirm", json={"suggested_at": waiting()[id]["suggested_at"], "seconds_open": 61.5, **changes})


def test_newest_cancellation_first_with_all_three_statuses(db):
    assert {id: b["suggestion_status"] for id, b in waiting().items()} == {
        "GROUP": "no_option_found", "FAMILY": "split_party_confirm", "SOLO": "ready_to_confirm"}
    assert list(waiting()) == ["GROUP", "FAMILY", "SOLO"]


def test_one_click_saves_both_flights_of_a_split(db):
    assert confirm("FAMILY").status_code == 200
    saved = db[store.CONFIRMATIONS][0]
    assert [(f["flight"], f["travelers"], f["includes_lead_passenger"]) for f in saved["flights"]] == [
        ("WN10", 3, True), ("WN20", 1, False)]
    assert saved["suggestion_status"] == "split_party_confirm" and saved["seconds_open"] == 61.5
    assert any("split" in item for item in saved["agreed"])
    assert "FAMILY" not in waiting()


def test_a_split_waits_for_the_click(db):
    waiting(), waiting()
    assert db[store.CONFIRMATIONS] == [] and "FAMILY" in waiting()


@pytest.mark.parametrize("change", [{"open_seats_total": 2, "open_seats_adjacent_max": 2}, {"open_seats_adjacent_max": 2}, {"flight_status": "cancelled"}])
def test_confirm_is_refused_when_the_flight_changed(db, change):
    db[store.FLIGHTS][0].update(change)
    assert confirm("FAMILY").status_code == 409
    assert "FAMILY" in waiting() and db[store.CONFIRMATIONS] == []


def test_seats_confirmed_here_are_not_promised_twice(db):
    db[store.FLIGHTS][1]["open_seats_total"] = 1
    db[store.BOOKINGS].append(booking("LATER", earliest_acceptable_departure="2026-11-19T08:00:00"))
    prepare.main()
    assert confirm("FAMILY").status_code == 200
    r = confirm("LATER")
    assert r.status_code == 409 and "0 seats left" in r.json()["detail"]
    assert client.post("/bookings/LATER/suggestion").json()["suggestion_status"] == "no_option_found"


def test_nothing_to_confirm_without_a_flight(db):
    assert confirm("GROUP").status_code == 409 and "GROUP" in waiting()


def test_an_older_suggestion_cannot_be_confirmed(db):
    assert confirm("SOLO", suggested_at="earlier").status_code == 409


def test_failed_save_keeps_the_booking(db, monkeypatch):
    real = store.request

    def broken(method, table, **kw):
        if method == "POST" and table == store.CONFIRMATIONS:
            raise httpx.ConnectError("down")
        return real(method, table, **kw)

    monkeypatch.setattr(store, "request", broken)
    r = TestClient(app, raise_server_exceptions=False).post(
        "/bookings/SOLO/confirm", json={"suggested_at": waiting()["SOLO"]["suggested_at"]})
    assert r.status_code == 500 and "SOLO" in waiting()


def test_put_back(db):
    confirm("SOLO")
    assert client.delete("/confirmations/SOLO").status_code == 204 and "SOLO" in waiting()


def test_a_reason_naming_another_bookings_flight_is_refused():
    from rebooking.rules import Option
    options = [Option(((store.to_flight(flight("WN10", 18, 7, 3)), 1),))]
    answer = {"option_id": "option_1", "reason": "Take WN10."}
    assert ai.read_pick(answer, options, "m") == (0, "Take WN10.", "m")
    assert ai.read_pick(answer | {"reason": "Take WN10, not WN99."}, options, "m") is None
    assert ai.read_pick(answer | {"option_id": "option_2"}, options, "m") is None
    assert ai.read_pick(None, options, "m") is None
