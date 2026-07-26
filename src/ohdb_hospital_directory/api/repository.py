from __future__ import annotations

import base64
import hashlib
import json
import uuid
from collections import OrderedDict
from datetime import datetime, timezone
from typing import Any, Iterable

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .models import (
    CampusWrite,
    Channel,
    HospitalAlias,
    HospitalCreate,
    HospitalPatch,
    MutationProvenance,
)


CORE_FIELD_COLUMNS = {
    "canonicalName": "canonical_name",
    "institutionCode": "institution_code",
    "registrationNumber": "registration_number",
    "status": "status",
    "extensions": "extensions",
}

REGION_COLUMNS = {
    "provinceCode": "province_code",
    "provinceName": "province_name",
    "cityCode": "city_code",
    "cityName": "city_name",
    "districtCode": "district_code",
    "districtName": "district_name",
}

GRADE_COLUMNS = {
    "level": "grade_level",
    "class": "grade_class",
    "label": "grade_label",
}


class RepositoryError(Exception):
    pass


class HospitalNotFound(RepositoryError):
    pass


class HospitalConflict(RepositoryError):
    pass


class StaleVersion(RepositoryError):
    pass


class ServiceApiKeyNotFound(RepositoryError):
    pass


def etag_for(hospital_id: str, record_version: int) -> str:
    return f'"hospital-{hospital_id}-{record_version}"'


def parse_etag(value: str, hospital_id: str) -> int:
    prefix = f'"hospital-{hospital_id}-'
    if not value.startswith(prefix) or not value.endswith('"'):
        raise ValueError("If-Match does not match this hospital")
    version = value[len(prefix) : -1]
    if not version.isdigit():
        raise ValueError("If-Match has an invalid record version")
    return int(version)


def _cursor_offset(cursor: str | None) -> int:
    if cursor is None:
        return 0
    try:
        raw = base64.urlsafe_b64decode(cursor.encode("ascii")).decode("ascii")
        value = int(raw)
    except (ValueError, UnicodeError) as exc:
        raise ValueError("cursor is invalid") from exc
    if value < 0:
        raise ValueError("cursor is invalid")
    return value


def _next_cursor(offset: int, count: int, limit: int) -> str | None:
    if count < limit:
        return None
    return base64.urlsafe_b64encode(str(offset + count).encode("ascii")).decode(
        "ascii"
    )


def _json_value(value: Any) -> Jsonb:
    normalized = json.loads(
        json.dumps(value, default=str, ensure_ascii=False)
    )
    return Jsonb(normalized)


def _region_from_row(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "provinceCode": row["province_code"],
        "provinceName": row["province_name"],
        "cityCode": row["city_code"],
        "cityName": row["city_name"],
        "districtCode": row["district_code"],
        "districtName": row["district_name"],
    }


def _grade_from_row(row: dict[str, Any]) -> dict[str, Any] | None:
    grade = {
        "level": row["grade_level"],
        "class": row["grade_class"],
        "label": row["grade_label"],
    }
    return grade if any(value is not None for value in grade.values()) else None


def _summary_from_row(row: dict[str, Any]) -> dict[str, Any]:
    extensions = row["extensions"] or {}
    return {
        "id": str(row["id"]),
        "canonicalName": row["canonical_name"],
        "institutionCode": row["institution_code"],
        "registrationNumber": row["registration_number"],
        "countryCode": row["country_code"].strip(),
        "region": _region_from_row(row),
        "grade": _grade_from_row(row),
        "status": row["status"],
        "mainCampusAddress": row.get("main_campus_address")
        or extensions.get("officialAddressText"),
        "schemaVersion": row["schema_version"],
        "lastVerifiedAt": row["last_verified_at"],
    }


def _database_row_payload(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "canonicalName": row["canonical_name"],
        "institutionCode": row["institution_code"],
        "registrationNumber": row["registration_number"],
        "countryCode": row["country_code"].strip(),
        "region": _region_from_row(row),
        "grade": _grade_from_row(row),
        "status": row["status"],
        "extensions": row["extensions"],
        "schemaVersion": row["schema_version"],
        "lastVerifiedAt": row["last_verified_at"],
        "updatedAt": row["updated_at"],
        "recordVersion": row["record_version"],
        "deletedAt": row["deleted_at"],
    }


