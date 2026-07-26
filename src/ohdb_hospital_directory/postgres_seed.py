from __future__ import annotations

import argparse
import hashlib
import json
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from .audit import file_sha256
from .sample import OHDB_NAMESPACE, validate_records


KNOWN_SOURCE_KEYS = {
    "北京市卫生健康委员会医疗机构查询": (
        "beijing-wjw-medical-institution-query"
    ),
}
SEED_NAMESPACE = uuid.uuid5(OHDB_NAMESPACE, "postgresql-seed-v0.1")


def stable_seed_id(kind: str, *parts: str) -> str:
    value = ":".join((kind, *parts))
    return str(uuid.uuid5(SEED_NAMESPACE, value))


def sql_text(value: str) -> str:
    if "\x00" in value:
        raise ValueError("PostgreSQL text values cannot contain NUL bytes")
    return "'" + value.replace("'", "''") + "'"


def sql_nullable_text(value: Any, cast: str | None = None) -> str:
    if value is None or value == "":
        return "NULL"
    literal = sql_text(str(value))
    return f"{literal}::{cast}" if cast else literal


def compact_json(value: Any) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def sql_json(value: Any) -> str:
    return f"{sql_text(compact_json(value))}::jsonb"


def source_key(name: str) -> str:
    known = KNOWN_SOURCE_KEYS.get(name)
    if known:
        return known
    digest = hashlib.sha256(name.encode("utf-8")).hexdigest()[:16]
    return f"source-{digest}"


def source_base_url(url: str) -> str:
    parsed = urlsplit(url)
    return f"{parsed.scheme}://{parsed.netloc}"


def value_at_path(record: dict[str, Any], field_path: str) -> Any:
    value: Any = record
    for segment in field_path.split("."):
        if not isinstance(value, dict) or segment not in value:
            raise ValueError(
                f"Provenance field does not exist in record: {field_path}"
            )
        value = value[segment]
    if value is None or value == "":
        raise ValueError(f"Provenance field is empty in record: {field_path}")
    return value


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    records = []
    for line_number, line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), 1
    ):
        if not line.strip():
            continue
        value = json.loads(line)
        if not isinstance(value, dict):
            raise ValueError(f"JSONL line {line_number} is not an object")
        records.append(value)
    return records


def render_data_source(name: str, url: str) -> str:
    key = source_key(name)
    source_id = stable_seed_id("data-source", key)
    metadata = {
        "evidenceOnly": True,
        "generatedBy": "ohdb_hospital_directory.postgres_seed",
    }
    return f"""insert into data_sources (
  id, source_key, name, source_type, base_url,
  redistribution_status, reliability_level, metadata
) values (
  {sql_text(source_id)}::uuid,
  {sql_text(key)},
  {sql_text(name)},
  'health_authority',
  {sql_text(source_base_url(url))},
  'unknown',
  4,
  {sql_json(metadata)}
)
on conflict (source_key) do update set
  name = excluded.name,
  source_type = excluded.source_type,
  base_url = excluded.base_url,
  redistribution_status = excluded.redistribution_status,
  reliability_level = excluded.reliability_level,
  metadata = excluded.metadata,
  updated_at = now();"""


def evidence_projection(
    record: dict[str, Any], evidence: dict[str, Any]
) -> dict[str, Any]:
    fields = {
        field_path: value_at_path(record, field_path)
        for field_path in evidence["fields"]
    }
    return {
        "captureKind": "derived_evidence",
        "dataAsOf": evidence.get("dataAsOf"),
        "fields": fields,
        "sourceName": evidence["name"],
        "sourceUrl": evidence["url"],
    }


def render_snapshot(record: dict[str, Any], evidence: dict[str, Any]) -> str:
    key = source_key(evidence["name"])
    snapshot_id = stable_seed_id(
        "snapshot",
        key,
        evidence["url"],
        evidence["collectedAt"],
    )
    response_metadata = {
        "dataAsOf": evidence.get("dataAsOf"),
        "rawPageRetained": False,
        "reconstructedFrom": "curated workbook field comments",
    }
    return f"""insert into source_snapshots (
  id, source_id, source_url, fetched_at, response_metadata,
  collector_name, collector_version
)
select
  {sql_text(snapshot_id)}::uuid,
  source.id,
  {sql_text(evidence["url"])},
  {sql_text(evidence["collectedAt"])}::timestamptz,
  {sql_json(response_metadata)},
  'ohdb_hospital_directory.sample',
  '0.1.0'
from data_sources as source
where source.source_key = {sql_text(key)}
on conflict (source_id, source_url, fetched_at) do update set
  response_metadata = excluded.response_metadata,
  collector_name = excluded.collector_name,
  collector_version = excluded.collector_version;"""


