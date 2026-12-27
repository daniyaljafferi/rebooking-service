"""Load both CSV files into Supabase. Safe to run again: rows are updated, not duplicated.

    python -m rebooking.load data/cancelled_bookings_denver_storm.csv data/flight_seat_availability.csv
"""

import csv
import sys

from . import store


OPTIONAL = {"onward_connection_flight_no", "agent_note"}  # may be blank; every other column is needed


def read_rows(path: str) -> tuple[list[dict], dict[str, str]]:
    """Return complete rows, plus {key: reason} for every skipped row. Nothing is guessed."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        lines = csv.reader(f)
        header = next(lines)
        rows, skipped = [], {}
        for line in lines:
            if not line:
                continue
            row = {k: v.strip() or None for k, v in zip(header, line)}
            blank = [k for k, v in row.items() if v is None and k not in OPTIONAL]
            if len(line) != len(header):
                skipped[line[0]] = "wrong number of columns"
            elif blank:
                skipped[line[0]] = f"blank {', '.join(blank)}"
            else:
                rows.append(row)
    return rows, skipped


def load(path: str, table: str, key: str) -> None:
    rows, skipped = read_rows(path)
    if rows:
        store.request(
            "POST", table, params={"on_conflict": key}, json=rows,
            headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
        )
    if table == store.FLIGHTS:
        # A blank seat count means unknown. Drop any older copy, or its old count would still be offered.
        for flight_no in filter(None, skipped):
            store.request("DELETE", table, params={key: f"eq.{flight_no}"})
    print(f"{table}: loaded {len(rows)}, skipped {len(skipped)}")
    for name, reason in skipped.items():
        print(f"  check {name or '(no id)'}: {reason}")


def main() -> None:
    load(sys.argv[1], store.BOOKINGS, "booking_id")
    load(sys.argv[2], store.FLIGHTS, "flight_no")


if __name__ == "__main__":
    main()
