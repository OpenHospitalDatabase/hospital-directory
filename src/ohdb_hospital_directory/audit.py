from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from openpyxl import load_workbook


EXPECTED_SHEET = "最终清洗名单"
EXPECTED_HEADERS = (
    "登记号",
    "审批机构",
    "标准名称",
    "别名或旧称",
    "院区分院信息",
    "省份",
    "城市",
    "区县",
    "详细地址",
    "诊疗科目",
    "官网",
)
REQUIRED_FIELDS = ("标准名称", "省份", "城市")
ERROR_VALUES = {"#REF!", "#DIV/0!", "#VALUE!", "#N/A", "#NAME?"}
WARNING_THRESHOLDS = {
    "登记号": 0.50,
    "审批机构": 0.50,
    "区县": 0.80,
    "详细地址": 0.50,
    "官网": 0.75,
}


def text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def issue(severity: str, code: str, message: str, **details: Any) -> dict[str, Any]:
    value = {"severity": severity, "code": code, "message": message}
    value.update(details)
    return value


def finalize_report(report: dict[str, Any]) -> dict[str, Any]:
    counts = Counter(item["severity"] for item in report["issues"])
    report["issue_counts"] = {
        "error": counts["error"],
        "warning": counts["warning"],
    }
    if counts["error"]:
        report["status"] = "fail"
    elif counts["warning"]:
        report["status"] = "pass_with_warnings"
    else:
        report["status"] = "pass"
    return report


