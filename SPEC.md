# Rebooking assistant: spec

A plan for an assistant that helps Southwest agents rebook passengers after the Denver storm of November 2026.

**How to read the labels**

- **[2.4]** is a clause in the Storm Travel Waiver Fare Rules Bulletin (Denver, November 2026).
- **[Readout]** is the minutes readout, "Where the 14 minutes of a storm rebooking go".
- **[Ours]** is our own decision. Neither document states it.
- **[Q1]** points to an open question in section 9. Settle it before building that part.

## 1. Goal

Cut the average rebooking call from **14.4 to 7 minutes**. [Readout]

| Step | Now (minutes) | Target (minutes) |
|---|---|---|
| Find open flights | 5.4 | 3.2 for these three together |
| Check waiver rules | 3.0 | |
| Reseat party | 2.2 | |
| Confirm and notify | 2.0 | 2.0, unchanged |
| Document booking | 1.8 | 1.8, unchanged |

The first three steps take 10.6 minutes today. Hold time averages another 3.5 minutes, is logged separately and is not part of this target. [Readout]

## 2. Inputs

**Fields the bulletin names**

| File | Fields |
|---|---|
| `cancelled_bookings_denver_storm.csv` | `waiver_eligible`, `fare_class`, `fare_paid_usd`, `earliest_acceptable_departure` |
| `flight_seat_availability.csv` | `flight_status`, `departure_datetime`, `fare_class_open` |

**Also needed, but the bulletin gives no field name [Q1]:** confirmation number, party size, origin and destination, flight number, arrival time, number of open seats, and the open fare on the new flight.

**Entered by the agent:** the date of the request, what the passenger asked for, and which travelers are children. [Ours]

## 3. What the assistant suggests and what the agent confirms

The assistant never books, charges or sends anything. [Ours]

| | The assistant suggests | The agent confirms before booking |
|---|---|---|
| Flight | Valid flights only (section 4) | The passenger accepts this flight |
| Fare | The fare treatment and its clause (section 5) | The fare is explained, and the passenger agrees to any charge |
| Party | Ways to split it (section 6) | The party agrees to the split and to who flies on which flight |
| Record | A draft booking note | The final booking and note are correct |

All the confirmations that apply must be recorded before the agent can book. [Ours] Nobody can change `waiver_eligible`: the flag is the decision. [1.3, 1.4]

## 4. Which flights are valid

A flight is valid only if it passes every check:

1. It departs from 18 to 23 November 2026, inclusive. [2.1] For non-covered bookings, applying this window is our decision. [Ours, Q2]
2. It keeps the original origin and destination airports. [2.2, 4.3]
3. Its `flight_status` is not cancelled. Scheduled and delayed flights are allowed. [2.3, 4.3] Show the status, so a delay is visible. [Ours]
4. Its `departure_datetime` is at or after `earliest_acceptable_departure`. [2.4, 4.3]

Never offer a flight that fails check 4, even if it has open seats. [2.4]

## 5. Fare rules

Read `waiver_eligible` first, then use one column only.

| | `true`: Section 3 | `false`: Section 4 |
|---|---|---|
| Fare difference | None, collected or refunded [3.1] | Collected if the open fare is higher, for all four fare classes [4.1] |
| Fare paid | `fare_paid_usd` carries over unchanged [3.2] | Original `fare_class` rules apply [4.1] |
| Fare class | `fare_class_open` need not match `fare_class`. The customer keeps the original benefits [3.3] | Change permitted for all four fare classes [4.1] |
| Change fees | No change fee or same-day change charge [3.4] | The bulletin gives no amount [Q3] |
| Unused value | No refund of a lower fare [3.1] | Wanna Get Away and Wanna Get Away Plus: per standard fare rules. Anytime and Business Select: refundable per standard rules [4.1, Q3] |
| Booking note | `STORM WAIVER DEN NOV26`, then the original confirmation number [3.6] | Never add that line [4.4] |

Loyalty tier never changes the fare difference. [4.2]

## 6. When a family of four doesn't fit

Use these steps when the earliest valid flight has fewer than four open seats, for example three. [Ours]

1. **Together:** find the earliest valid flight with four open seats. Seats need not be side by side. [Ours]
2. **Three and one:** find valid flights with three open seats and one open seat. The person flying alone must be an adult. [Ours]
3. **Two and two:** find two valid flights with two open seats each. Prefer this to three and one only if the whole family arrives sooner, judged by when the last person lands. [Ours]
4. **Show** the best option together beside the best split, with every arrival time. The family chooses and the agent confirms. [Ours, Q4]
5. **Recheck** status, departure time and open seats just before booking. If a flight no longer passes, stop and search again. [Ours]

**When only three seats are side by side (added for the agent page).** This comes from the handoff acceptance criteria and goes before the steps above. [Criteria]

- It applies to a party of four whose best available flight has a largest block of exactly three seats side by side (`open_seats_adjacent_max` = 3), even if a fourth seat is open elsewhere on that flight. It applies even when the booking says the party must sit together, and the agent sees that note.
- Three travelers, including the lead passenger, go on that flight. The fourth, an adult, goes on another valid flight. The status is `split_party_confirm`.
- Best available means the soonest valid flight with at least three open seats. If all four can sit side by side on a flight landing within 24 hours of it, they take that flight instead. [Ours]
- The agent still sees the soonest flight for all four and the first where all four sit side by side.

**Rules for every split**

- Every child flies with an adult from the party. Drop any split that breaks this. [Ours]
- Every flight used must be valid under section 4. [3.5]
- On an eligible booking, a split adds no fare difference, change fee or penalty for anyone. [3.5]
- On an eligible booking, the same waiver line and original confirmation number go on each rebooked flight. [3.6]

These steps cover parties of four only. [Q5]