def render_source_record(
    record: dict[str, Any], evidence: dict[str, Any]
) -> str:
    key = source_key(evidence["name"])
    record_id = stable_seed_id(
        "source-record",
        key,
        evidence["url"],
        record["registrationNumber"],
    )
    payload = evidence_projection(record, evidence)
    return f"""insert into source_records (
  id, snapshot_id, external_record_id, entity_hint, raw_name,
  capture_kind, source_schema_version, raw_payload, captured_at
)
select
  {sql_text(record_id)}::uuid,
  snapshot.id,
  {sql_text(record["registrationNumber"])},
  'hospital',
  {sql_text(record["canonicalName"])},
  'derived_evidence',
  'ohdb-curated-evidence/0.1.0',
  {sql_json(payload)},
  {sql_text(evidence["collectedAt"])}::timestamptz
from source_snapshots as snapshot
join data_sources as source on source.id = snapshot.source_id
where source.source_key = {sql_text(key)}
  and snapshot.source_url = {sql_text(evidence["url"])}
  and snapshot.fetched_at = {sql_text(evidence["collectedAt"])}::timestamptz
on conflict (snapshot_id, external_record_id) do update set
  entity_hint = excluded.entity_hint,
  raw_name = excluded.raw_name,
  capture_kind = excluded.capture_kind,
  source_schema_version = excluded.source_schema_version,
  raw_payload = excluded.raw_payload,
  captured_at = excluded.captured_at;"""


def render_hospital(record: dict[str, Any]) -> str:
    region = record.get("region") or {}
    grade = record.get("grade") or {}
    return f"""insert into hospitals (
  id, canonical_name, institution_code, registration_number,
  country_code, province_code, province_name, city_code, city_name,
  district_code, district_name, grade_level, grade_class, grade_label,
  status, extensions, schema_version, last_verified_at, updated_at
) values (
  {sql_text(record["id"])}::uuid,
  {sql_text(record["canonicalName"])},
  {sql_nullable_text(record.get("institutionCode"))},
  {sql_nullable_text(record.get("registrationNumber"))},
  {sql_text(record["countryCode"])},
  {sql_nullable_text(region.get("provinceCode"))},
  {sql_nullable_text(region.get("provinceName"))},
  {sql_nullable_text(region.get("cityCode"))},
  {sql_nullable_text(region.get("cityName"))},
  {sql_nullable_text(region.get("districtCode"))},
  {sql_nullable_text(region.get("districtName"))},
  {sql_nullable_text(grade.get("level"))},
  {sql_nullable_text(grade.get("class"))},
  {sql_nullable_text(grade.get("label"))},
  {sql_text(record["status"])},
  {sql_json(record["extensions"])},
  {sql_text(record["schemaVersion"])},
  {sql_nullable_text(record.get("lastVerifiedAt"), "timestamptz")},
  {sql_text(record["updatedAt"])}::timestamptz
)
on conflict (id) do update set
  canonical_name = excluded.canonical_name,
  institution_code = excluded.institution_code,
  registration_number = excluded.registration_number,
  country_code = excluded.country_code,
  province_code = excluded.province_code,
  province_name = excluded.province_name,
  city_code = excluded.city_code,
  city_name = excluded.city_name,
  district_code = excluded.district_code,
  district_name = excluded.district_name,
  grade_level = excluded.grade_level,
  grade_class = excluded.grade_class,
  grade_label = excluded.grade_label,
  status = excluded.status,
  extensions = excluded.extensions,
  schema_version = excluded.schema_version,
  last_verified_at = excluded.last_verified_at,
  updated_at = excluded.updated_at;"""


def render_alias(record: dict[str, Any], alias: dict[str, Any]) -> str:
    alias_id = stable_seed_id(
        "alias",
        record["id"],
        alias["type"],
        alias["name"],
    )
    return f"""insert into hospital_aliases (
  id, hospital_id, alias, alias_type, is_current
) values (
  {sql_text(alias_id)}::uuid,
  {sql_text(record["id"])}::uuid,
  {sql_text(alias["name"])},
  {sql_text(alias["type"])},
  true
)
on conflict (hospital_id, alias, alias_type) do update set
  is_current = true;"""


