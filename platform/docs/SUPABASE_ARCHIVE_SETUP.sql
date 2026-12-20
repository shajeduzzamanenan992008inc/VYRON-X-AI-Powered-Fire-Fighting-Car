-- VYRON-X durable event/telemetry archive. Run once in Supabase SQL Editor.
-- Only server-side Secret/service_role keys are intended to access this table.
create table if not exists public.vyron_records (
  record_id text primary key,
  sequence bigint,
  record_type text not null,
  recorded_at timestamptz not null,
  payload jsonb not null,
  created_at timestamptz not null default now()
);
create index if not exists vyron_records_type_time_idx
  on public.vyron_records(record_type,recorded_at desc);
alter table public.vyron_records enable row level security;
revoke all on table public.vyron_records from anon,authenticated;
grant select,insert,update,delete on table public.vyron_records to service_role;
comment on table public.vyron_records is 'Private server-managed VYRON-X event and telemetry archive.';

-- Private bucket for camera MP4 recordings uploaded by the server-side TUS worker.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('vyron-media', 'vyron-media', false, 5368709120, array['video/mp4'])
on conflict (id) do update
set public = false,
    file_size_limit = 5368709120,
    allowed_mime_types = array['video/mp4'];
