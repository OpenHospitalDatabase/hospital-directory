import hashlib
import unittest
from pathlib import Path

from pglast import parse_sql

from ohdb_hospital_directory.postgres_seed import (
    build_seed,
    sql_text,
    stable_seed_id,
)


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "schema" / "json" / "hospital.schema.json"
CORE_SQL = ROOT / "schema" / "postgresql" / "001_core.sql"
ADMIN_SQL = ROOT / "schema" / "postgresql" / "002_admin_mutations.sql"
SERVICE_KEYS_SQL = (
    ROOT / "schema" / "postgresql" / "003_service_api_keys.sql"
)
ACCEPTANCE_SQL = (
    ROOT
    / "schema"
    / "postgresql"
    / "acceptance"
    / "001_beijing_sample.sql"
)
ADMIN_ACCEPTANCE_SQL = (
    ROOT
    / "schema"
    / "postgresql"
    / "acceptance"
    / "002_admin_mutations.sql"
)
SERVICE_KEYS_ACCEPTANCE_SQL = (
    ROOT
    / "schema"
    / "postgresql"
    / "acceptance"
    / "003_service_api_keys.sql"
)


def parse_psql(value: str):
    sql = "\n".join(
        line for line in value.splitlines() if not line.startswith("\\")
    )
    return parse_sql(sql)


def synthetic_record():
    return {
        "id": "8d86af98-6ec0-46f1-9c59-a4573e7abc11",
        "canonicalName": "测试'O医院",
        "institutionCode": None,
        "registrationNumber": "TEST-001",
        "countryCode": "CN",
        "region": {
            "provinceCode": "110000",
            "provinceName": "北京市",
            "cityCode": "110100",
            "cityName": "北京市",
            "districtCode": None,
            "districtName": None,
        },
        "status": "unknown",
        "aliases": [{"name": "测试医院", "type": "alias"}],
        "campuses": [
            {
                "id": "486d10d4-5423-45e7-991c-9e8224d65247",
                "name": "主院区",
                "isMain": True,
                "region": {
                    "provinceCode": "110000",
                    "provinceName": "北京市",
                    "cityCode": "110100",
                    "cityName": "北京市",
                    "districtCode": None,
                    "districtName": None,
                },
                "address": None,
                "location": None,
                "status": "unknown",
                "extensions": {},
            }
        ],
        "channels": [
            {
                "type": "official_website",
                "label": "待核验官网",
                "value": "https://example.org/hospital",
                "official": False,
                "status": "suspected",
            }
        ],
        "extensions": {"approvalAuthority": "测试审批机构"},
        "provenance": {
            "reviewStatus": "pending",
            "sources": [
                {
                    "name": "北京市卫生健康委员会医疗机构查询",
                    "url": "https://example.org/source/TEST-001",
                    "collectedAt": "2026-07-26T00:00:00Z",
                    "dataAsOf": "2026-07-25",
                    "fields": [
                        "canonicalName",
                        "registrationNumber",
                        "region",
                        "extensions.approvalAuthority",
                    ],
                }
            ],
        },
        "schemaVersion": "0.1.0",
        "lastVerifiedAt": "2026-07-26T00:00:00Z",
        "updatedAt": "2026-07-26T00:00:00Z",
    }


class PostgresSeedTests(unittest.TestCase):
    def test_sql_text_escapes_apostrophes(self):
        self.assertEqual(sql_text("O'Hospital"), "'O''Hospital'")

    def test_stable_seed_id_is_repeatable(self):
        first = stable_seed_id("claim", "hospital", "field")
        second = stable_seed_id("claim", "hospital", "field")
        self.assertEqual(first, second)

    def test_seed_is_deterministic_and_covers_relations(self):
        sql_one, manifest_one = build_seed([synthetic_record()], SCHEMA)
        sql_two, manifest_two = build_seed([synthetic_record()], SCHEMA)

        self.assertEqual(
            hashlib.sha256(sql_one.encode()).hexdigest(),
            hashlib.sha256(sql_two.encode()).hexdigest(),
        )
        self.assertEqual(manifest_one, manifest_two)
        self.assertIn("测试''O医院", sql_one)
        self.assertIn("'derived_evidence'", sql_one)
        self.assertIn("insert into hospitals", sql_one)
        self.assertIn("insert into hospital_aliases", sql_one)
        self.assertIn("insert into campuses", sql_one)
        self.assertIn("insert into hospital_channels", sql_one)
        self.assertIn("insert into source_claims", sql_one)
        self.assertEqual(manifest_one["records"], 1)
        self.assertEqual(manifest_one["sourceClaims"], 4)
        self.assertEqual(manifest_one["aliases"], 1)
        self.assertEqual(manifest_one["campuses"], 1)
        self.assertEqual(manifest_one["channels"], 1)

    def test_postgresql_contract_files_parse(self):
        parse_psql(CORE_SQL.read_text(encoding="utf-8"))
        parse_psql(ADMIN_SQL.read_text(encoding="utf-8"))
        parse_psql(SERVICE_KEYS_SQL.read_text(encoding="utf-8"))
        parse_psql(ACCEPTANCE_SQL.read_text(encoding="utf-8"))
        parse_psql(ADMIN_ACCEPTANCE_SQL.read_text(encoding="utf-8"))
        parse_psql(
            SERVICE_KEYS_ACCEPTANCE_SQL.read_text(encoding="utf-8")
        )

    def test_generated_seed_parses_as_postgresql(self):
        sql, _ = build_seed([synthetic_record()], SCHEMA)
        parse_psql(sql)


if __name__ == "__main__":
    unittest.main()
