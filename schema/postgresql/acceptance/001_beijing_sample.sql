\set ON_ERROR_STOP on

-- Run after 001_core.sql and the generated Beijing sample seed.
-- Every failure raises an exception and makes psql exit non-zero.

do $ohdb_acceptance$
declare
  expected_records constant integer := 30;
  source_key_value constant text :=
    'beijing-wjw-medical-institution-query';
  hospital_count integer;
  source_record_count integer;
  hospital_with_claims_count integer;
  duplicate_registration_count integer;
  wrong_region_count integer;
  alias_count integer;
  channel_count integer;
  search_match_count integer;
  alias_search_match_count integer;
  invalid_record_version_count integer;
  soft_deleted_count integer;
  probe_name text;
  probe_alias text;
begin
  select count(*)
    into source_record_count
  from source_records as source_record
  join source_snapshots as snapshot
    on snapshot.id = source_record.snapshot_id
  join data_sources as source
    on source.id = snapshot.source_id
  where source.source_key = source_key_value;

  if source_record_count <> expected_records then
    raise exception
      'expected % source records, found %',
      expected_records,
      source_record_count;
  end if;

  select count(distinct claim.entity_id)
    into hospital_with_claims_count
  from source_claims as claim
  join source_records as source_record
    on source_record.id = claim.source_record_id
  join source_snapshots as snapshot
    on snapshot.id = source_record.snapshot_id
  join data_sources as source
    on source.id = snapshot.source_id
  where source.source_key = source_key_value
    and claim.entity_type = 'hospital';

  if hospital_with_claims_count <> expected_records then
    raise exception
      'expected % hospitals with claims, found %',
      expected_records,
      hospital_with_claims_count;
  end if;

  select count(*)
    into hospital_count
  from hospitals
  where id in (
    select distinct claim.entity_id
    from source_claims as claim
    join source_records as source_record
      on source_record.id = claim.source_record_id
    join source_snapshots as snapshot
      on snapshot.id = source_record.snapshot_id
    join data_sources as source
      on source.id = snapshot.source_id
    where source.source_key = source_key_value
  );

  if hospital_count <> expected_records then
    raise exception
      'expected % canonical hospitals, found %',
      expected_records,
      hospital_count;
  end if;

  select count(*)
    into duplicate_registration_count
  from (
    select hospital.registration_number
    from hospitals as hospital
    where hospital.id in (
      select distinct claim.entity_id
      from source_claims as claim
      join source_records as source_record
        on source_record.id = claim.source_record_id
      join source_snapshots as snapshot
        on snapshot.id = source_record.snapshot_id
      join data_sources as source
        on source.id = snapshot.source_id
      where source.source_key = source_key_value
    )
    group by hospital.registration_number
    having count(*) > 1
  ) as duplicate_registration;

  if duplicate_registration_count <> 0 then
    raise exception
      'found % duplicate registration numbers',
      duplicate_registration_count;
  end if;

  select count(*)
    into wrong_region_count
  from hospitals as hospital
  where hospital.id in (
    select distinct claim.entity_id
    from source_claims as claim
    join source_records as source_record
      on source_record.id = claim.source_record_id
    join source_snapshots as snapshot
      on snapshot.id = source_record.snapshot_id
    join data_sources as source
      on source.id = snapshot.source_id
    where source.source_key = source_key_value
  )
    and (
      hospital.province_name is distinct from '北京市'
      or hospital.city_name is distinct from '北京市'
    );

  if wrong_region_count <> 0 then
    raise exception
      'found % sample hospitals outside the expected region',
      wrong_region_count;
  end if;

  select count(*)
    into alias_count
  from hospital_aliases as alias
  where alias.hospital_id in (
    select distinct claim.entity_id
    from source_claims as claim
    join source_records as source_record
      on source_record.id = claim.source_record_id
    join source_snapshots as snapshot
      on snapshot.id = source_record.snapshot_id
    join data_sources as source
      on source.id = snapshot.source_id
    where source.source_key = source_key_value
  );

  if alias_count = 0 then
    raise exception 'sample did not exercise alias storage';
  end if;

  select count(*)
    into channel_count
  from hospital_channels as channel
  where channel.hospital_id in (
    select distinct claim.entity_id
    from source_claims as claim
    join source_records as source_record
      on source_record.id = claim.source_record_id
    join source_snapshots as snapshot
      on snapshot.id = source_record.snapshot_id
    join data_sources as source
      on source.id = snapshot.source_id
    where source.source_key = source_key_value
  );

  if channel_count = 0 then
    raise exception 'sample did not exercise channel storage';
  end if;

  select count(*)
    into invalid_record_version_count
  from hospitals
  where record_version < 1;

  if invalid_record_version_count <> 0 then
    raise exception
      'found % hospitals with invalid record versions',
      invalid_record_version_count;
  end if;

  select count(*)
    into soft_deleted_count
  from hospitals
  where deleted_at is not null;

  if soft_deleted_count <> 0 then
    raise exception
      'expected no soft-deleted sample hospitals, found %',
      soft_deleted_count;
  end if;

  select hospital.canonical_name
    into probe_name
  from hospitals as hospital
  where hospital.id in (
    select distinct claim.entity_id
    from source_claims as claim
    join source_records as source_record
      on source_record.id = claim.source_record_id
    join source_snapshots as snapshot
      on snapshot.id = source_record.snapshot_id
    join data_sources as source
      on source.id = snapshot.source_id
    where source.source_key = source_key_value
  )
  order by hospital.canonical_name
  limit 1;

  select count(distinct hospital.id)
    into search_match_count
  from hospitals as hospital
  left join hospital_aliases as alias
    on alias.hospital_id = hospital.id
  where hospital.canonical_name ilike '%' || probe_name || '%'
     or alias.alias ilike '%' || probe_name || '%';

  if search_match_count = 0 then
    raise exception 'canonical-name search returned no records';
  end if;

  select alias.alias
    into probe_alias
  from hospital_aliases as alias
  where alias.hospital_id in (
    select distinct claim.entity_id
    from source_claims as claim
    join source_records as source_record
      on source_record.id = claim.source_record_id
    join source_snapshots as snapshot
      on snapshot.id = source_record.snapshot_id
    join data_sources as source
      on source.id = snapshot.source_id
    where source.source_key = source_key_value
  )
  order by alias.alias
  limit 1;

  select count(distinct hospital.id)
    into alias_search_match_count
  from hospitals as hospital
  join hospital_aliases as alias
    on alias.hospital_id = hospital.id
  where alias.alias ilike '%' || probe_alias || '%';

  if alias_search_match_count = 0 then
    raise exception 'alias search returned no records';
  end if;

  raise notice
    'OHDB PostgreSQL acceptance passed: % hospitals, % aliases, % channels',
    hospital_count,
    alias_count,
    channel_count;
end
$ohdb_acceptance$;
