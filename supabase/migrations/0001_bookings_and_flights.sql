-- Column names match the two CSV files. Times are local airport times, as written.
create table public.cancelled_bookings (
  booking_id text primary key,
  party_size int not null check (party_size > 0),
  lead_passenger_name text not null,
  cancelled_flight_no text not null,
  origin_airport text not null,
  destination_airport text not null,
  scheduled_departure timestamp not null,
  cancellation_time timestamp not null,
  fare_class text not null,
  fare_paid_usd numeric(10, 2) not null,
  waiver_eligible boolean not null,
  onward_connection_flight_no text,
  has_checked_bags boolean not null,
  needs_wheelchair_assist boolean not null,
  travels_with_infant boolean not null,
  loyalty_tier text not null,
  hotel_voucher_issued boolean not null,
  earliest_acceptable_departure timestamp not null,
  agent_note text
);

create table public.flight_seat_availability (
  flight_no text primary key,
  origin_airport text not null,
  destination_airport text not null,
  departure_datetime timestamp not null,
  arrival_datetime timestamp not null,
  aircraft_type text not null,
  open_seats_total int not null check (open_seats_total >= 0),
  open_seats_adjacent_max int not null check (open_seats_adjacent_max between 0 and open_seats_total),
  fare_class_open text not null,
  base_fare_usd numeric(10, 2) not null,
  flight_status text not null check (flight_status in ('scheduled', 'delayed', 'cancelled')),
  weather_risk_flag boolean not null
);

create index on public.flight_seat_availability (origin_airport, destination_airport, departure_datetime);

-- No policies on purpose: only the server's secret key can read passenger data.
alter table public.cancelled_bookings enable row level security;
alter table public.flight_seat_availability enable row level security;