def render_campus(record: dict[str, Any], campus: dict[str, Any]) -> str:
    region = campus.get("region") or {}
    location = campus.get("location") or {}
    return f"""insert into campuses (
  id, hospital_id, name, is_main, province_code, province_name,
  city_code, city_name, district_code, district_name, address,
  longitude, latitude, coordinate_system, status, extensions,
  last_verified_at, updated_at
) values (
  {sql_text(campus["id"])}::uuid,
  {sql_text(record["id"])}::uuid,
  {sql_text(campus["name"])},
  {"true" if campus["isMain"] else "false"},
  {sql_nullable_text(region.get("provinceCode"))},
  {sql_nullable_text(region.get("provinceName"))},
  {sql_nullable_text(region.get("cityCode"))},
  {sql_nullable_text(region.get("cityName"))},
  {sql_nullable_text(region.get("districtCode"))},
  {sql_nullable_text(region.get("districtName"))},
  {sql_nullable_text(campus.get("address"))},
  {sql_nullable_text(location.get("longitude"), "numeric")},
  {sql_nullable_text(location.get("latitude"), "numeric")},
  {sql_text(location.get("coordinateSystem", "unknown"))},
  {sql_text(campus["status"])},
  {sql_json(campus["extensions"])},
  {sql_nullable_text(record.get("lastVerifiedAt"), "timestamptz")},
  {sql_text(record["updatedAt"])}::timestamptz
)
on conflict (id) do update set
  name = excluded.name,
  is_main = excluded.is_main,
  province_code = excluded.province_code,
  province_name = excluded.province_name,
  city_code = excluded.city_code,
  city_name = excluded.city_name,
  district_code = excluded.district_code,
  district_name = excluded.district_name,
  address = excluded.address,
  longitude = excluded.longitude,
  latitude = excluded.latitude,
  coordinate_system = excluded.coordinate_system,
  status = excluded.status,
  extensions = excluded.extensions,
  last_verified_at = excluded.last_verified_at,
  updated_at = excluded.updated_at;"""


def render_channel(record: dict[str, Any], channel: dict[str, Any]) -> str:
    channel_id = stable_seed_id(
        "channel",
        record["id"],
        channel["type"],
        channel["value"],
    )
    return f"""insert into hospital_channels (
  id, hospital_id, campus_id, channel_type, label, value,
  is_official, status, last_verified_at, updated_at
) values (
  {sql_text(channel_id)}::uuid,
  {sql_text(record["id"])}::uuid,
  NULL,
  {sql_text(channel["type"])},
  {sql_nullable_text(channel.get("label"))},
  {sql_text(channel["value"])},
  {"true" if channel["official"] else "false"},
  {sql_text(channel["status"])},
  {sql_nullable_text(record.get("lastVerifiedAt"), "timestamptz")},
  {sql_text(record["updatedAt"])}::timestamptz
)
on conflict (hospital_id, channel_type, value)
where campus_id is null
do update set
  label = excluded.label,
  is_official = excluded.is_official,
  status = excluded.status,
  last_verified_at = excluded.last_verified_at,
  updated_at = excluded.updated_at;"""


def render_claim(
    record: dict[str, Any],
    evidence: dict[str, Any],
    field_path: str,
) -> str:
    key = source_key(evidence["name"])
    claim_id = stable_seed_id(
        "claim",
        record["id"],
        key,
        evidence["url"],
        field_path,
    )
    review_status = record["provenance"]["reviewStatus"]
    claimed_value = value_at_path(record, field_path)
    return f"""insert into source_claims (
  id, entity_type, entity_id, field_path, claimed_value,
  source_record_id, confidence_level, review_status,
  valid_from, created_at
)
select
  {sql_text(claim_id)}::uuid,
  'hospital',
  {sql_text(record["id"])}::uuid,
  {sql_text(field_path)},
  {sql_json(claimed_value)},
  source_record.id,
  4,
  {sql_text(review_status)},
  {sql_nullable_text(evidence.get("dataAsOf"), "date")},
  {sql_text(evidence["collectedAt"])}::timestamptz
from source_records as source_record
join source_snapshots as snapshot on snapshot.id = source_record.snapshot_id
join data_sources as source on source.id = snapshot.source_id
where source.source_key = {sql_text(key)}
  and snapshot.source_url = {sql_text(evidence["url"])}
  and source_record.external_record_id = {
      sql_text(record["registrationNumber"])
  }
on conflict (source_record_id, entity_type, entity_id, field_path)
do update set
  claimed_value = excluded.claimed_value,
  confidence_level = excluded.confidence_level,
  review_status = excluded.review_status,
  valid_from = excluded.valid_from;"""


