-- Web study storage. Paste this whole file into the Supabase SQL editor and press Run (once per project;
-- re-running is safe). The browser (anon key) can only call the three functions below; the tables are
-- read with the service key by fetch_sessions.py.
--
-- Delete a test session (pid 999) so that link can be used again:
--   delete from events where sid = (select sid from sessions where pid = 999);
--   delete from sessions where pid = 999;

create table if not exists sessions (
  pid int primary key,
  sid uuid unique not null,
  device jsonb,
  started_at timestamptz default now(),
  finished_at timestamptz
);

create table if not exists events (
  id bigserial,
  sid uuid not null references sessions(sid),
  seq int not null,
  payload jsonb not null,
  created_at timestamptz default now(),
  unique (sid, seq)
);

-- RLS on, no policies: anon/authenticated cannot read or write the tables directly.
alter table sessions enable row level security;
alter table events enable row level security;
revoke all on sessions, events from anon, authenticated;
grant select on sessions, events to service_role;

-- true = this sid now holds the pid (or already did: a repeated claim); false = pid used by another session.
create or replace function claim_session(p_pid int, p_sid uuid, p_device jsonb) returns boolean
language plpgsql security definer set search_path = public as $$
begin
  if p_pid is null or p_pid not between 0 and 999 then raise exception 'bad pid'; end if;
  if octet_length(p_device::text) > 10000 then raise exception 'device too large'; end if;
  insert into sessions (pid, sid, device) values (p_pid, p_sid, p_device) on conflict do nothing;
  return exists (select 1 from sessions where pid = p_pid and sid = p_sid);
end $$;

-- p_events = [{"seq": n, "payload": {...}}, ...]; repeats of a (sid, seq) are ignored, so retries are safe.
-- Returns the number of rows actually inserted.
create or replace function log_events(p_sid uuid, p_events jsonb) returns int
language plpgsql security definer set search_path = public as $$
declare n int;
begin
  if not exists (select 1 from sessions where sid = p_sid and finished_at is null) then
    raise exception 'unknown or finished session';
  end if;
  if jsonb_typeof(p_events) <> 'array' or jsonb_array_length(p_events) > 500
     or octet_length(p_events::text) > 1000000 then
    raise exception 'bad batch';
  end if;
  insert into events (sid, seq, payload)
    select p_sid, (e->>'seq')::int, e->'payload' from jsonb_array_elements(p_events) e
    on conflict (sid, seq) do nothing;
  get diagnostics n = row_count;
  return n;
end $$;

create or replace function finish_session(p_sid uuid) returns void
language plpgsql security definer set search_path = public as $$
begin
  update sessions set finished_at = now() where sid = p_sid and finished_at is null;
end $$;

revoke execute on function claim_session(int, uuid, jsonb), log_events(uuid, jsonb), finish_session(uuid) from public;
grant execute on function claim_session(int, uuid, jsonb), log_events(uuid, jsonb), finish_session(uuid) to anon;
