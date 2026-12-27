# Rebooking service and agent page

A page where an agent sees every waiting Denver storm booking with one suggested new flight, and confirms it with one click. The service behind it finds the valid flights, and a free AI model picks one. It is built from [the spec](SPEC.md), which holds the rules every suggestion follows.

**Confirm saves the agent's decision. It never books the flight.** The agent makes the booking in Southwest's own systems.

- **Minutes readout:** [Where the 14 minutes of a storm rebooking go](https://docs.google.com/document/d/1u-0A8Zcm0otQXjd_8ZIpgNsZtrldOu7Lk3Kzf0Vb0Wg/edit)
- **Acceptance checklist:** [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md)
- **Prompts:** [PROMPT.md](PROMPT.md)

## The family of four, confirmed

BKG-10050 is a party of four from Denver to Phoenix. Their best flight has seven open seats, but only three side by side. The page suggested a split, labelled `split_party_confirm`, and it was confirmed on 27 December 2026.

| Who | Flight | Leaves | Lands | Open seats | Side by side |
|---|---|---|---|---|---|
| Three, including the lead passenger | WN1028 | 18 Nov, 6:20 PM | 18 Nov, 8:15 PM | 7 | 3 |
| The fourth, an adult | WN1056 | 19 Nov, 1:25 PM | 19 Nov, 3:20 PM | 6 | 3 |

![The page with BKG-10050 confirmed and labelled split_party_confirm](docs/family-confirmed.png)

Passenger names are hidden in these screenshots because this repo is public. The page shows them. This was a test click, so no family agreed to it and no call was timed.

The model's reason, word for word:

> Book three travelers on WN1028, landing 18 November at 8:15 pm, and one traveler on WN1056, landing 19 November at 3:20 pm. This is the split where the group lands closest together, and they cannot all sit side by side.

The booking's note says "Party of 4 must sit together", which a split goes against. The acceptance criteria ask for the split, so the page shows the note above the suggestion, with two ways to stay on one flight: WN1028 with one person sitting apart, or WN1136 on 21 November with all four side by side. [See it before the click](docs/family-before-confirm.png).

## The minutes

| | Minutes per rebooking | Source |
|---|---|---|
| By hand today | 14.4 on average | 55 completed, fully timed calls from CL-001 to CL-060, in the [readout](https://docs.google.com/document/d/1u-0A8Zcm0otQXjd_8ZIpgNsZtrldOu7Lk3Kzf0Vb0Wg/edit) |
| Target with this page | Under 7 on average, none over 9 | Acceptance criteria |
| Measured with this page | Not measured yet | Rosalind Mkhize's five timed rebookings |

The page times each booking from the moment it is opened until Confirm, and lists every time separately with the average and the longest. That clock covers less than the 14.4 minutes, which also include writing the booking note.

## How it works

1. It reads the booking and the flights on the same route from Supabase.
2. Plain code finds the flights the booking can use, and cites the waiver bulletin clause for each rule (`rebooking/rules.py`).
3. A free OpenRouter model picks one and gives the reason (`rebooking/ai.py`). It sees only options that passed the rules, and no names, booking numbers, fares or notes.
4. `rebooking/prepare.py` does this for every waiting booking, ten to a model call, and saves the answers in Supabase. The page then opens without waiting for the model.
5. The page (`rebooking/page.html`) lists them. Opening a booking shows its seats, times, waiver, reason, alternatives and what the agent is confirming.
6. On Confirm, the service checks the flights again, counting seats already confirmed on the page (`rebooking/desk.py`). If something changed, nothing is saved, the booking stays in the list and the agent can ask for a new flight.

If the model fails twice, code applies the same order of preference and `picked_by` says `rules`.

## Run it

1. Create a free Supabase project and run the files in `supabase/migrations/` in its SQL editor, in order.
2. Copy `.env.example` to `.env` and fill in `SUPABASE_URL`, `SUPABASE_SECRET_KEY` and `OPENROUTER_API_KEY`. `OPENROUTER_MODEL` is the model id. `REQUEST_DATE` is the working date, set to 18 November 2026 to match the storm lists.
3. Put the two CSV files in `data/`. Git ignores that folder.

```bash
pip install -r requirements.txt
set -a; source .env; set +a
python -m rebooking.load data/cancelled_bookings_denver_storm.csv data/flight_seat_availability.csv
python -m rebooking.prepare        # one suggestion per booking, about 5 to 10 minutes
uvicorn rebooking.app:app          # starts the service and the page
```

Then open **http://localhost:8000**.

```bash
python -m rebooking.app BKG-10050 2026-11-18     # try one booking without the page
python -m pytest                                 # needs no keys
```

The page has no sign-in and shows passenger names, so run it on your own computer only. Add a sign-in before putting it on the internet.

## The instruction given to Claude Code for the page

The key part, quoted. The [full prompt](PROMPT.md#agent-page-prompt) is in PROMPT.md.

> For a party of four whose best flight seats only three together, show split_party_confirm. Name the flight for the three, including the lead passenger, and the flight_no and departure_datetime for the fourth.
>
> On Confirm, recheck the seats, then save the decision, flights, who is on each and the time. Only then remove the booking from the list. If anything fails, keep it in the list and show the error. Never book a flight.

## What we changed or rejected from the AI's output

**On the agent page**

- **Rejected, all four on one flight:** the service first kept BKG-10050 together on WN1028, with one person sitting apart. The criteria fail that, so it now splits three and one.
- **Changed, seats promised twice:** the first recheck looked only at the flights list, so two bookings could be confirmed for the same last seat. Confirm now also counts seats already confirmed on the page.

**In the service: changed**

- **Seats side by side:** the first version followed the spec and counted open seats only. It would have offered BKG-10050 a flight without saying one person sits apart. It now shows how many can sit together, beside the first flight where everyone can.
- **Blank seat counts:** one blank would have made the database refuse the whole flights upload. We decided blank means unknown, not 0, so only that flight is skipped and reported.
- **Backup pick:** when the AI failed, the first version took the earliest arrival. That could have split a family that must sit together. It now follows the same order of preference as the AI.
- **Wording:** the AI's first live reasons said things like "Option 1" and "must_sit_together". The instructions now ask for flight numbers and plain words an agent can read out.
- **Split fares:** the full booking fare appeared on both flights of a split, as if it applied twice. The field is now called `booking_fare_carried_over_usd`.

**In the service: rejected**

- **GLM 5.3 as the free model:** it was too busy to answer in our tests. Nemotron 3.5 Super VL replaced it.
- **Filling in the cut-off flight:** WN1154 has no seat count or times, so it is left out instead of guessed.

## Our decisions

- **Sitting together:** the bulletin has no rule on it. For "must sit together" bookings, a flight with side-by-side seats wins if it lands within 24 hours of the soonest flight. Otherwise the soonest flight wins, and the reply says who can't sit together. The exception is the three-seat rule below.
- **Three seats side by side:** a party of four whose best flight seats exactly three together is split three and one, even with a "must sit together" note. The acceptance criteria require it. Best means the soonest valid flight with at least three open seats.
- **Splitting across flights:** suggested only when the last person lands at least 3 hours sooner, and never for "must sit together" bookings, apart from the three-seat rule.
- **"Land before 9pm":** treated as a limit. Other notes go to the agent to check.
- **Fare difference:** `fare_paid_usd` is read as the price for the whole booking, and `base_fare_usd` as the price per person.
- **Blank seat count:** means unknown, not 0. The upload skips that flight, says which one to check, and loads the rest. It also removes any older copy of the flight, so an old count is never offered. A row with any other needed value missing is skipped too.

## Limits

- Free models are slow and often busy. Single picks took 13 to 60 seconds in our test runs, and OpenRouter allows this account 50 free requests a day. A paid model would suit live calls better.
- The flights file has 154 rows, but the last one (WN1154, Las Vegas to Denver) is cut off after the departure year. It is skipped, so 153 are used.
- The data gives the largest block of seats side by side, not a seat map. With four seats and a block of two, it can't tell whether the other two are together.
- Onward connections can't be checked, because those flights aren't in the file.
- Seats are not held. Confirm counts seats confirmed on this page, but not seats sold elsewhere since the flights list was loaded. After reloading the list, those bookings may be counted twice, which can hide a free seat but never promise a missing one.
- Two agents clicking Confirm in the same second could still take the same last seat.
- The page doesn't record which agent confirmed, because there is no sign-in.
- An agent can only confirm the suggested flight. The alternatives are shown but can't be chosen on the page.
- No real booking is `no_option_found` today. That screen was checked with made-up data.
- Tests 11 and 12 in the spec have no test of their own: nothing here can change the waiver flag, and loyalty tier is never read.
