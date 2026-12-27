# Prompts

1. [The prompt the service was built from](#main-prompt)
2. [A refined version for next time](#refined-version), not run yet
3. [The prompt the agent page was built from](#agent-page-prompt)

## Main prompt

This is the main prompt behind the service, used in Claude Code with [SPEC.md](SPEC.md) and the two CSV files. The first version of the rules came straight from the spec. The prompt took this final form once we saw the real lists.

```
Build a rebooking service from SPEC.md. Give it one cancelled booking and it suggests one valid new flight for the agent. It never books, charges or sends anything.

Data: two CSV files, 140 cancelled Denver bookings and 154 flights with open seats. Load both into Supabase with the same column names. Skip and report any incomplete row; never fill one in. Close the tables so only the server's secret key can read them.

Keep the rules and the AI apart:

1. Rules, in plain code. Find the flights the booking can use: departs 18 to 23 November, same airports, not cancelled, not before earliest_acceptable_departure. Cite the bulletin clause for each. Work out the fare treatment from waiver_eligible.
2. AI, through a free OpenRouter model. Give it only options that passed the rules, and have it pick one and say why in words an agent can read out. Check its answer against the list. If it fails twice, pick with the same order of preference in code and say so.

Never send the model names, booking numbers, fares or agent notes.

Party of four:
- open_seats_total says whether the party fits on the flight. open_seats_adjacent_max says how many can sit side by side. Use both, and never claim more about seating than those two numbers prove.
- When only three seats sit together, show the soonest flight with three together and one apart beside the first flight where all four sit side by side, if there is one. The one apart should be an adult.
- When the first valid flight has fewer than four open seats, also show the best split across two flights: three and one, or two and two if the last person lands sooner. Every child flies with an adult.
- If the note says the party must sit together, never suggest splitting them across flights. Still show the split, because the family chooses.

List what the agent must confirm, including the booking's note and any onward connection. Outside the waiver limits, or when nothing fits, draft the Revenue Management handoff from section 7.

Turn the spec's acceptance tests into automated tests. Keep keys in environment variables, and keep the CSV files, keys and passenger names out of the repo. Say what you could not verify.
```

## What the real lists changed

- **Sitting together:** the spec said seats need not be side by side. The flights file counts side-by-side seats, and many bookings say "must sit together", so the prompt now covers both.
- **Incomplete rows:** the last flight in the file is cut off, so the prompt says to skip and report rows like it.
- **Privacy:** free models may keep what they are sent, so the model gets no names, booking numbers, fares or notes.

## Refined version

We wrote this after the build, using what we learned from it. It names every column, setting and output field. **It has not been run:** the service in this repo came from the main prompt above.

```
Build a rebooking service from SPEC.md in this repo, using two tables you load into Supabase. The first is "Cancelled Bookings: Denver Storm Queue" (table cancelled_bookings, 140 rows), with these columns: booking_id, party_size, lead_passenger_name, cancelled_flight_no, origin_airport, destination_airport, scheduled_departure, cancellation_time, fare_class, fare_paid_usd, waiver_eligible, onward_connection_flight_no, has_checked_bags, needs_wheelchair_assist, travels_with_infant, loyalty_tier, hotel_voucher_issued, earliest_acceptable_departure, agent_note. The second is "Open Seat Availability: Rebooking Window" (table flight_seat_availability, 154 rows), with these columns: flight_no, origin_airport, destination_airport, departure_datetime, arrival_datetime, aircraft_type, open_seats_total, open_seats_adjacent_max, fare_class_open, base_fare_usd, flight_status, weather_risk_flag. Use these column names exactly as written, and don't rename or invent any.

Before you build anything, tell me what you're unsure about in the spec or the data, and wait for my answers.

Seating rules:

1. Skip cancelled flights, even if they list open seats.
2. Keep delayed flights, but show the delay to the agent.
3. Skip flights that leave before the booking's earliest_acceptable_departure.
4. Skip flights with 0 open seats.
5. If the seat count is blank, treat it as unknown, not 0. Don't offer the flight, and report it.
6. Offer a flight to the whole party only if open_seats_total is equal to or more than party_size.
7. Use open_seats_adjacent_max to say how many can sit side by side. If the whole party can't, warn the agent.
8. If only three of a party of four can sit together, show the soonest flight that fits all four beside the first flight where all four sit side by side, if there is one.
9. If the first valid flight has fewer than four open seats, also show the best split of a party of four across two flights: three and one, or two and two if the last person lands sooner.
10. Every child flies with an adult, and anyone flying alone is an adult.
11. If the note says the party must sit together, never suggest a split. Still show it as an option, because the family chooses.
12. Recheck the seats just before booking. If they're gone, search again.

When you're done, hand back the service code, a list of every file you created with one line on what each does, and the exact commands to install it, load both tables, get a suggestion for one booking, start the web service and run the tests. Read all settings from environment variables with exactly these names: SUPABASE_URL, SUPABASE_SECRET_KEY, OPENROUTER_API_KEY and OPENROUTER_MODEL. List them in .env.example with the keys left blank, and never commit .env, the CSV files or passenger names. Return each suggestion as one JSON object per booking_id, with these fields:

- confirmation_number: the booking_id
- party_size
- suggestion: kind ("together" or "split"), last_person_lands, and flights. Each flight has flight, travelers, departs, arrives, status, weather_risk, open_seats, seating, fare_class_open and fare. Use null if no flight works.
- reason: one or two plain sentences the agent can read out
- picked_by: the model's name, or "rules" if the model failed
- valid_flights_found: how many flights passed the rules
- alternatives: soonest_on_one_flight, all_side_by_side and best_split, each null if there isn't one or it's already the suggestion
- agent_must_confirm: a list of what the agent checks before booking
- draft_note: the waiver line for the booking, or null if it isn't eligible
- handoff: a draft for Revenue Management, or null if it isn't needed

If no flight works, return only confirmation_number, party_size, suggestion as null, and the handoff. If the request breaks a waiver limit, also add limit, which names the rule. Finish by telling me what you couldn't test or verify.
```

## Agent page prompt

The page was built and checked in Claude Code against this prompt, [SPEC.md](SPEC.md) and the handoff acceptance criteria from Nadia Ferris and Rosalind Mkhize.

```
Build the agent rebooking page on top of the rebooking service in this repo. Follow the handoff acceptance criteria and SPEC.md. Before you build, tell me where they disagree or what you're unsure about.

1. Add a service endpoint that reads every waiting booking from Supabase, newest cancellation_time first. Leave out bookings already confirmed.
2. Get each suggestion from the service's OpenRouter model call, never from text written into the page. Save each result in Supabase with the model's name and the time, so the page opens quickly and doesn't ask the model again each time. The free model allows 50 requests a day and there are 140 bookings, so send several bookings in one request.
3. Show one list. Each row has booking_id, lead_passenger_name, party_size, origin_airport, destination_airport, earliest_acceptable_departure, exactly one suggested rebooking, its suggestion_status and a Confirm button.
4. Use only these statuses: ready_to_confirm, split_party_confirm and no_option_found.
5. Clicking a row opens the booking on the same screen. Show flight_no, departure_datetime, open_seats_total, open_seats_adjacent_max, waiver_eligible, the model's reason and any agent_note.
6. For a party of four whose best flight seats only three together, show split_party_confirm. Name the flight for the three, including the lead passenger, and the flight_no and departure_datetime for the fourth.
7. For no_option_found, say plainly that no flight met the rules. Never show an empty panel or an endless spinner.
8. On Confirm, recheck the seats, then save the decision, flights, who is on each and the time. Only then remove the booking from the list. If anything fails, keep it in the list and show the error. Never book a flight.

Keep all keys on the server, never in the page. Test the list, all three statuses, Confirm and a failed save. Then tell me what you couldn't test.

When you're done, hand back:

1. The page and service code in this repo, with a list of every file you added or changed and one line on what each does.
2. The exact commands to start the service and the page on my computer, and the local address to open.
3. The environment variable names it needs, in .env.example, with no real values: SUPABASE_URL, SUPABASE_SECRET_KEY, OPENROUTER_API_KEY and OPENROUTER_MODEL.
4. Three booking_ids to open, one for each status: ready_to_confirm, split_party_confirm and no_option_found. If the real data has no example of one, say so. Don't invent one.
5. A checklist of every acceptance criterion, marked pass, fail or not tested, with how you checked it.
6. A way to put a confirmed test booking back in the waiting list, so I can run the check again.
7. A screenshot of the family of four's booking confirmed and labelled split_party_confirm.
8. What you couldn't test, and anything you changed from the criteria or SPEC.md.
```
