# Rebooking service

Give it a cancelled Denver storm booking and it suggests one valid new flight. The agent confirms and books. It is built from [the spec](SPEC.md) with [this prompt](PROMPT.md).

Both lists are loaded in Supabase: 140 bookings and 153 flights. The two results below are live runs with a free model, and the full replies are in [`examples/`](examples).

## A family of four when only three seats sit together

Booking BKG-10050 is a party of four from Denver to Phoenix. They can leave from 8:30 AM on 18 November, and the note says "Party of 4 must sit together."

| | Flight | Leaves | Lands | Open seats | Side by side | What it means |
|---|---|---|---|---|---|---|
| **Suggested** | WN1028 | 18 Nov, 6:20 PM | 18 Nov, 8:15 PM | 7 | 3 | All four on one flight, three together and one apart |
| **Also shown** | WN1136 | 21 Nov, 1:25 PM | 21 Nov, 3:20 PM | 4 | 4 | The first flight where all four sit side by side |

The model's reason, word for word:

> Book flight WN1028, departing 18 November at 6:20 pm and arriving 18 November at 8:15 pm. This is the soonest option that keeps your party together, but only three seats side by side are available, so the four of you cannot all sit side by side.

WN1028 comes first because sitting together means waiting almost three more days. The family chooses, and the agent confirms. The person sitting apart should be an adult. Either flight costs nothing extra, because the booking is covered by the waiver.

**When only three seats are left on the flight:** BKG-10030, a party of four from Denver to Orlando with two children, can be split. Three fly on WN1027 (18 November) and one on WN1052 (19 November). The last person lands on 19 November at 2:55 PM. The first flight with room for all four, WN1092, lands a day later, and the agent sees both.

## How it works

1. It reads the booking and the flights on the same route from Supabase.
2. Plain code finds the flights the booking can use, and cites the waiver bulletin clause for each rule (`rebooking/rules.py`).
3. A free OpenRouter model picks one and gives the reason (`rebooking/ai.py`). It sees only options that passed the rules, and no names, booking numbers, fares or notes.
4. The agent gets the suggestion, the alternatives, the fare treatment, a draft note and a list of what to confirm (`rebooking/suggest.py`).

If the model fails twice, code applies the same order of preference and `picked_by` says `rules`.

## Run it

1. Create a free Supabase project and run `supabase/migrations/0001_bookings_and_flights.sql` in its SQL editor.
2. Copy `.env.example` to `.env` and fill in your keys.
3. Put the two CSV files in `data/`. Git ignores that folder.

```bash
pip install -r requirements.txt
set -a; source .env; set +a
python -m rebooking.load data/cancelled_bookings_denver_storm.csv data/flight_seat_availability.csv
python -m rebooking.app BKG-10050 2026-11-18     # one booking, and the date of the request
uvicorn rebooking.app:app                        # or run the web service
curl -X POST localhost:8000/suggest -H 'Content-Type: application/json' \
  -d '{"booking_id": "BKG-10050", "request_date": "2026-11-18"}'
python -m pytest                                 # needs no keys
```

The web service has no sign-in yet. Add one before putting it on the internet.

## What we changed or rejected from the AI's output

**Changed**

- **Seats side by side:** the first version followed the spec and counted open seats only. It would have offered BKG-10050 a flight without saying one person sits apart. It now shows how many can sit together, beside the first flight where everyone can.
- **Blank seat counts:** one blank would have made the database refuse the whole flights upload. We decided blank means unknown, not 0, so only that flight is skipped and reported.
- **Backup pick:** when the AI failed, the first version took the earliest arrival. That could have split a family that must sit together. It now follows the same order of preference as the AI.
- **Wording:** the AI's first live reasons said things like "Option 1" and "must_sit_together". The instructions now ask for flight numbers and plain words an agent can read out.
- **Split fares:** the full booking fare appeared on both flights of a split, as if it applied twice. The field is now called `booking_fare_carried_over_usd`.

**Rejected**

- **GLM 5.3 as the free model:** it was too busy to answer in our tests. Nemotron 3.5 Super VL replaced it.
- **Filling in the cut-off flight:** WN1154 has no seat count or times, so it is left out instead of guessed.

## Our decisions

- **Sitting together:** the bulletin has no rule on it. For "must sit together" bookings, a flight with side-by-side seats wins if it lands within 24 hours of the soonest flight. Otherwise the soonest flight wins, and the reply says who can't sit together.
- **Splitting across flights:** suggested only when the last person lands at least 3 hours sooner, and never for "must sit together" bookings.
- **"Land before 9pm":** treated as a limit. Other notes go to the agent to check.
- **Fare difference:** `fare_paid_usd` is read as the price for the whole booking, and `base_fare_usd` as the price per person.
- **Blank seat count:** means unknown, not 0. The upload skips that flight, says which one to check, and loads the rest. It also removes any older copy of the flight, so an old count is never offered. A row with any other needed value missing is skipped too.

## Limits

- Free models are slow and often busy. Single picks took 13 to 60 seconds in our test runs, and OpenRouter allows this account 50 free requests a day. A paid model would suit live calls better.
- The flights file has 154 rows, but the last one (WN1154, Las Vegas to Denver) is cut off after the departure year. It is skipped, so 153 are used.
- The data gives the largest block of seats side by side, not a seat map. With four seats and a block of two, it can't tell whether the other two are together.
- Onward connections can't be checked, because those flights aren't in the file.
- Seats are not held. Two bookings can be offered the same seats, so recheck before booking. `recheck` in `rules.py` does this, but nothing calls it yet.
- Blocking a booking until every confirmation is recorded (spec test 15) belongs to the agent page, and isn't built. Tests 11 and 12 have no test of their own: nothing here can change the waiver flag, and loyalty tier is never read.
