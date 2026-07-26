-- OHDB Hospital Directory
-- PostgreSQL v0.2 admin mutation support
--
-- Adds optimistic concurrency, soft deletion and an immutable mutation audit.

begin;

alter table hospitals
  add column record_version bigint not null default 1
    check (record_version >= 1);

alter table hospitals
  add column deleted_at timestamptz;

create index hospitals_active_region_name_idx
  on hospitals (
    province_code,
    city_code,
    district_code,
    canonical_name,
    id
  )
  where deleted_at is null;

create table hospital_change_events (
  id uuid primary key default gen_random_uuid(),
  hospital_id uuid not null references hospitals(id),
  operation text not null check (
    operation in ('create', 'update', 'delete', 'restore')
  ),
  record_version bigint not null check (record_version >= 1),
  actor_id text not null,
  change_reason text not null,
  changed_fields text[] not null default '{}'::text[],
  before_data jsonb,
  after_data jsonb,
  request_id text,
  idempotency_key text,
  created_at timestamptz not null default now(),
  unique (hospital_id, record_version)
);

create unique index hospital_change_events_actor_idempotency_uidx
  on hospital_change_events (actor_id, idempotency_key)
  where idempotency_key is not null;

create index hospital_change_events_hospital_time_idx
  on hospital_change_events (hospital_id, created_at desc);

comment on column hospitals.record_version is
  'Optimistic concurrency revision used to generate the admin API ETag.';

comment on column hospitals.deleted_at is
  'Maintenance-layer soft deletion; it must not be interpreted as the hospital operational status.';

comment on table hospital_change_events is
  'Immutable audit records for authenticated admin mutations.';

commit;
