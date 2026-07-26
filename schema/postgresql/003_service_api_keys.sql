begin;

create table service_api_keys (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  key_prefix text not null unique,
  key_hash text not null unique,
  scopes text[] not null default array['hospitals:read']::text[],
  expires_at timestamptz,
  last_used_at timestamptz,
  created_by text not null,
  created_at timestamptz not null default now(),
  revoked_at timestamptz,
  revoked_by text,
  constraint service_api_keys_name_not_blank
    check (length(btrim(name)) > 0),
  constraint service_api_keys_prefix_not_blank
    check (length(btrim(key_prefix)) > 0),
  constraint service_api_keys_hash_is_sha256
    check (key_hash ~ '^[0-9a-f]{64}$'),
  constraint service_api_keys_scopes_supported
    check (
      cardinality(scopes) > 0
      and scopes <@ array['hospitals:read']::text[]
    ),
  constraint service_api_keys_revoke_actor_consistent
    check (
      (revoked_at is null and revoked_by is null)
      or (revoked_at is not null and revoked_by is not null)
    )
);

create index service_api_keys_active_lookup_idx
  on service_api_keys (key_hash)
  where revoked_at is null;

create index service_api_keys_created_at_idx
  on service_api_keys (created_at desc);

comment on table service_api_keys is
  'Service API credentials. Plaintext keys are returned once and never persisted.';
comment on column service_api_keys.key_prefix is
  'Non-secret prefix shown in the administration UI.';
comment on column service_api_keys.key_hash is
  'SHA-256 digest of the server pepper and plaintext API key.';

commit;
