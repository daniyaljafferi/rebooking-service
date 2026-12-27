-- One saved suggestion per booking, and the agent's decision on it.
create table public.suggestions (
  booking_id text primary key references public.cancelled_bookings (booking_id) on delete cascade,
  result jsonb not null,
  created_at timestamptz not null default now()
);

-- A row here means an agent clicked Confirm. The flight itself is booked in Southwest's own systems.
create table public.confirmations (
  booking_id text primary key references public.cancelled_bookings (booking_id),
  suggestion_status text not null check (suggestion_status in ('ready_to_confirm', 'split_party_confirm')),
  flights jsonb not null,
  agreed jsonb not null,
  seconds_open numeric(8, 1) check (seconds_open >= 0),
  confirmed_at timestamptz not null default now()
);

-- No policies on purpose: only the server's secret key can read or write these.
alter table public.suggestions enable row level security;
alter table public.confirmations enable row level security;