def audit_workbook(path: Path) -> dict[str, Any]:
    path = path.resolve()
    report: dict[str, Any] = {
        "report_version": "1.0.0",
        "source_file": path.name,
        "source_sha256": file_sha256(path),
        "sheet": EXPECTED_SHEET,
        "issues": [],
    }
    workbook = load_workbook(path, read_only=False, data_only=False)

    if workbook.sheetnames != [EXPECTED_SHEET]:
        report["issues"].append(
            issue(
                "error",
                "unexpected_sheets",
                "Curated workbook must contain exactly one expected sheet.",
                actual=workbook.sheetnames,
                expected=[EXPECTED_SHEET],
            )
        )
    if EXPECTED_SHEET not in workbook.sheetnames:
        workbook.close()
        return finalize_report(report)

    sheet = workbook[EXPECTED_SHEET]
    headers = tuple(text(cell.value) for cell in sheet[1])
    report["headers"] = list(headers)
    if headers != EXPECTED_HEADERS:
        report["issues"].append(
            issue(
                "error",
                "unexpected_headers",
                "Curated workbook headers do not match the v0.1 ingestion contract.",
                actual=list(headers),
                expected=list(EXPECTED_HEADERS),
            )
        )
        workbook.close()
        return finalize_report(report)

    rows: list[tuple[int, dict[str, Any]]] = []
    blank_rows: list[int] = []
    for row_number, values in enumerate(
        sheet.iter_rows(min_row=2, max_col=len(headers), values_only=True), 2
    ):
        record = dict(zip(headers, values))
        if any(text(value) for value in values):
            rows.append((row_number, record))
        else:
            blank_rows.append(row_number)

    total = len(rows)
    report["record_count"] = total
    if not total:
        report["issues"].append(
            issue("error", "empty_dataset", "Curated workbook has no data records.")
        )
        workbook.close()
        return finalize_report(report)
    if blank_rows:
        report["issues"].append(
            issue(
                "warning",
                "blank_rows",
                "Workbook contains blank rows inside the used range.",
                rows=blank_rows,
            )
        )

    field_stats: dict[str, dict[str, Any]] = {}
    comment_rows: set[int] = set()
    for column_index, header in enumerate(headers, 1):
        nonempty = sum(bool(text(record[header])) for _, record in rows)
        comments = 0
        for row_number, _ in rows:
            if sheet.cell(row_number, column_index).comment:
                comments += 1
                comment_rows.add(row_number)
        field_stats[header] = {
            "nonempty": nonempty,
            "total": total,
            "rate": round(nonempty / total, 4),
            "comment_count": comments,
        }
    report["field_stats"] = field_stats
    report["source_evidence"] = {
        "rows_with_cell_comments": len(comment_rows),
        "total": total,
        "rate": round(len(comment_rows) / total, 4),
    }

    for field in REQUIRED_FIELDS:
        missing = [row_number for row_number, record in rows if not text(record[field])]
        if missing:
            report["issues"].append(
                issue(
                    "error",
                    "missing_required_field",
                    f"Required field {field} is missing.",
                    field=field,
                    count=len(missing),
                    rows=missing,
                )
            )

    for field, threshold in WARNING_THRESHOLDS.items():
        rate = field_stats[field]["rate"]
        if rate < threshold:
            report["issues"].append(
                issue(
                    "warning",
                    "low_field_coverage",
                    f"Field {field} coverage is below the current quality target.",
                    field=field,
                    rate=rate,
                    target=threshold,
                )
            )

    evidence_rate = report["source_evidence"]["rate"]
    if evidence_rate < 0.90:
        report["issues"].append(
            issue(
                "warning",
                "low_source_evidence_coverage",
                "Too few rows contain field-level source evidence comments.",
                rate=evidence_rate,
                target=0.90,
            )
        )

    values_to_rows: dict[str, dict[str, list[int]]] = {
        "标准名称": defaultdict(list),
        "登记号": defaultdict(list),
    }
    for row_number, record in rows:
        for field in values_to_rows:
            value = text(record[field])
            if value:
                values_to_rows[field][value].append(row_number)
    for field, code in (
        ("标准名称", "duplicate_canonical_name"),
        ("登记号", "duplicate_registration_number"),
    ):
        for value, row_numbers in sorted(values_to_rows[field].items()):
            if len(row_numbers) > 1:
                report["issues"].append(
                    issue(
                        "error",
                        code,
                        f"Field {field} must be unique when present.",
                        field=field,
                        value=value,
                        rows=row_numbers,
                    )
                )

    invalid_urls = []
    for row_number, record in rows:
        value = text(record["官网"])
        if not value:
            continue
        parsed = urlparse(value)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            invalid_urls.append({"row": row_number, "value": value})
    if invalid_urls:
        report["issues"].append(
            issue(
                "error",
                "invalid_official_url",
                "Official website values must be absolute HTTP(S) URLs.",
                count=len(invalid_urls),
                records=invalid_urls,
            )
        )

    formulas = []
    excel_errors = []
    for workbook_sheet in workbook.worksheets:
        for row in workbook_sheet.iter_rows():
            for cell in row:
                if cell.data_type == "f":
                    formulas.append(f"{workbook_sheet.title}!{cell.coordinate}")
                if cell.data_type == "e" or (
                    isinstance(cell.value, str) and cell.value in ERROR_VALUES
                ):
                    excel_errors.append(
                        {
                            "cell": f"{workbook_sheet.title}!{cell.coordinate}",
                            "value": cell.value,
                        }
                    )
    report["formula_count"] = len(formulas)
    report["excel_error_count"] = len(excel_errors)
    if formulas:
        report["issues"].append(
            issue(
                "error",
                "formula_cells",
                "Curated data must contain materialized values rather than formulas.",
                cells=formulas,
            )
        )
    if excel_errors:
        report["issues"].append(
            issue(
                "error",
                "excel_errors",
                "Workbook contains Excel error values.",
                cells=excel_errors,
            )
        )

    report["province_counts"] = dict(
        sorted(
            Counter(text(record["省份"]) for _, record in rows).items(),
            key=lambda item: item[0],
        )
    )
    workbook.close()
    return finalize_report(report)


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Curated hospital data audit",
        "",
        f"- Status: `{report['status']}`",
        f"- Source: `{report['source_file']}`",
        f"- SHA-256: `{report['source_sha256']}`",
        f"- Records: {report.get('record_count', 0)}",
        f"- Errors: {report['issue_counts']['error']}",
        f"- Warnings: {report['issue_counts']['warning']}",
        "",
        "## Quality issues",
        "",
        "| Severity | Code | Message |",
        "| --- | --- | --- |",
    ]
    if report["issues"]:
        for item in report["issues"]:
            lines.append(
                f"| {item['severity']} | `{item['code']}` | {item['message']} |"
            )
    else:
        lines.append("| — | — | No issues |")

    if "field_stats" in report:
        lines.extend(
            [
                "",
                "## Field coverage",
                "",
                "| Field | Non-empty | Rate | Evidence comments |",
                "| --- | ---: | ---: | ---: |",
            ]
        )
        for field, stats in report["field_stats"].items():
            lines.append(
                f"| {field} | {stats['nonempty']}/{stats['total']} | "
                f"{stats['rate']:.1%} | {stats['comment_count']} |"
            )
        evidence = report["source_evidence"]
        lines.extend(
            [
                "",
                "## Source evidence",
                "",
                f"Rows with at least one field-level source comment: "
                f"{evidence['rows_with_cell_comments']}/{evidence['total']} "
                f"({evidence['rate']:.1%}).",
            ]
        )
    lines.append("")
    return "\n".join(lines)


def write_report(
    report: dict[str, Any], json_path: Path | None, markdown_path: Path | None
) -> None:
    if json_path:
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    if markdown_path:
        markdown_path.parent.mkdir(parents=True, exist_ok=True)
        markdown_path.write_text(render_markdown(report), encoding="utf-8")


def default_root() -> Path:
    return Path(__file__).resolve().parents[2]


def main() -> int:
    root = default_root()
    parser = argparse.ArgumentParser(
        description="Audit the OHDB curated hospital workbook."
    )
    parser.add_argument(
        "workbook",
        nargs="?",
        type=Path,
        default=root / "data" / "curated" / "2026 全国三甲医院清单-最终清洗版.xlsx",
    )
    parser.add_argument(
        "--json",
        type=Path,
        default=root / "reports" / "curated-audit.json",
    )
    parser.add_argument(
        "--markdown",
        type=Path,
        default=root / "reports" / "curated-audit.md",
    )
    args = parser.parse_args()
    report = audit_workbook(args.workbook)
    write_report(report, args.json, args.markdown)
    print(
        f"{report['status']}: {report.get('record_count', 0)} records, "
        f"{report['issue_counts']['error']} errors, "
        f"{report['issue_counts']['warning']} warnings"
    )
    return 1 if report["status"] == "fail" else 0


if __name__ == "__main__":
    raise SystemExit(main())
