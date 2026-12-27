"""Acceptance tests from SPEC.md section 8. All flights here are made up."""

from dataclasses import replace
from datetime import date, datetime

import pytest

from rebooking.ai import describe
from rebooking.rules import (
    Booking, Flight, fare_treatment, find_options, best_split, recheck, valid_flights,
)
from rebooking import store
from rebooking.load import load
from rebooking.store import children_in, land_before
from rebooking.suggest import suggest

FAMILY = Booking("SAMPLE1", 4, "DEN", "PHX", True, "Wanna Get Away", 612.0, datetime(2026, 11, 19, 9))
ASKED = date(2026, 11, 18)


def fl(id, dep, arr, seats, status="scheduled", fare=200.0, adjacent=1):
    return Flight(id, "DEN", "PHX", status, datetime(2026, 11, *dep), datetime(2026, 11, *arr),
                  seats, adjacent, "Anytime", fare)


A = fl("A", (19, 8, 10), (19, 10, 5), 4)
B = fl("B", (19, 10, 30), (19, 12, 25), 5, "cancelled")
C = fl("C", (19, 11, 40), (19, 13, 35), 3)
D = fl("D", (19, 14, 15), (19, 16, 10), 2)
E = fl("E", (20, 7, 30), (20, 9, 25), 6)
ALL = [E, D, C, B, A]


def ids(option):
    return [(f.flight_id, n) for f, n in option.legs]


def pick_last(booking, options):
    return len(options) - 1, "test reason", "test-model"


def broken(booking, options):
    raise ValueError("not JSON")


def shown(option):
    return [(f["flight"], f["travelers"]) for f in option["flights"]]


def test_1_together_beside_split():
    r = suggest(FAMILY, ALL, ASKED, children=2, ask=pick_last)
    assert shown(r["alternatives"]["soonest_on_one_flight"]) == [("E", 4)]
    assert shown(r["suggestion"]) == [("C", 3), ("D", 1)]
    assert [f.flight_id for f in valid_flights(FAMILY, ALL)] == ["C", "D", "E"]


def test_2_one_seat_on_d():
    assert ids(best_split(valid_flights(FAMILY, [C, replace(D, open_seats=1), E]), 2)) == [("C", 3), ("D", 1)]


def test_3_two_and_two_when_sooner():
    x, y, z = replace(C, open_seats=2), fl("Y", (19, 12, 35), (19, 14, 30), 2), replace(D, open_seats=3)
    split = best_split(valid_flights(FAMILY, [x, y, z]), 2)
    assert sorted(ids(split)) == [("C", 2), ("Y", 2)]


def test_4_one_adult_three_children_hands_off():
    r = suggest(FAMILY, [C, D], ASKED, children=3, ask=pick_last)
    assert r["suggestion"] is None and r["handoff"]


def test_5_delayed_is_offered_and_shown():
    r = suggest(replace(FAMILY, party_size=1), [replace(C, flight_status="delayed")], ASKED, ask=pick_last)
    assert r["suggestion"]["flights"][0]["status"] == "delayed"


def test_6_exact_earliest_departure():
    assert valid_flights(replace(FAMILY, earliest_acceptable_departure=C.departure_datetime), [C]) == [C]


def test_7_date_window():
    early = replace(FAMILY, earliest_acceptable_departure=datetime(2026, 11, 1))
    flights = [fl(str(d), (d, 12, 0), (d, 14, 0), 4) for d in (17, 18, 23, 24)]
    assert [f.flight_id for f in valid_flights(early, flights)] == ["18", "23"]


@pytest.mark.parametrize("fare", [900.0, 100.0])  # tests 8 and 9
def test_8_9_eligible_pays_and_gets_nothing(fare):
    t = fare_treatment(FAMILY, replace(E, open_fare_usd=fare), 4)
    assert (t["fare_difference_due_usd"], t["refund_usd"], t["booking_fare_carried_over_usd"]) == (0, 0, 612.0)


def test_10_11_not_eligible_uses_section_4():
    b = replace(FAMILY, party_size=1, waiver_eligible=False)
    r = suggest(b, [replace(E, open_fare_usd=700.0)], ASKED, ask=pick_last)
    fare = r["suggestion"]["flights"][0]["fare"]
    assert fare["rule"] == "Section 4" and fare["fare_difference_due_usd"] == 88.0
    assert r["draft_note"] is None