def _service_api_key_from_row(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "name": row["name"],
        "keyPrefix": row["key_prefix"],
        "scopes": row["scopes"],
        "status": row["status"],
        "expiresAt": row["expires_at"],
        "lastUsedAt": row["last_used_at"],
        "createdBy": row["created_by"],
        "createdAt": row["created_at"],
        "revokedAt": row["revoked_at"],
    }


class HospitalRepository:
    def __init__(self, database_url: str):
        self.database_url = database_url

    def connect(self) -> psycopg.Connection[dict[str, Any]]:
        return psycopg.connect(self.database_url, row_factory=dict_row)

    def list_service_api_keys(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                select service_api_keys.*,
                  case
                    when revoked_at is not null then 'revoked'
                    when expires_at is not null and expires_at <= now()
                      then 'expired'
                    else 'active'
                  end as status
                from service_api_keys
                order by created_at desc, id
                """
            ).fetchall()
        return [_service_api_key_from_row(row) for row in rows]

    def create_service_api_key(
        self,
        *,
        name: str,
        key_prefix: str,
        key_hash: str,
        scopes: list[str],
        expires_at: datetime | None,
        created_by: str,
    ) -> dict[str, Any]:
        with self.connect() as conn:
            row = conn.execute(
                """
                insert into service_api_keys (
                  name, key_prefix, key_hash, scopes, expires_at, created_by
                ) values (%s, %s, %s, %s, %s, %s)
                returning service_api_keys.*, 'active'::text as status
                """,
                (
                    name.strip(),
                    key_prefix,
                    key_hash,
                    scopes,
                    expires_at,
                    created_by,
                ),
            ).fetchone()
        return _service_api_key_from_row(row)

    def authenticate_service_api_key(
        self,
        key_hash: str,
        *,
        required_scope: str,
    ) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                """
                update service_api_keys
                set last_used_at = now()
                where key_hash = %s
                  and revoked_at is null
                  and (expires_at is null or expires_at > now())
                  and %s = any(scopes)
                returning service_api_keys.*, 'active'::text as status
                """,
                (key_hash, required_scope),
            ).fetchone()
        return _service_api_key_from_row(row) if row else None

    def revoke_service_api_key(
        self,
        key_id: str,
        *,
        revoked_by: str,
    ) -> dict[str, Any]:
        with self.connect() as conn:
            row = conn.execute(
                """
                update service_api_keys
                set revoked_at = coalesce(revoked_at, now()),
                    revoked_by = coalesce(revoked_by, %s)
                where id = %s
                returning service_api_keys.*, 'revoked'::text as status
                """,
                (revoked_by, key_id),
            ).fetchone()
        if row is None:
            raise ServiceApiKeyNotFound(key_id)
        return _service_api_key_from_row(row)

    def list_hospitals(
        self,
        *,
        query: str | None,
        province_code: str | None,
        city_code: str | None,
        district_code: str | None,
        grade: str | None,
        registration_number: str | None,
        include_deleted: bool,
        cursor: str | None,
        limit: int,
    ) -> dict[str, Any]:
        offset = _cursor_offset(cursor)
        clauses: list[str] = []
        values: list[Any] = []
        if not include_deleted:
            clauses.append("h.deleted_at is null")
        if query:
            clauses.append(
                "(h.canonical_name ilike %s or exists ("
                "select 1 from hospital_aliases a "
                "where a.hospital_id = h.id and a.alias ilike %s))"
            )
            pattern = f"%{query}%"
            values.extend([pattern, pattern])
        for column, value in (
            ("h.province_code", province_code),
            ("h.city_code", city_code),
            ("h.district_code", district_code),
            ("h.grade_label", grade),
            ("h.registration_number", registration_number),
        ):
            if value:
                clauses.append(f"{column} = %s")
                values.append(value)
        where = f"where {' and '.join(clauses)}" if clauses else ""
        sql = f"""
            select h.*, main.address as main_campus_address
            from hospitals h
            left join lateral (
              select c.address
              from campuses c
              where c.hospital_id = h.id and c.is_main
              order by c.created_at
              limit 1
            ) main on true
            {where}
            order by h.canonical_name, h.id
            offset %s limit %s
        """
        values.extend([offset, limit])
        with self.connect() as conn:
            rows = conn.execute(sql, values).fetchall()
        return {
            "items": [
                {
                    "hospital": _summary_from_row(row),
                    "recordVersion": row["record_version"],
                    "deletedAt": row["deleted_at"],
                }
                for row in rows
            ],
            "page": {
                "limit": limit,
                "nextCursor": _next_cursor(offset, len(rows), limit),
            },
        }

    def get_hospital(
        self, hospital_id: str, *, include_deleted: bool = False
    ) -> dict[str, Any]:
        with self.connect() as conn:
            return self._get_hospital(conn, hospital_id, include_deleted)

    def _get_hospital(
        self,
        conn: psycopg.Connection[dict[str, Any]],
        hospital_id: str,
        include_deleted: bool,
    ) -> dict[str, Any]:
        deleted_clause = "" if include_deleted else "and deleted_at is null"
        row = conn.execute(
            f"select * from hospitals where id = %s {deleted_clause}",
            (hospital_id,),
        ).fetchone()
        if row is None:
            raise HospitalNotFound(hospital_id)

        aliases = conn.execute(
            """
            select alias as name, alias_type as type
            from hospital_aliases
            where hospital_id = %s and is_current
            order by alias_type, alias
            """,
            (hospital_id,),
        ).fetchall()
        campuses = conn.execute(
            """
            select *
            from campuses
            where hospital_id = %s
            order by is_main desc, name
            """,
            (hospital_id,),
        ).fetchall()
        channels = conn.execute(
            """
            select channel_type as type, label, value,
                   is_official as official, status
            from hospital_channels
            where hospital_id = %s and campus_id is null
            order by channel_type, value
            """,
            (hospital_id,),
        ).fetchall()
        evidence_rows = conn.execute(
            """
            select sr.id as source_record_id, ds.name, ss.source_url,
                   ss.fetched_at, ss.response_metadata, sr.raw_payload,
                   sc.field_path, sc.review_status
            from source_claims sc
            join source_records sr on sr.id = sc.source_record_id
            join source_snapshots ss on ss.id = sr.snapshot_id
            join data_sources ds on ds.id = ss.source_id
            where sc.entity_type = 'hospital' and sc.entity_id = %s
            order by ss.fetched_at desc, sr.id, sc.field_path
            """,
            (hospital_id,),
        ).fetchall()

        sources: OrderedDict[str, dict[str, Any]] = OrderedDict()
        review_status: str = "pending"
        for evidence in evidence_rows:
            key = str(evidence["source_record_id"])
            raw_payload = evidence["raw_payload"] or {}
            metadata = evidence["response_metadata"] or {}
            item = sources.setdefault(
                key,
                {
                    "name": evidence["name"],
                    "url": evidence["source_url"],
                    "collectedAt": evidence["fetched_at"],
                    "dataAsOf": raw_payload.get("dataAsOf")
                    or metadata.get("dataAsOf"),
                    "fields": [],
                },
            )
            item["fields"].append(evidence["field_path"])
            review_status = evidence["review_status"]

        campus_payload = []
        for campus in campuses:
            location = None
            if campus["longitude"] is not None and campus["latitude"] is not None:
                location = {
                    "longitude": float(campus["longitude"]),
                    "latitude": float(campus["latitude"]),
                    "coordinateSystem": campus["coordinate_system"],
                }
            campus_payload.append(
                {
                    "id": str(campus["id"]),
                    "name": campus["name"],
                    "isMain": campus["is_main"],
                    "region": _region_from_row(campus),
                    "address": campus["address"],
                    "location": location,
                    "status": campus["status"],
                    "extensions": campus["extensions"],
                }
            )

        hospital = _database_row_payload(row)
        hospital.pop("recordVersion")
        hospital.pop("deletedAt")
        hospital.update(
            {
                "mainCampusAddress": next(
                    (
                        campus["address"]
                        for campus in campus_payload
                        if campus["isMain"] and campus["address"]
                    ),
                    (row["extensions"] or {}).get("officialAddressText"),
                ),
                "aliases": [dict(alias) for alias in aliases],
                "campuses": campus_payload,
                "channels": [dict(channel) for channel in channels],
                "provenance": {
                    "reviewStatus": review_status,
                    "sources": list(sources.values()),
                },
            }
        )
        return {
            "hospital": hospital,
            "recordVersion": row["record_version"],
            "deletedAt": row["deleted_at"],
        }

    def create_hospital(
        self,
        payload: HospitalCreate,
        *,
        actor_id: str,
        change_reason: str,
        idempotency_key: str,
        request_id: str,
    ) -> dict[str, Any]:
        hospital_id = str(uuid.uuid4())
        data = payload.model_dump(mode="json", by_alias=True)
        provenance = payload.provenance
        with self.connect() as conn:
            existing = conn.execute(
                """
                select hospital_id
                from hospital_change_events
                where actor_id = %s and idempotency_key = %s
                """,
                (actor_id, idempotency_key),
            ).fetchone()
            if existing:
                return self._get_hospital(
                    conn, str(existing["hospital_id"]), include_deleted=True
                )
            try:
                self._insert_hospital(conn, hospital_id, payload)
                self._replace_relations(
                    conn,
                    hospital_id,
                    aliases=payload.aliases,
                    campuses=payload.campuses,
                    channels=payload.channels,
                )
                self._write_provenance(
                    conn,
                    hospital_id,
                    provenance,
                    data,
                    request_id=request_id,
                )
                after = self._get_hospital(conn, hospital_id, include_deleted=True)
                conn.execute(
                    """
                    insert into hospital_change_events (
                      hospital_id, operation, record_version, actor_id,
                      change_reason, changed_fields, before_data, after_data,
                      request_id, idempotency_key
                    ) values (%s, 'create', 1, %s, %s, %s, null, %s, %s, %s)
                    """,
                    (
                        hospital_id,
                        actor_id,
                        change_reason,
                        list(self._write_fields(payload)),
                        _json_value(after),
                        request_id,
                        idempotency_key,
                    ),
                )
            except psycopg.errors.UniqueViolation as exc:
                raise HospitalConflict("hospital unique identifier already exists") from exc
        return after

    def update_hospital(
        self,
        hospital_id: str,
        payload: HospitalPatch,
        *,
        expected_version: int,
        actor_id: str,
        change_reason: str,
        request_id: str,
    ) -> dict[str, Any]:
        requested = payload.model_fields_set - {"provenance"}
        if not requested:
            raise ValueError("at least one hospital field must be supplied")
        with self.connect() as conn:
            before = self._get_hospital(conn, hospital_id, include_deleted=False)
            if before["recordVersion"] != expected_version:
                raise StaleVersion(hospital_id)

            values: dict[str, Any] = {}
            for field in requested:
                if field in CORE_FIELD_COLUMNS:
                    value = getattr(payload, field)
                    if field == "extensions":
                        value = _json_value(value)
                    values[CORE_FIELD_COLUMNS[field]] = value
                elif field == "region":
                    region = payload.region.model_dump() if payload.region else {}
                    values.update(
                        {
                            column: region.get(name)
                            for name, column in REGION_COLUMNS.items()
                        }
                    )
                elif field == "grade":
                    grade = (
                        payload.grade.model_dump(by_alias=True)
                        if payload.grade
                        else {}
                    )
                    values.update(
                        {
                            column: grade.get(name)
                            for name, column in GRADE_COLUMNS.items()
                        }
                    )

            if values:
                assignments = ", ".join(f"{column} = %s" for column in values)
                result = conn.execute(
                    f"""
                    update hospitals
                    set {assignments},
                        record_version = record_version + 1,
                        updated_at = now()
                    where id = %s and record_version = %s and deleted_at is null
                    """,
                    [*values.values(), hospital_id, expected_version],
                )
            else:
                result = conn.execute(
                    """
                    update hospitals
                    set record_version = record_version + 1, updated_at = now()
                    where id = %s and record_version = %s and deleted_at is null
                    """,
                    (hospital_id, expected_version),
                )
            if result.rowcount != 1:
                raise StaleVersion(hospital_id)

            relation_fields = requested & {"aliases", "campuses", "channels"}
            if relation_fields:
                self._replace_relations(
                    conn,
                    hospital_id,
                    aliases=payload.aliases if "aliases" in requested else None,
                    campuses=payload.campuses if "campuses" in requested else None,
                    channels=payload.channels if "channels" in requested else None,
                )
            data = payload.model_dump(
                mode="json", by_alias=True, exclude_unset=True
            )
            self._write_provenance(
                conn,
                hospital_id,
                payload.provenance,
                data,
                request_id=request_id,
            )
            after = self._get_hospital(conn, hospital_id, include_deleted=True)
            conn.execute(
                """
                insert into hospital_change_events (
                  hospital_id, operation, record_version, actor_id,
                  change_reason, changed_fields, before_data, after_data,
                  request_id
                ) values (%s, 'update', %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    hospital_id,
                    after["recordVersion"],
                    actor_id,
                    change_reason,
                    sorted(requested),
                    _json_value(before),
                    _json_value(after),
                    request_id,
                ),
            )
        return after

    def delete_hospital(
        self,
        hospital_id: str,
        *,
        expected_version: int,
        actor_id: str,
        change_reason: str,
        request_id: str,
    ) -> None:
        with self.connect() as conn:
            before = self._get_hospital(conn, hospital_id, include_deleted=False)
            if before["recordVersion"] != expected_version:
                raise StaleVersion(hospital_id)
            result = conn.execute(
                """
                update hospitals
                set deleted_at = now(), record_version = record_version + 1,
                    updated_at = now()
                where id = %s and record_version = %s and deleted_at is null
                returning record_version, deleted_at
                """,
                (hospital_id, expected_version),
            ).fetchone()
            if result is None:
                raise StaleVersion(hospital_id)
            conn.execute(
                """
                insert into hospital_change_events (
                  hospital_id, operation, record_version, actor_id,
                  change_reason, changed_fields, before_data, after_data,
                  request_id
                ) values (%s, 'delete', %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    hospital_id,
                    result["record_version"],
                    actor_id,
                    change_reason,
                    ["deletedAt"],
                    _json_value(before),
                    _json_value(
                        {
                            **before,
                            "recordVersion": result["record_version"],
                            "deletedAt": result["deleted_at"],
                        }
                    ),
                    request_id,
                ),
            )

    def _insert_hospital(
        self,
        conn: psycopg.Connection[dict[str, Any]],
        hospital_id: str,
        payload: HospitalCreate,
    ) -> None:
        region = payload.region.model_dump()
        grade = payload.grade.model_dump(by_alias=True) if payload.grade else {}
        conn.execute(
            """
            insert into hospitals (
              id, canonical_name, institution_code, registration_number,
              country_code, province_code, province_name, city_code, city_name,
              district_code, district_name, grade_level, grade_class,
              grade_label, status, extensions, schema_version
            ) values (
              %s, %s, %s, %s, 'CN', %s, %s, %s, %s, %s, %s, %s, %s, %s,
              %s, %s, '0.1.0'
            )
            """,
            (
                hospital_id,
                payload.canonicalName,
                payload.institutionCode,
                payload.registrationNumber,
                region["provinceCode"],
                region["provinceName"],
                region["cityCode"],
                region["cityName"],
                region["districtCode"],
                region["districtName"],
                grade.get("level"),
                grade.get("class"),
                grade.get("label"),
                payload.status,
                _json_value(payload.extensions),
            ),
        )

    def _replace_relations(
        self,
        conn: psycopg.Connection[dict[str, Any]],
        hospital_id: str,
        *,
        aliases: list[HospitalAlias] | None,
        campuses: list[CampusWrite] | None,
        channels: list[Channel] | None,
    ) -> None:
        if channels is not None:
            conn.execute(
                "delete from hospital_channels where hospital_id = %s",
                (hospital_id,),
            )
        if campuses is not None:
            conn.execute("delete from campuses where hospital_id = %s", (hospital_id,))
        if aliases is not None:
            conn.execute(
                "delete from hospital_aliases where hospital_id = %s",
                (hospital_id,),
            )
            for alias in aliases:
                conn.execute(
                    """
                    insert into hospital_aliases (
                      hospital_id, alias, alias_type, is_current
                    ) values (%s, %s, %s, true)
                    """,
                    (hospital_id, alias.name, alias.type),
                )
        if campuses is not None:
            for campus in campuses:
                region = campus.region.model_dump() if campus.region else {}
                location = campus.location or {}
                conn.execute(
                    """
                    insert into campuses (
                      id, hospital_id, name, is_main, province_code,
                      province_name, city_code, city_name, district_code,
                      district_name, address, longitude, latitude,
                      coordinate_system, status, extensions
                    ) values (
                      %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                      %s, %s, %s
                    )
                    """,
                    (
                        campus.id or str(uuid.uuid4()),
                        hospital_id,
                        campus.name,
                        campus.isMain,
                        region.get("provinceCode"),
                        region.get("provinceName"),
                        region.get("cityCode"),
                        region.get("cityName"),
                        region.get("districtCode"),
                        region.get("districtName"),
                        campus.address,
                        location.get("longitude"),
                        location.get("latitude"),
                        location.get("coordinateSystem", "unknown"),
                        campus.status,
                        _json_value(campus.extensions),
                    ),
                )
        if channels is not None:
            for channel in channels:
                conn.execute(
                    """
                    insert into hospital_channels (
                      hospital_id, channel_type, label, value, is_official,
                      status
                    ) values (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        hospital_id,
                        channel.type,
                        channel.label,
                        channel.value,
                        channel.official,
                        channel.status,
                    ),
                )

    def _write_provenance(
        self,
        conn: psycopg.Connection[dict[str, Any]],
        hospital_id: str,
        provenance: MutationProvenance,
        payload: dict[str, Any],
        *,
        request_id: str,
    ) -> None:
        for source in provenance.sources:
            source_url = str(source.url)
            source_key = "manual-" + hashlib.sha256(
                source_url.encode("utf-8")
            ).hexdigest()[:24]
            source_row = conn.execute(
                """
                insert into data_sources (
                  source_key, name, source_type, base_url,
                  redistribution_status, reliability_level
                ) values (%s, %s, 'manual', %s, 'unknown', 3)
                on conflict (source_key) do update set
                  name = excluded.name, base_url = excluded.base_url,
                  updated_at = now()
                returning id
                """,
                (source_key, source.name, source_url),
            ).fetchone()
            snapshot_row = conn.execute(
                """
                insert into source_snapshots (
                  source_id, source_url, fetched_at, response_metadata,
                  collector_name, collector_version
                ) values (%s, %s, %s, %s, 'ohdb-admin-api', '0.1.0')
                on conflict (source_id, source_url, fetched_at) do update set
                  response_metadata = excluded.response_metadata
                returning id
                """,
                (
                    source_row["id"],
                    source_url,
                    source.collectedAt,
                    _json_value(
                        {
                            "dataAsOf": (
                                source.dataAsOf.isoformat()
                                if source.dataAsOf
                                else None
                            )
                        }
                    ),
                ),
            ).fetchone()
            source_record = conn.execute(
                """
                insert into source_records (
                  snapshot_id, external_record_id, entity_hint, raw_name,
                  capture_kind, source_schema_version, raw_payload, captured_at
                ) values (
                  %s, %s, 'hospital', %s, 'derived_evidence',
                  'ohdb-admin-evidence/0.1.0', %s, %s
                )
                returning id
                """,
                (
                    snapshot_row["id"],
                    f"{hospital_id}:{request_id}",
                    payload.get("canonicalName"),
                    _json_value(
                        {
                            "dataAsOf": (
                                source.dataAsOf.isoformat()
                                if source.dataAsOf
                                else None
                            ),
                            "fields": source.fields,
                            "sourceName": source.name,
                            "sourceUrl": source_url,
                        }
                    ),
                    source.collectedAt,
                ),
            ).fetchone()
            for field_path in dict.fromkeys(source.fields):
                conn.execute(
                    """
                    insert into source_claims (
                      entity_type, entity_id, field_path, claimed_value,
                      source_record_id, confidence_level, review_status
                    ) values ('hospital', %s, %s, %s, %s, 3, 'pending')
                    """,
                    (
                        hospital_id,
                        field_path,
                        _json_value(self._field_value(payload, field_path)),
                        source_record["id"],
                    ),
                )

    @staticmethod
    def _field_value(payload: dict[str, Any], field_path: str) -> Any:
        value: Any = payload
        for part in field_path.split("."):
            if not isinstance(value, dict) or part not in value:
                return None
            value = value[part]
        return value

    @staticmethod
    def _write_fields(payload: HospitalCreate) -> Iterable[str]:
        return (
            field
            for field in payload.model_fields_set
            if field != "provenance"
        )
