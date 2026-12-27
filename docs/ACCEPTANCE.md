# Acceptance checklist

Checked on 27 December 2026 against the handoff acceptance criteria. "Real data" means the 140 bookings and 153 flights in Supabase. "Test" means an automated test on made-up data in [`tests/test_desk.py`](../tests/test_desk.py).

| Criterion | Result | How it was checked |
|---|---|---|
| One list of every waiting booking, read from Supabase through the service, newest `cancellation_time` first | Pass | Real data: 140 listed, order checked |
| Each suggestion comes from the OpenRouter model | Pass | Real data: all 140 picked by `nvidia/nemotron-3.5-super-vl:free` |
| Each row has the six booking fields, one suggestion, its status and Confirm | Pass | Real data, in a browser |
| Opened booking shows flight, departure, open seats, most side by side, waiver and the model's reason on the same screen | Pass | Real data, in a browser |
| `no_option_found` opens and says no flight met the rules | Pass on made-up data | Test, and in a browser. **No real booking has this status today** |
| Confirm records the decision and the booking leaves the list | Pass | Real data: BKG-10050. Also a test |
| The assistant never books | Pass | The code has no booking call. Confirm only saves a row |
| Suggested flights follow SPEC.md: route, dates, status, earliest departure, seats, waiver fare | Pass | Real data: all 140 compared with the CSV files by a separate script, no breaches |
| Party of four, three side by side: `split_party_confirm`, lead passenger with the three, fourth on another valid flight | Pass | Real data: BKG-10050 and BKG-10103 |
| A split is never confirmed automatically | Pass | Test |
| A failed save keeps the booking in the list and shows the error | Pass on made-up data | Test, and in a browser with the save blocked |
| Five itineraries timed by Rosalind Mkhize: average under 7 minutes, none over 9 | **Not tested** | Only Rosalind can run it. The page times each one from open to Confirm |
| Readout opens for anyone with the link | Pass | The document's sharing is "anyone with the link can view" |
| README has the screenshot, local run steps, value names, SPEC.md, the instruction and changes | Pass | Read through |
| No keys in the repo | Pass | Searched every file and the full history |

## Bookings to open

| Status | Booking |
|---|---|
| `ready_to_confirm` | BKG-10001 |
| `split_party_confirm` | BKG-10050 (put it back first, it is confirmed) or BKG-10103 |
| `no_option_found` | None in the real data. All 140 have a valid flight. One can appear as confirmed bookings use up seats |

To repeat a check, click **Put back** beside the booking under Confirmed.