def test_13_other_airport():
    r = suggest(FAMILY, ALL, ASKED, children=2, destination="LAX", ask=pick_last)
    assert "2.2" in r["limit"] and r["suggestion"] and r["handoff"]


def test_14_request_after_window():
    r = suggest(FAMILY, ALL, date(2026, 11, 24), ask=pick_last)
    assert "2.5" in r["limit"] and r["suggestion"] is None and r["handoff"]


def test_16_seat_gone_at_recheck():
    split = best_split([C, D], 2)
    assert recheck(FAMILY, split, {"C": C, "D": D}) == []
    assert recheck(FAMILY, split, {"C": replace(C, open_seats=2), "D": D})


def test_17_handoff_is_only_a_draft():
    r = suggest(FAMILY, [], ASKED, ask=pick_last)
    assert r["handoff"]["status"] == "draft, not sent"


def test_ai_failure_falls_back_to_rules():
    r = suggest(FAMILY, ALL, ASKED, children=2, ask=broken)
    assert r["picked_by"] == "rules" and shown(r["suggestion"]) == [("C", 3), ("D", 1)]


def test_model_never_sees_the_confirmation_number():
    assert "SAMPLE1" not in str(describe(find_options(FAMILY, ALL)))


# Beyond the spec: seats side by side, which the real flights file tracks.

SEATED = replace(FAMILY, must_sit_together=True, children=2)
THREE_BESIDE = fl("W", (19, 18, 20), (19, 20, 15), 7, adjacent=3)


def test_three_beside_puts_the_fourth_on_another_flight():
    later = fl("L", (21, 13, 25), (21, 15, 20), 4, adjacent=4)
    next_day = fl("N", (20, 13, 25), (20, 15, 20), 1)
    r = suggest(SEATED, [later, THREE_BESIDE, next_day], ASKED, ask=broken)
    assert r["suggestion_status"] == "split_party_confirm"
    assert shown(r["suggestion"]) == [("W", 3), ("N", 1)]
    # The family may refuse, so the agent still sees both ways to stay on one flight.
    assert shown(r["alternatives"]["soonest_on_one_flight"]) == [("W", 4)]
    assert shown(r["alternatives"]["all_side_by_side"]) == [("L", 4)]


def test_four_beside_wins_within_a_day():
    soon = fl("S", (20, 9, 0), (20, 11, 0), 4, adjacent=4)
    assert shown(suggest(SEATED, [THREE_BESIDE, soon], ASKED, ask=broken)["suggestion"]) == [("S", 4)]


def test_must_sit_together_is_not_split_when_no_flight_seats_three_together():
    r = suggest(SEATED, ALL, ASKED, ask=broken)
    assert shown(r["suggestion"]) == [("E", 4)] and shown(r["alternatives"]["best_split"]) == [("C", 3), ("D", 1)]


def test_side_by_side_flight_survives_the_cut():
    many = [fl(f"F{h}", (19, h, 0), (19, h + 2, 0), 9) for h in range(9, 16)]
    late = fl("L", (21, 13, 25), (21, 15, 20), 4, adjacent=4)
    assert any(o.side_by_side for o in find_options(SEATED, many + [late]))


def test_land_before_note():
    b = replace(FAMILY, party_size=1, land_before_hour=21)
    late = fl("N", (19, 19, 30), (19, 21, 0), 3)
    assert [ids(o) for o in find_options(b, [late, C])] == [[("C", 1)]]


def test_notes_are_read():
    assert children_in("Two children in party of 4.") == 2
    assert children_in("Party of 4 must sit together.") is None
    assert land_before("Land before 9pm local.") == 21


def test_incomplete_flights_are_skipped_and_the_rest_load(tmp_path, monkeypatch, capsys):
    path = tmp_path / "f.csv"
    path.write_text("flight_no,open_seats_total,agent_note\nA,0,\nB,,x\nC, ,x\nD\nE,2,x\n")
    calls = []
    monkeypatch.setattr(store, "request", lambda method, table, **kw: calls.append((method, kw)))
    load(str(path), store.FLIGHTS, "flight_no")
    sent = calls[0][1]["json"]
    assert [(r["flight_no"], r["open_seats_total"]) for r in sent] == [("A", "0"), ("E", "2")]
    # Older copies of the skipped flights are dropped, so an old count is never offered.
    assert [kw["params"]["flight_no"] for m, kw in calls if m == "DELETE"] == ["eq.B", "eq.C", "eq.D"]
    assert "check B: blank open_seats_total" in capsys.readouterr().out
