# Main prompt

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
