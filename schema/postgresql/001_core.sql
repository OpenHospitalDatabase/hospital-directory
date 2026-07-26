-- OHDB Hospital Directory
-- PostgreSQL v0.1 core schema
--
-- Design:
--   1. Stable searchable fields use relational columns.
--   2. Unstable optional fields use JSONB extensions.
--   3. Source payloads are retained verbatim in source_records.
--   4. source_claims is an evidence log, not the public read model.

begin;

create extension if not exists pgcrypto;
create extension if not exists pg_trgm;

create table data_sources (
  id uuid primary key default gen_random_uuid(),
  source_key text not null unique,
  name text not null,
  source_type text not null check (
    source_type in (
      'health_authority',
      'hospital_official',
      'government_open_data',
      'map',
      'commercial',
      'community',
      'manual',
      'other'
    )
  ),
  base_url text,
  terms_url text,
  redistribution_status text not null default 'unknown' check (
    redistribution_status in ('allowed', 'restricted', 'unknown')
  ),
  reliability_level smallint not null default 3
    check (reliability_level between 1 and 5),
  metadata jsonb not null default '{}'::jsonb
    check (jsonb_typeof(metadata) = 'object'),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table source_snapshots (
  id uuid primary key default gen_random_uuid(),
  source_id uuid not null references data_sources(id),
  source_url text not null,
  fetched_at timestamptz not null,
  http_status integer,
  content_type text,
  content_sha256 text,
  raw_storage_uri text,
  response_metadata jsonb not null default '{}'::jsonb
    check (jsonb_typeof(response_metadata) = 'object'),
  collector_name text,
  collector_version text,
  created_at timestamptz not null default now(),
  unique (source_id, source_url, fetched_at)
);

create index source_snapshots_source_time_idx
  on source_snapshots (source_id, fetched_at desc);

create index source_snapshots_hash_idx
  on source_snapshots (content_sha256)
  where content_sha256 is not null;

create table source_records (
  id uuid primary key default gen_random_uuid(),
  snapshot_id uuid not null references source_snapshots(id) on delete cascade,
  external_record_id text,
  entity_hint text,
  raw_name text,
  capture_kind text not null default 'verbatim' check (
    capture_kind in ('verbatim', 'derived_evidence')
  ),
  source_schema_version text,
  raw_payload jsonb not null,
  captured_at timestamptz not null,
  created_at timestamptz not null default now(),
  unique (snapshot_id, external_record_id)
);

create index source_records_raw_name_trgm_idx
  on source_records using gin (raw_name gin_trgm_ops);

create table hospitals (
  id uuid primary key default gen_random_uuid(),
  canonical_name text not null,
  institution_code text,
  registration_number text,
  country_code char(2) not null default 'CN',
  province_code text,
  province_name text,
  city_code text,
  city_name text,
  district_code text,
  district_name text,
  grade_level text,
  grade_class text,
  grade_label text,
  status text not null default 'unknown' check (
    status in ('active', 'merged', 'closed', 'planned', 'unknown')
  ),
  extensions jsonb not null default '{}'::jsonb
    check (jsonb_typeof(extensions) = 'object'),
  schema_version text not null default '0.1.0',
  last_verified_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create unique index hospitals_institution_code_uidx
  on hospitals (institution_code)
  where institution_code is not null;

create unique index hospitals_registration_number_uidx
  on hospitals (registration_number)
  where registration_number is not null;

create index hospitals_name_trgm_idx
  on hospitals using gin (canonical_name gin_trgm_ops);

create index hospitals_region_grade_idx
  on hospitals (province_code, city_code, district_code, grade_label, status);

create table hospital_aliases (
  id uuid primary key default gen_random_uuid(),
  hospital_id uuid not null references hospitals(id) on delete cascade,
  alias text not null,
  alias_type text not null default 'alias' check (
    alias_type in ('short_name', 'former_name', 'common_name', 'english_name', 'alias')
  ),
  is_current boolean not null default true,
  valid_from date,
  valid_to date,
  source_record_id uuid references source_records(id),
  created_at timestamptz not null default now(),
  unique (hospital_id, alias, alias_type)
);

create index hospital_aliases_alias_trgm_idx
  on hospital_aliases using gin (alias gin_trgm_ops);

create table campuses (
  id uuid primary key default gen_random_uuid(),
  hospital_id uuid not null references hospitals(id) on delete cascade,
  name text not null,
  is_main boolean not null default false,
  province_code text,
  province_name text,
  city_code text,
  city_name text,
  district_code text,
  district_name text,
  address text,
  longitude numeric(10, 7),
  latitude numeric(10, 7),
  coordinate_system text not null default 'unknown' check (
    coordinate_system in ('WGS84', 'GCJ02', 'BD09', 'unknown')
  ),
  status text not null default 'unknown' check (
    status in ('active', 'renovating', 'closed', 'planned', 'unknown')
  ),
  extensions jsonb not null default '{}'::jsonb
    check (jsonb_typeof(extensions) = 'object'),
  last_verified_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (hospital_id, name),
  unique (hospital_id, id)
);

create unique index campuses_one_main_uidx
  on campuses (hospital_id)
  where is_main and status = 'active';

create index campuses_hospital_idx on campuses (hospital_id);

create index campuses_region_idx
  on campuses (province_code, city_code, district_code, status);

create table hospital_channels (
  id uuid primary key default gen_random_uuid(),
  hospital_id uuid not null references hospitals(id) on delete cascade,
  campus_id uuid,
  channel_type text not null check (
    channel_type in (
      'official_website',
      'phone',
      'email',
      'wechat',
      'mini_program',
      'app',
      'appointment',
      'internet_hospital',
      'other'
    )
  ),
  label text,
  value text not null,
  is_official boolean not null default false,
  status text not null default 'unknown' check (
    status in ('verified', 'suspected', 'inactive', 'unknown')
  ),
  extensions jsonb not null default '{}'::jsonb
    check (jsonb_typeof(extensions) = 'object'),
  source_record_id uuid references source_records(id),
  last_verified_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  foreign key (hospital_id, campus_id)
    references campuses(hospital_id, id) on delete cascade
);

create index hospital_channels_lookup_idx
  on hospital_channels (hospital_id, campus_id, channel_type, status);

create unique index hospital_channels_hospital_level_uidx
  on hospital_channels (hospital_id, channel_type, value)
  where campus_id is null;

create unique index hospital_channels_campus_level_uidx
  on hospital_channels (campus_id, channel_type, value)
  where campus_id is not null;

create table source_claims (
  id uuid primary key default gen_random_uuid(),
  entity_type text not null check (
    entity_type in ('hospital', 'campus', 'channel', 'alias')
  ),
  entity_id uuid not null,
  field_path text not null,
  claimed_value jsonb not null,
  source_record_id uuid not null references source_records(id),
  confidence_level smallint not null default 3
    check (confidence_level between 1 and 5),
  review_status text not null default 'pending' check (
    review_status in ('pending', 'accepted', 'rejected', 'conflicted', 'stale')
  ),
  valid_from date,
  valid_to date,
  reviewed_at timestamptz,
  review_note text,
  created_at timestamptz not null default now()
);

create index source_claims_entity_field_idx
  on source_claims (entity_type, entity_id, field_path, review_status);

create index source_claims_source_record_idx
  on source_claims (source_record_id);

create unique index source_claims_record_entity_field_uidx
  on source_claims (source_record_id, entity_type, entity_id, field_path);

create table dataset_releases (
  version text primary key,
  schema_version text not null,
  status text not null default 'draft' check (
    status in ('draft', 'published', 'withdrawn')
  ),
  record_count integer not null default 0 check (record_count >= 0),
  manifest jsonb not null default '{}'::jsonb
    check (jsonb_typeof(manifest) = 'object'),
  artifact_uri text,
  artifact_sha256 text,
  generated_from_commit text,
  published_at timestamptz,
  created_at timestamptz not null default now()
);

comment on column hospitals.extensions is
  'Unstable optional attributes. Promote frequently queried or constrained fields through a migration.';

comment on column source_records.raw_payload is
  'Captured source record or an explicitly marked evidence projection; never use as the public read model.';

comment on column source_records.capture_kind is
  'verbatim means the payload was retained as received; derived_evidence means it was reconstructed from field-level evidence.';

comment on table source_claims is
  'Evidence and review log for source assertions; not an EAV replacement for canonical entities.';

commit;
