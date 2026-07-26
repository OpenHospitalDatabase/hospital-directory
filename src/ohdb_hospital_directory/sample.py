from __future__ import annotations

import argparse
import json
import re
import uuid
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from jsonschema import Draft202012Validator, FormatChecker

from .audit import EXPECTED_HEADERS, EXPECTED_SHEET, file_sha256, text


OHDB_NAMESPACE = uuid.uuid5(
    uuid.NAMESPACE_URL, "https://github.com/OpenHospitalDatabase"
)
COMMENT_FIELDS = ("登记号", "审批机构", "详细地址", "诊疗科目")


def parse_source_comment(value: str) -> dict[str, str]:
    result = {}
    for line in value.splitlines():
        if ":" not in line:
            continue
        key, item = line.split(":", 1)
        result[key.strip()] = item.strip()
    required = {"Source", "网站机构名称", "数据截止", "抓取时间", "详情"}
    missing = required.difference(result)
    if missing:
        raise ValueError(f"Source comment is missing fields: {sorted(missing)}")
    return result


def parse_chinese_date(value: str) -> str:
    match = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日", value)
    if not match:
        raise ValueError(f"Unsupported source date: {value}")
    year, month, day = (int(item) for item in match.groups())
    return f"{year:04d}-{month:02d}-{day:02d}"


def split_aliases(value: Any, canonical_name: str) -> list[dict[str, str]]:
    aliases = []
    seen = set()
    for item in re.split(r"[\n；;|]+", text(value)):
        item = item.strip()
        if not item or item == canonical_name or item in seen:
            continue
        seen.add(item)
        aliases.append({"name": item, "type": "alias"})
    return aliases


def stable_hospital_id(registration_number: str) -> str:
    return str(uuid.uuid5(OHDB_NAMESPACE, f"cn:registration:{registration_number}"))


def source_comment_for_row(sheet, row_number: int, indexes: dict[str, int]) -> str:
    comments = {
        sheet.cell(row_number, indexes[field]).comment.text
        for field in COMMENT_FIELDS
        if sheet.cell(row_number, indexes[field]).comment
    }
    if not comments:
        return ""
    if len(comments) != 1:
        raise ValueError(f"Conflicting source comments at row {row_number}")
    return comments.pop()


def build_record(record: dict[str, Any], source: dict[str, str]) -> dict[str, Any]:
    canonical_name = text(record["标准名称"])
    registration_number = text(record["登记号"])
    collected_at = source["抓取时间"]
    extensions = {}
    for key, field in (
        ("approvalAuthority", "审批机构"),
        ("rawCampusText", "院区分院信息"),
        ("officialAddressText", "详细地址"),
        ("licensedPracticeScope", "诊疗科目"),
    ):
        value = text(record[field])
        if value:
            extensions[key] = value

    channels = []
    website = text(record["官网"])
    if website:
        channels.append(
            {
                "type": "official_website",
                "label": "待核验官网",
                "value": website,
                "official": False,
                "status": "suspected",
            }
        )

    return {
        "id": stable_hospital_id(registration_number),
        "canonicalName": canonical_name,
        "institutionCode": None,
        "registrationNumber": registration_number,
        "countryCode": "CN",
        "region": {
            "provinceCode": None,
            "provinceName": text(record["省份"]) or None,
            "cityCode": None,
            "cityName": text(record["城市"]) or None,
            "districtCode": None,
            "districtName": text(record["区县"]) or None,
        },
        "status": "unknown",
        "aliases": split_aliases(record["别名或旧称"], canonical_name),
        "campuses": [],
        "channels": channels,
        "extensions": extensions,
        "provenance": {
            "reviewStatus": "pending",
            "sources": [
                {
                    "name": source["Source"],
                    "url": source["详情"],
                    "collectedAt": collected_at,
                    "dataAsOf": parse_chinese_date(source["数据截止"]),
                    "fields": [
                        "canonicalName",
                        "registrationNumber",
                        "region",
                        "extensions.approvalAuthority",
                        "extensions.officialAddressText",
                        "extensions.licensedPracticeScope",
                    ],
                }
            ],
        },
        "schemaVersion": "0.1.0",
        "lastVerifiedAt": collected_at,
        "updatedAt": collected_at,
    }


