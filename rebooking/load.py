"""Load both CSV files into Supabase. Safe to run again: rows are updated, not duplicated.

    python -m rebooking.load data/cancelled_bookings_denver_storm.csv data/flight_seat_availability.csv
"""

import csv
import sys

from . import store


def read_rows(path: str) -> tuple[list[dict], list[str]]:
    """Return complete rows, plus the key of every incomplete row. Nothing is guessed."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        lines = csv.reader(f)
        header = next(lines)
        rows, skipped = [], []
        for line in lines:
            if len(line) == len(header):
                rows.append({k: v if v != "" else None for k, v in zip(header, line)})
            elif line:
                skipped.append(line[0])
    return rows, skipped


def main() -> None:
    for path, table, key in (
        (sys.argv[1], store.BOOKINGS, "booking_id"),
        (sys.argv[2], store.FLIGHTS, "flight_no"),
    ):
        rows, skipped = read_rows(path)
        store.request(
            "POST", table, params={"on_conflict": key}, json=rows,
            headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
        )
        print(f"{table}: loaded {len(rows)}, skipped as incomplete: {', '.join(skipped) or 'none'}")


if __name__ == "__main__":
    main()
