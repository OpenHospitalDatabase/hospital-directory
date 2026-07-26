-- 历史参考：全国三甲医院基础信息 API - PostgreSQL 完整关系模型草案
-- 首版实施请使用 001_core.sql；本文件不再作为迁移入口。
-- Created: 2026-07-06

create extension if not exists pgcrypto;

create table admin_regions (
  code text primary key,
  name text not null,
  parent_code text references admin_regions(code),
  level text not null check (level in ('province', 'city', 'district')),
  full_name text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table data_sources (
  id bigserial primary key,
  name text not null,
  source_type text not null,
  base_url text,
  owner text,
  license_note text,
  reliability_level smallint not null default 3 check (reliability_level between 1 and 5),
  refresh_policy text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table source_snapshots (
  id bigserial primary key,
  source_id bigint not null references data_sources(id),
  source_url text not null,
  fetched_at timestamptz not null default now(),
  content_hash text,
  raw_storage_uri text,
  http_status integer,
  parser_version text,
  created_at timestamptz not null default now()
);

create table source_records (
  id bigserial primary key,
  snapshot_id bigint not null references source_snapshots(id),
  external_record_id text,
  entity_hint text,
  raw_name text,
  raw_payload jsonb not null,
  captured_at timestamptz not null default now(),
  unique (snapshot_id, external_record_id)
);

create table hospitals (
  id uuid primary key default gen_random_uuid(),
  canonical_name text not null,
  display_name text,
  short_name text,
  english_name text,
  hospital_kind text,
  ownership_type text,
  operation_nature text,
  grade_level text,
  grade_class text,
  grade_label text,
  registration_no text,
  license_no text,
  unified_social_credit_code text,
  legal_representative text,
  principal text,
  established_year integer,
  province_code text references admin_regions(code),
  city_code text references admin_regions(code),
  district_code text references admin_regions(code),
  status text not null default 'active' check (status in ('active', 'merged', 'closed', 'unknown')),
  last_verified_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create unique index hospitals_registration_no_uidx
  on hospitals (registration_no)
  where registration_no is not null;

create index hospitals_name_idx on hospitals using gin (to_tsvector('simple', canonical_name));
create index hospitals_region_grade_idx on hospitals (province_code, city_code, district_code, grade_label, status);

create table hospital_profiles (
  id bigserial primary key,
  hospital_id uuid not null references hospitals(id) on delete cascade,
  profile_type text not null default 'overview',
  title text,
  content text not null,
  source_id bigint references data_sources(id),
  source_record_id bigint references source_records(id),
  review_status text not null default 'pending' check (review_status in ('pending', 'accepted', 'rejected', 'conflicted', 'stale')),
  last_verified_at timestamptz,
  created_at timestamptz not null default now(),
  unique (hospital_id, profile_type, title)
);

create table hospital_aliases (
  id bigserial primary key,
  hospital_id uuid not null references hospitals(id) on delete cascade,
  alias text not null,
  alias_type text not null default 'alias',
  source_id bigint references data_sources(id),
  source_record_id bigint references source_records(id),
  valid_from date,
  valid_to date,
  is_current boolean not null default true,
  created_at timestamptz not null default now(),
  unique (hospital_id, alias, alias_type)
);

create index hospital_aliases_alias_idx on hospital_aliases using gin (to_tsvector('simple', alias));

create table hospital_external_ids (
  id bigserial primary key,
  hospital_id uuid not null references hospitals(id) on delete cascade,
  source_id bigint references data_sources(id),
  id_type text not null,
  external_id text not null,
  url text,
  first_seen_at timestamptz not null default now(),
  last_seen_at timestamptz not null default now(),
  unique (id_type, external_id)
);

create table campuses (
  id uuid primary key default gen_random_uuid(),
  hospital_id uuid not null references hospitals(id) on delete cascade,
  name text not null,
  campus_type text not null default 'campus',
  is_main boolean not null default false,
  province_code text references admin_regions(code),
  city_code text references admin_regions(code),
  district_code text references admin_regions(code),
  address text,
  address_detail text,
  longitude numeric(10, 7),
  latitude numeric(10, 7),
  coordinate_system text not null default 'unknown' check (coordinate_system in ('WGS84', 'GCJ02', 'BD09', 'unknown')),
  raw_coordinate_text text,
  geo_source text,
  transport_note text,
  status text not null default 'active' check (status in ('active', 'renovating', 'closed', 'unknown')),
  opened_on date,
  closed_on date,
  source_id bigint references data_sources(id),
  source_record_id bigint references source_records(id),
  last_verified_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (hospital_id, name)
);

create index campuses_hospital_idx on campuses (hospital_id);
create index campuses_region_idx on campuses (province_code, city_code, district_code, status);
create index campuses_geo_idx on campuses (longitude, latitude);
create unique index campuses_one_main_per_hospital_uidx
  on campuses (hospital_id)
  where is_main = true and status = 'active';

create table campus_contacts (
  id bigserial primary key,
  hospital_id uuid not null references hospitals(id) on delete cascade,
  campus_id uuid references campuses(id) on delete cascade,
  contact_type text not null,
  label text,
  value text not null,
  extension text,
  is_public boolean not null default true,
  source_id bigint references data_sources(id),
  last_verified_at timestamptz,
  created_at timestamptz not null default now()
);

create index campus_contacts_lookup_idx on campus_contacts (hospital_id, campus_id, contact_type);

create table web_presences (
  id bigserial primary key,
  hospital_id uuid not null references hospitals(id) on delete cascade,
  campus_id uuid references campuses(id) on delete cascade,
  platform text not null,
  title text,
  url text not null,
  account_id text,
  qr_asset_id bigint,
  is_official boolean not null default false,
  verified_status text not null default 'suspected' check (verified_status in ('verified', 'suspected', 'inactive')),
  source_id bigint references data_sources(id),
  last_verified_at timestamptz,
  created_at timestamptz not null default now(),
  unique (hospital_id, campus_id, platform, url)
);

create table hospital_media_assets (
  id bigserial primary key,
  hospital_id uuid not null references hospitals(id) on delete cascade,
  campus_id uuid references campuses(id) on delete cascade,
  asset_type text not null,
  title text,
  storage_provider text not null,
  bucket_name text,
  object_key text,
  storage_path text not null,
  public_url text,
  source_url text,
  mime_type text,
  file_size_bytes bigint,
  width_px integer,
  height_px integer,
  sha256 text,
  copyright_note text,
  source_id bigint references data_sources(id),
  source_record_id bigint references source_records(id),
  review_status text not null default 'pending' check (review_status in ('pending', 'accepted', 'rejected', 'conflicted', 'stale')),
  last_verified_at timestamptz,
  created_at timestamptz not null default now()
);

create index hospital_media_assets_lookup_idx on hospital_media_assets (hospital_id, campus_id, asset_type, review_status);

alter table web_presences
  add constraint web_presences_qr_asset_fk
  foreign key (qr_asset_id) references hospital_media_assets(id);

create table hospital_grade_history (
  id bigserial primary key,
  hospital_id uuid not null references hospitals(id) on delete cascade,
  grade_level text not null,
  grade_class text,
  grade_label text not null,
  authority text,
  announced_on date,
  effective_from date,
  effective_to date,
  source_id bigint references data_sources(id),
  source_record_id bigint references source_records(id),
  evidence_url text,
  review_status text not null default 'pending' check (review_status in ('pending', 'accepted', 'rejected', 'conflicted', 'stale')),
  created_at timestamptz not null default now()
);

create index hospital_grade_current_idx on hospital_grade_history (hospital_id, grade_label, effective_to, review_status);

create table hospital_metrics (
  id bigserial primary key,
  hospital_id uuid not null references hospitals(id) on delete cascade,
  campus_id uuid references campuses(id) on delete cascade,
  metric_year integer not null,
  beds_total integer,
  beds_open integer,
  outpatient_visits_annual bigint,
  daily_outpatient_visits integer,
  staff_total integer,
  doctors_total integer,
  nurses_total integer,
  source_id bigint references data_sources(id),
  source_record_id bigint references source_records(id),
  confidence_level smallint not null default 3 check (confidence_level between 1 and 5),
  note text,
  created_at timestamptz not null default now(),
  unique (hospital_id, campus_id, metric_year, source_id)
);

create table hospital_relationships (
  id bigserial primary key,
  hospital_id uuid not null references hospitals(id) on delete cascade,
  relationship_type text not null check (
    relationship_type in (
      'medical_partnership',
      'medical_alliance',
      'medical_group',
      'supervising_authority',
      'parent',
      'branch',
      'managed_by',
      'affiliated_university',
      'other'
    )
  ),
  related_hospital_id uuid references hospitals(id) on delete set null,
  related_name text not null,
  relationship_label text,
  valid_from date,
  valid_to date,
  source_id bigint references data_sources(id),
  source_record_id bigint references source_records(id),
  evidence_url text,
  review_status text not null default 'pending' check (review_status in ('pending', 'accepted', 'rejected', 'conflicted', 'stale')),
  last_verified_at timestamptz,
  created_at timestamptz not null default now()
);

create index hospital_relationships_lookup_idx
  on hospital_relationships (hospital_id, relationship_type, review_status);
create index hospital_relationships_related_hospital_idx
  on hospital_relationships (related_hospital_id)
  where related_hospital_id is not null;
create unique index hospital_relationships_identity_uidx
  on hospital_relationships (hospital_id, relationship_type, related_name)
  where review_status <> 'rejected';

create table department_dictionary (
  id bigserial primary key,
  standard_code text unique,
  name text not null,
  parent_id bigint references department_dictionary(id),
  category text,
  created_at timestamptz not null default now()
);

create table hospital_rankings (
  id bigserial primary key,
  hospital_id uuid not null references hospitals(id) on delete cascade,
  department_id bigint references department_dictionary(id),
  ranking_name text not null,
  ranking_year integer,
  specialty_field text,
  rank_no integer not null check (rank_no > 0),
  ranking_scope text not null default 'unknown' check (ranking_scope in ('national', 'province', 'city', 'specialty', 'unknown')),
  source_id bigint references data_sources(id),
  source_record_id bigint references source_records(id),
  evidence_url text,
  review_status text not null default 'pending' check (review_status in ('pending', 'accepted', 'rejected', 'conflicted', 'stale')),
  last_verified_at timestamptz,
  created_at timestamptz not null default now()
);

create index hospital_rankings_lookup_idx
  on hospital_rankings (hospital_id, ranking_year, ranking_name, specialty_field, review_status);
create unique index hospital_rankings_identity_uidx
  on hospital_rankings (hospital_id, coalesce(department_id, 0), ranking_name, coalesce(ranking_year, 0), coalesce(specialty_field, ''))
  where review_status <> 'rejected';

create table hospital_departments (
  id bigserial primary key,
  hospital_id uuid not null references hospitals(id) on delete cascade,
  campus_id uuid references campuses(id) on delete cascade,
  department_id bigint references department_dictionary(id),
  raw_name text not null,
  department_level text,
  is_key_specialty boolean not null default false,
  source_id bigint references data_sources(id),
  source_record_id bigint references source_records(id),
  last_verified_at timestamptz,
  created_at timestamptz not null default now()
);

create index hospital_departments_lookup_idx on hospital_departments (hospital_id, campus_id, is_key_specialty);

create table hospital_department_profiles (
  id bigserial primary key,
  hospital_department_id bigint not null references hospital_departments(id) on delete cascade,
  description text,
  description_source_text text,
  expertise_text text,
  expertise_source_text text,
  source_id bigint references data_sources(id),
  source_record_id bigint references source_records(id),
  review_status text not null default 'pending' check (review_status in ('pending', 'accepted', 'rejected', 'conflicted', 'stale')),
  last_verified_at timestamptz,
  created_at timestamptz not null default now(),
  unique (hospital_department_id, source_id)
);

create table hospital_department_registration_mappings (
  id bigserial primary key,
  hospital_department_id bigint not null references hospital_departments(id) on delete cascade,
  registration_department_name text not null,
  superior_name text,
  source_text text,
  source_id bigint references data_sources(id),
  source_record_id bigint references source_records(id),
  review_status text not null default 'pending' check (review_status in ('pending', 'accepted', 'rejected', 'conflicted', 'stale')),
  last_verified_at timestamptz,
  created_at timestamptz not null default now()
);

create index hospital_department_registration_lookup_idx
  on hospital_department_registration_mappings (registration_department_name, review_status);
create unique index hospital_department_registration_identity_uidx
  on hospital_department_registration_mappings (hospital_department_id, registration_department_name, coalesce(superior_name, ''))
  where review_status <> 'rejected';

create table hospital_strengths (
  id bigserial primary key,
  hospital_id uuid not null references hospitals(id) on delete cascade,
  campus_id uuid references campuses(id) on delete cascade,
  department_id bigint references department_dictionary(id),
  strength_type text not null,
  name text not null,
  level text,
  authority text,
  announced_on date,
  source_id bigint references data_sources(id),
  source_record_id bigint references source_records(id),
  evidence_url text,
  review_status text not null default 'pending' check (review_status in ('pending', 'accepted', 'rejected', 'conflicted', 'stale')),
  last_verified_at timestamptz,
  created_at timestamptz not null default now()
);

create index hospital_strengths_lookup_idx on hospital_strengths (hospital_id, campus_id, strength_type, review_status);

create table hospital_clinical_expertise (
  id bigserial primary key,
  hospital_id uuid not null references hospitals(id) on delete cascade,
  campus_id uuid references campuses(id) on delete cascade,
  department_id bigint references department_dictionary(id),
  expertise_type text not null check (
    expertise_type in (
      'disease',
      'disease_category',
      'symptom',
      'surgery',
      'surgery_category',
      'non_surgical_treatment',
      'non_surgical_treatment_category'
    )
  ),
  name text not null,
  ontology_ref_type text,
  ontology_ref_key text,
  source_id bigint references data_sources(id),
  source_record_id bigint references source_records(id),
  confidence_level smallint not null default 3 check (confidence_level between 1 and 5),
  review_status text not null default 'pending' check (review_status in ('pending', 'accepted', 'rejected', 'conflicted', 'stale')),
  last_verified_at timestamptz,
  created_at timestamptz not null default now()
);

create index hospital_clinical_expertise_lookup_idx
  on hospital_clinical_expertise (hospital_id, department_id, expertise_type, review_status);
create index hospital_clinical_expertise_name_idx
  on hospital_clinical_expertise using gin (to_tsvector('simple', name));
create unique index hospital_clinical_expertise_identity_uidx
  on hospital_clinical_expertise (hospital_id, coalesce(campus_id, '00000000-0000-0000-0000-000000000000'::uuid), coalesce(department_id, 0), expertise_type, name)
  where review_status <> 'rejected';

create table hospital_service_notes (
  id bigserial primary key,
  hospital_id uuid not null references hospitals(id) on delete cascade,
  campus_id uuid references campuses(id) on delete cascade,
  department_id bigint references department_dictionary(id),
  note_type text not null default 'other' check (note_type in ('appointment', 'registration', 'outpatient', 'traffic', 'notice', 'other')),
  title text,
  content text not null,
  source_id bigint references data_sources(id),
  source_record_id bigint references source_records(id),
  review_status text not null default 'pending' check (review_status in ('pending', 'accepted', 'rejected', 'conflicted', 'stale')),
  last_verified_at timestamptz,
  created_at timestamptz not null default now()
);

create index hospital_service_notes_lookup_idx
  on hospital_service_notes (hospital_id, campus_id, department_id, note_type, review_status);

create table hospital_clinical_statistics (
  id bigserial primary key,
  hospital_id uuid not null references hospitals(id) on delete cascade,
  department_id bigint references department_dictionary(id),
  stat_type text not null check (stat_type in ('disease', 'operation', 'treatment', 'inhospital_treatment_outcome')),
  stat_basis text,
  total_count bigint,
  first_level_name text,
  second_level_name text,
  item_count bigint,
  probability numeric(8, 6),
  source_id bigint references data_sources(id),
  source_record_id bigint references source_records(id),
  review_status text not null default 'pending' check (review_status in ('pending', 'accepted', 'rejected', 'conflicted', 'stale')),
  last_verified_at timestamptz,
  created_at timestamptz not null default now()
);

create index hospital_clinical_statistics_lookup_idx
  on hospital_clinical_statistics (hospital_id, department_id, stat_type, review_status);

create table hospital_drugs (
  id bigserial primary key,
  hospital_id uuid not null references hospitals(id) on delete cascade,
  department_id bigint references department_dictionary(id),
  drug_name text not null,
  drug_type text not null,
  approval_no text,
  indication text,
  project_stage text not null default 'unknown' check (project_stage in ('research', 'clinical', 'approved', 'marketed', 'unknown')),
  source_id bigint references data_sources(id),
  source_record_id bigint references source_records(id),
  evidence_url text,
  review_status text not null default 'pending' check (review_status in ('pending', 'accepted', 'rejected', 'conflicted', 'stale')),
  last_verified_at timestamptz,
  created_at timestamptz not null default now()
);

create index hospital_drugs_lookup_idx on hospital_drugs (hospital_id, drug_type, project_stage, review_status);
create unique index hospital_drugs_identity_uidx
  on hospital_drugs (hospital_id, drug_name, drug_type, coalesce(approval_no, ''));

create table insurance_designations (
  id bigserial primary key,
  hospital_id uuid not null references hospitals(id) on delete cascade,
  campus_id uuid references campuses(id) on delete cascade,
  insurance_area_code text,
  insurance_org_code text,
  insurance_org_name text,
  insurance_level text,
  insurance_type text,
  status text not null default 'active' check (status in ('active', 'suspended', 'inactive', 'unknown')),
  source_id bigint references data_sources(id),
  last_verified_at timestamptz,
  created_at timestamptz not null default now()
);

create index insurance_designations_code_idx on insurance_designations (insurance_area_code, insurance_org_code);

create table source_claims (
  id bigserial primary key,
  source_record_id bigint not null references source_records(id) on delete cascade,
  entity_type text not null,
  entity_key text,
  field_path text not null,
  claim_value jsonb not null,
  normalized_value jsonb,
  confidence numeric(4, 3) not null default 0.500,
  observed_at timestamptz not null default now(),
  valid_from date,
  valid_to date,
  review_status text not null default 'pending' check (review_status in ('pending', 'accepted', 'rejected', 'conflicted', 'stale')),
  reviewer_note text,
  created_at timestamptz not null default now()
);

create index source_claims_entity_idx on source_claims (entity_type, entity_key, field_path, review_status);

create table change_events (
  id bigserial primary key,
  entity_type text not null,
  entity_key text not null,
  field_path text,
  old_value jsonb,
  new_value jsonb,
  change_type text not null,
  actor text,
  reason text,
  source_claim_id bigint references source_claims(id),
  created_at timestamptz not null default now()
);

create view v_hospital_list as
select
  h.id,
  h.canonical_name as name,
  h.display_name,
  h.grade_label,
  h.hospital_kind,
  h.ownership_type,
  h.province_code,
  h.city_code,
  h.district_code,
  c.id as main_campus_id,
  c.address as main_campus_address,
  w.url as official_website,
  h.last_verified_at
from hospitals h
left join lateral (
  select c.id, c.address
  from campuses c
  where c.hospital_id = h.id
    and c.is_main = true
    and c.status = 'active'
  order by c.last_verified_at desc nulls last, c.created_at desc
  limit 1
) c on true
left join lateral (
  select w.url
  from web_presences w
  where w.hospital_id = h.id
    and w.platform = 'official_site'
    and w.is_official = true
    and w.verified_status = 'verified'
  order by w.last_verified_at desc nulls last, w.created_at desc
  limit 1
) w on true
where h.status = 'active';