def validate_records(records: list[dict[str, Any]], schema_path: Path) -> None:
    if not records:
        raise ValueError("No records were generated")
    for field in ("id", "canonicalName", "registrationNumber"):
        values = [text(record[field]) for record in records]
        if any(not value for value in values):
            raise ValueError(f"Generated records are missing {field}")
        if len(values) != len(set(values)):
            raise ValueError(f"Generated field is not unique: {field}")
    for record in records:
        if record["countryCode"] != "CN" or record["schemaVersion"] != "0.1.0":
            raise ValueError("Generated record contract mismatch")
        if not record["provenance"]["sources"]:
            raise ValueError("Generated record lacks provenance")
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    errors = []
    for index, record in enumerate(records):
        for validation_error in validator.iter_errors(record):
            errors.append(
                {
                    "record": index,
                    "path": ".".join(str(item) for item in validation_error.path),
                    "message": validation_error.message,
                }
            )
    if errors:
        raise ValueError(
            "Generated records do not match hospital.schema.json: "
            + json.dumps(errors[:20], ensure_ascii=False)
        )


def build_sample(workbook_path: Path, limit: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    workbook = load_workbook(workbook_path, read_only=False, data_only=False)
    if workbook.sheetnames != [EXPECTED_SHEET]:
        raise ValueError("Input workbook must contain only the curated sheet")
    sheet = workbook[EXPECTED_SHEET]
    headers = tuple(text(cell.value) for cell in sheet[1])
    if headers != EXPECTED_HEADERS:
        raise ValueError("Input workbook headers do not match the curated contract")
    indexes = {header: index + 1 for index, header in enumerate(headers)}

    eligible = []
    for row_number, values in enumerate(
        sheet.iter_rows(min_row=2, max_col=len(headers), values_only=True), 2
    ):
        record = dict(zip(headers, values))
        registration_number = text(record["登记号"])
        comment = source_comment_for_row(sheet, row_number, indexes)
        if not registration_number or not comment:
            continue
        source = parse_source_comment(comment)
        if source["Source"] != "北京市卫生健康委员会医疗机构查询":
            continue
        eligible.append(build_record(record, source))
    workbook.close()

    eligible.sort(key=lambda record: record["canonicalName"])
    if len(eligible) < limit:
        raise ValueError(
            f"Only {len(eligible)} official-source records are eligible; requested {limit}"
        )
    records = eligible[:limit]
    schema_path = Path(__file__).resolve().parents[2] / "schema" / "json" / "hospital.schema.json"
    validate_records(records, schema_path)
    manifest = {
        "manifestVersion": "1.0.0",
        "schemaVersion": "0.1.0",
        "sourceFile": workbook_path.name,
        "sourceSha256": file_sha256(workbook_path),
        "selection": "Canonical-name order from records with Beijing health authority field evidence and a registration number.",
        "eligibleRecords": len(eligible),
        "sampleRecords": len(records),
        "allHaveRegistrationNumber": all(
            bool(record["registrationNumber"]) for record in records
        ),
        "allHaveOfficialFieldEvidence": all(
            record["provenance"]["sources"][0]["name"]
            == "北京市卫生健康委员会医疗机构查询"
            for record in records
        ),
        "gradeExported": False,
        "gradeNote": "Grade is not exported until per-record grade evidence is represented.",
    }
    return records, manifest


def write_jsonl(records: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(
        description="Build an internal official-source OHDB sample."
    )
    parser.add_argument(
        "workbook",
        nargs="?",
        type=Path,
        default=root / "data" / "curated" / "2026 全国三甲医院清单-最终清洗版.xlsx",
    )
    parser.add_argument("--limit", type=int, default=30)
    parser.add_argument(
        "--output",
        type=Path,
        default=root
        / "data"
        / "curated"
        / "samples"
        / "beijing-official-30.jsonl",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=root / "reports" / "official-source-sample.json",
    )
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be positive")
    records, manifest = build_sample(args.workbook, args.limit)
    write_jsonl(records, args.output)
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        f"built {len(records)} records from {manifest['eligibleRecords']} "
        f"eligible official-source records"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
