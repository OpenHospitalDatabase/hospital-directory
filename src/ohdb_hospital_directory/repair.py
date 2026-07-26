from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from .audit import EXPECTED_HEADERS, EXPECTED_SHEET, text


def row_score(sheet, row_number: int, column_count: int) -> tuple[int, int]:
    nonempty = 0
    comments = 0
    for column in range(1, column_count + 1):
        cell = sheet.cell(row_number, column)
        nonempty += bool(text(cell.value))
        comments += cell.comment is not None
    return nonempty, comments


def apply_repairs(source: Path, config: Path, output: Path) -> list[dict[str, Any]]:
    settings = json.loads(config.read_text(encoding="utf-8"))
    if settings.get("version") != 1:
        raise ValueError("Unsupported repair configuration version")

    workbook = load_workbook(source, read_only=False, data_only=False)
    if workbook.sheetnames != [EXPECTED_SHEET]:
        raise ValueError("Input workbook must contain only the curated sheet")
    sheet = workbook[EXPECTED_SHEET]
    headers = tuple(text(cell.value) for cell in sheet[1])
    if headers != EXPECTED_HEADERS:
        raise ValueError("Input workbook headers do not match the curated contract")
    indexes = {header: index + 1 for index, header in enumerate(headers)}

    applied = []
    rows_to_delete: list[int] = []
    for rule in settings.get("deduplications", []):
        name = rule["canonical_name"]
        registration_number = rule.get("registration_number", "")
        candidates = []
        for row_number in range(2, sheet.max_row + 1):
            if text(sheet.cell(row_number, indexes["标准名称"]).value) != name:
                continue
            if registration_number and text(
                sheet.cell(row_number, indexes["登记号"]).value
            ) != registration_number:
                continue
            candidates.append(row_number)

        if len(candidates) == 1:
            continue
        if len(candidates) < 2:
            raise ValueError(f"Repair target not found: {name}")

        keep = max(
            candidates,
            key=lambda row_number: row_score(sheet, row_number, len(headers)),
        )
        for row_number in candidates:
            if row_number == keep:
                continue
            for column in range(1, len(headers) + 1):
                duplicate_value = text(sheet.cell(row_number, column).value)
                keep_value = text(sheet.cell(keep, column).value)
                if duplicate_value and duplicate_value != keep_value:
                    header = headers[column - 1]
                    raise ValueError(
                        f"Refusing lossy deduplication for {name}: "
                        f"{header} differs at rows {keep}/{row_number}"
                    )
            rows_to_delete.append(row_number)
            applied.append(
                {
                    "action": "drop_subset_duplicate",
                    "canonical_name": name,
                    "kept_row": keep,
                    "deleted_row": row_number,
                    "reason": rule["reason"],
                }
            )

    for row_number in sorted(set(rows_to_delete), reverse=True):
        sheet.delete_rows(row_number)
    output.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(output)
    workbook.close()
    return applied


def default_root() -> Path:
    return Path(__file__).resolve().parents[2]


def main() -> int:
    root = default_root()
    parser = argparse.ArgumentParser(
        description="Apply reviewed OHDB curated workbook repairs."
    )
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--config",
        type=Path,
        default=root / "config" / "curated-repairs.json",
    )
    args = parser.parse_args()
    applied = apply_repairs(args.source, args.config, args.output)
    print(json.dumps({"applied": applied}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