## 7. When no flight works

| Case | What the assistant does |
|---|---|
| **A. The request was made after 23 November** | Name the limit [2.5]. Show no flights. Draft the handoff. |
| **B. The request was made by 23 November, for travel outside 18 to 23 November or a different airport** | Name the limit [2.1, 2.2, 2.5, 4.3]. Don't quote or book the request. Show any valid flights [Ours]. If there are none, or the passenger declines them, draft the handoff. |
| **C. The request is within the limits, but no valid flight or allowed split has the seats** | Say that no flight works, then draft the handoff [Ours, Q6]. |

**The handoff** goes to Revenue Management for manual review. [2.5, 4.3] It holds the confirmation number, party size, what the passenger asked for, and the limit with its clause (or "no flight works"). The agent checks it and sends it. The agent also tells the passenger that nothing is booked yet and approval is not guaranteed. [Ours, Q7]

## 8. Worked example and acceptance tests

**Made-up sample data.** Two adults and two children, Denver (DEN) to Phoenix (PHX). `waiver_eligible` = true, `fare_paid_usd` = 612.00, `earliest_acceptable_departure` = 19 November 09:00, confirmation number SAMPLE1. The request is made on 18 November.

| Flight | Departs | Arrives | Status | Open seats | Result |
|---|---|---|---|---|---|
| A | 19 Nov 08:10 | 19 Nov 10:05 | scheduled | 4 | Not valid: too early [2.4] |
| B | 19 Nov 10:30 | 19 Nov 12:25 | cancelled | 5 | Not valid: cancelled [2.3] |
| C | 19 Nov 11:40 | 19 Nov 13:35 | scheduled | 3 | Valid |
| D | 19 Nov 14:15 | 19 Nov 16:10 | scheduled | 2 | Valid |
| E | 20 Nov 07:30 | 20 Nov 09:25 | scheduled | 6 | Valid |

The assistant shows:

- **Together:** all four on E, arriving 20 November at 09:25.
- **Split:** one adult and both children on C, arriving at 13:35. The other adult on D, arriving at 16:10 the same day.

Two and two on C and D also lands the last person at 16:10. That is no sooner, so three and one stays the best split. Either choice costs nothing extra, and the 612.00 carries over. [3.1, 3.2, 3.5]

If the family picks the split, the agent confirms who flies where, the assistant rechecks C and D, and the agent books. Both notes start `STORM WAIVER DEN NOV26 SAMPLE1`. [3.6]

**Acceptance tests**

| # | Given | Then |
|---|---|---|
| 1 | The sample data above | It shows E beside the C and D split, and never offers A or B |
| 2 | Flight D has one open seat | It still suggests three on C and one on D |
| 3 | The sample family, two seats on each of two flights landing 13:35 and 14:30, and three seats on a flight landing 16:10 | It suggests two and two, with one adult and one child on each flight |
| 4 | One adult and three children, and no valid flight with four seats | It suggests no split and drafts the handoff |
| 5 | A valid flight has status delayed | It can be offered, and the delay is shown |
| 6 | A flight departs exactly at `earliest_acceptable_departure` | It can be offered |
| 7 | Flights on 17, 18, 23 and 24 November | Only 18 and 23 November can be offered |
| 8 | Eligible booking, higher open fare | Amount due is 0 |
| 9 | Eligible booking, lower open fare | Refund is 0 |
| 10 | `waiver_eligible` = false, higher open fare | It shows the fare difference as due and leaves out the waiver line |
| 11 | `waiver_eligible` = false on a storm route and date | It still uses Section 4 and offers no way to change the flag |
| 12 | Same booking with each loyalty tier | The fare difference is identical |
| 13 | Made by 23 November, asks for another airport | It quotes nothing for that airport, cites 2.2 and shows valid flights for the original pair |
| 14 | Made on 24 November | It shows no flights, cites 2.5 and drafts the handoff |
| 15 | Any required confirmation is missing | Booking is blocked |
| 16 | A seat is gone at the recheck | Booking is blocked and the search runs again |
| 17 | A handoff is drafted | Nothing is sent until the agent sends it |
| 18 | Party of four, best flight has three seats side by side | Three go on that flight and one on another valid flight, as `split_party_confirm` |

**Success measure:** the five steps average 7 minutes or less, on completed calls where every step is timed. This is the same basis as the 14.4 baseline. [Readout]

## 9. Open questions

1. **Q1. Field names.** What are the fields for the inputs listed in section 2 without a name? Is `fare_paid_usd` per person or per booking?
2. **Q2. Date window for non-covered bookings.** Clause 4.3 applies 2.2 to 2.4 to them, but not 2.1. Clause 2.5 sends any travel outside the window to Revenue Management. Does the window bind them?
3. **Q3. Non-covered charges.** What change fee applies, if any? What are the "standard fare rules" for unused value? Is the fare difference measured against `fare_paid_usd`?
4. **Q4. Splitting by choice.** Clause 3.5 allows a split "when inventory does not allow the party to travel together". Does that still hold when a later flight has room for everyone? Showing both options depends on a yes.
5. **Q5. Other party sizes.** How should parties of two, three, or five or more be split?
6. **Q6. No seats left.** The bulletin doesn't say where to send a request that is within the limits but has no flight. Will Revenue Management take it?
7. **Q7. Reaching Revenue Management.** How do agents reach them, and how quickly do they reply?
8. **Q8. Too-early requests.** Clause 4.3 sends these to Revenue Management for non-covered bookings. Clause 2.5 doesn't mention them for eligible ones. Should both go?
9. **Q9. Time zone.** Which one decides the 18 and 23 November cutoffs?
10. **Q10. Connections.** The readout says an onward connection limits which flights work. The bulletin has no connection rule or field. How should the assistant handle one?
