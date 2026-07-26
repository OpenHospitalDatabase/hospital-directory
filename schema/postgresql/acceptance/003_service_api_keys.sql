begin;

insert into service_api_keys (
  name,
  key_prefix,
  key_hash,
  scopes,
  expires_at,
  created_by
) values (
  'acceptance-test',
  'ohdb_sk_accept',
  repeat('a', 64),
  array['hospitals:read'],
  now() + interval '1 day',
  'acceptance-suite'
);

do $$
declare
  active_count integer;
begin
  select count(*)
    into active_count
  from service_api_keys
  where key_hash = repeat('a', 64)
    and revoked_at is null
    and (expires_at is null or expires_at > now())
    and 'hospitals:read' = any(scopes);

  if active_count <> 1 then
    raise exception 'expected one active service API key';
  end if;
end
$$;

update service_api_keys
set revoked_at = now(), revoked_by = 'acceptance-suite'
where key_hash = repeat('a', 64);

do $$
begin
  if exists (
    select 1
    from service_api_keys
    where key_hash = repeat('a', 64)
      and revoked_at is null
  ) then
    raise exception 'revoked service API key is still active';
  end if;
end
$$;

rollback;