def build_seed(
    records: list[dict[str, Any]],
    schema_path: Path,
) -> tuple[str, dict[str, Any]]:
    validate_records(records, schema_path)
    records = sorted(records, key=lambda item: item["id"])

    sources: dict[str, tuple[str, str]] = {}
    snapshots = set()
    source_record_count = 0
    claim_count = 0
    alias_count = 0
    campus_count = 0
    channel_count = 0

    for record in records:
        for evidence in record["provenance"]["sources"]:
            if not evidence.get("collectedAt"):
                raise ValueError(
                    "PostgreSQL seed requires collectedAt for every source"
                )
            key = source_key(evidence["name"])
            identity = (evidence["name"], source_base_url(evidence["url"]))
            previous = sources.setdefault(key, identity)
            if previous != identity:
                raise ValueError(f"Conflicting source identity for {key}")
            snapshots.add(
                (key, evidence["url"], evidence["collectedAt"])
            )
            source_record_count += 1
            claim_count += len(evidence["fields"])
        alias_count += len(record.get("aliases", []))
        campus_count += len(record.get("campuses", []))
        channel_count += len(record.get("channels", []))

    statements = []
    for key in sorted(sources):
        name, base_url = sources[key]
        statements.append(render_data_source(name, base_url))

    for record in records:
        for evidence in record["provenance"]["sources"]:
            statements.append(render_snapshot(record, evidence))
            statements.append(render_source_record(record, evidence))
        statements.append(render_hospital(record))
        statements.extend(
            render_alias(record, alias)
            for alias in record.get("aliases", [])
        )
        statements.extend(
            render_campus(record, campus)
            for campus in record.get("campuses", [])
        )
        statements.extend(
            render_channel(record, channel)
            for channel in record.get("channels", [])
        )
        for evidence in record["provenance"]["sources"]:
            statements.extend(
                render_claim(record, evidence, field_path)
                for field_path in evidence["fields"]
            )

    sql = "\n".join(
        [
            "-- Generated by ohdb_hospital_directory.postgres_seed.",
            "-- Contains internal sample data; do not commit this file.",
            "\\set ON_ERROR_STOP on",
            "",
            "begin;",
            "set local standard_conforming_strings = on;",
            "",
            "\n\n".join(statements),
            "",
            "commit;",
            "",
        ]
    )
    manifest = {
        "manifestVersion": "1.0.0",
        "schemaVersion": records[0]["schemaVersion"],
        "records": len(records),
        "dataSources": len(sources),
        "sourceSnapshots": len(snapshots),
        "sourceRecords": source_record_count,
        "sourceClaims": claim_count,
        "aliases": alias_count,
        "campuses": campus_count,
        "channels": channel_count,
        "captureKind": "derived_evidence",
        "idempotency": (
            "Stable UUIDs and natural-key upserts; rerunning updates the same "
            "sample facts without duplicating them."
        ),
    }
    return sql, manifest


def default_root() -> Path:
    return Path(__file__).resolve().parents[2]


def main() -> int:
    root = default_root()
    parser = argparse.ArgumentParser(
        description="Build an idempotent PostgreSQL seed from OHDB JSONL."
    )
    parser.add_argument(
        "input",
        nargs="?",
        type=Path,
        default=(
            root
            / "data"
            / "curated"
            / "samples"
            / "beijing-official-30.jsonl"
        ),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=(
            root
            / "data"
            / "curated"
            / "samples"
            / "beijing-official-30.postgresql.sql"
        ),
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=root / "reports" / "postgresql-sample-seed.json",
    )
    parser.add_argument(
        "--schema",
        type=Path,
        default=root / "schema" / "json" / "hospital.schema.json",
    )
    args = parser.parse_args()

    records = read_jsonl(args.input)
    sql, manifest = build_seed(records, args.schema)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(sql, encoding="utf-8", newline="\n")
    manifest.update(
        {
            "inputFile": args.input.name,
            "inputSha256": file_sha256(args.input),
            "outputFile": args.output.name,
            "outputSha256": file_sha256(args.output),
        }
    )
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        f"built PostgreSQL seed for {manifest['records']} hospitals, "
        f"{manifest['sourceClaims']} source claims"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
