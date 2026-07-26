\set ON_ERROR_STOP on

-- Exercises optimistic update, stale-write rejection, soft deletion and audit
-- insertion inside a transaction. The final rollback preserves sample data.

begin;

do $ohdb_admin_acceptance$
declare
  target_hospital_id uuid;
  original_version bigint;
  affected_rows integer;
begin
  select id, record_version
    into target_hospital_id, original_version
  from hospitals
  where deleted_at is null
  order by id
  limit 1;

  if target_hospital_id is null then
    raise exception 'admin mutation acceptance requires one active sample';
  end if;

  update hospitals
  set
    record_version = record_version + 1,
    updated_at = now()
  where id = target_hospital_id
    and record_version = original_version
    and deleted_at is null;

  get diagnostics affected_rows = row_count;
  if affected_rows <> 1 then
    raise exception
      'optimistic update expected one row, updated %',
      affected_rows;
  end if;

  insert into hospital_change_events (
    hospital_id,
    operation,
    record_version,
    actor_id,
    change_reason,
    changed_fields,
    request_id,
    idempotency_key
  ) values (
    target_hospital_id,
    'update',
    original_version + 1,
    'acceptance-test',
    'Verify optimistic mutation semantics',
    array['updatedAt'],
    'acceptance-update',
    'acceptance-update'
  );

  update hospitals
  set
    record_version = record_version + 1,
    updated_at = now()
  where id = target_hospital_id
    and record_version = original_version
    and deleted_at is null;

  get diagnostics affected_rows = row_count;
  if affected_rows <> 0 then
    raise exception
      'stale optimistic update unexpectedly changed % rows',
      affected_rows;
  end if;

  update hospitals
  set
    deleted_at = now(),
    record_version = record_version + 1,
    updated_at = now()
  where id = target_hospital_id
    and record_version = original_version + 1
    and deleted_at is null;

  get diagnostics affected_rows = row_count;
  if affected_rows <> 1 then
    raise exception
      'soft delete expected one row, updated %',
      affected_rows;
  end if;

  insert into hospital_change_events (
    hospital_id,
    operation,
    record_version,
    actor_id,
    change_reason,
    changed_fields,
    request_id,
    idempotency_key
  ) values (
    target_hospital_id,
    'delete',
    original_version + 2,
    'acceptance-test',
    'Verify soft-delete semantics',
    array['deletedAt'],
    'acceptance-delete',
    'acceptance-delete'
  );

  if (
    select count(*)
    from hospital_change_events
    where hospital_id = target_hospital_id
      and actor_id = 'acceptance-test'
  ) <> 2 then
    raise exception 'expected two transactional audit events';
  end if;
end
$ohdb_admin_acceptance$;

rollback;
