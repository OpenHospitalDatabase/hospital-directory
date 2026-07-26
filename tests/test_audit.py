import json
import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook, load_workbook

from ohdb_hospital_directory.audit import EXPECTED_HEADERS, audit_workbook
from ohdb_hospital_directory.repair import apply_repairs


def write_workbook(path: Path, rows: list[list[object]]) -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "最终清洗名单"
    sheet.append(EXPECTED_HEADERS)
    for row in rows:
        sheet.append(row)
    workbook.save(path)


def complete_row(name: str, registration_number: str = "") -> list[object]:
    return [
        registration_number or None,
        None,
        name,
        None,
        None,
        "北京市",
        "北京市",
        "朝阳区",
        "示例地址",
        None,
        "https://example.org/",
    ]


class AuditTests(unittest.TestCase):
    def test_clean_workbook_has_no_errors(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "clean.xlsx"
            write_workbook(path, [complete_row("示例医院")])
            report = audit_workbook(path)
            self.assertEqual(report["issue_counts"]["error"], 0)
            self.assertEqual(report["record_count"], 1)

    def test_duplicate_name_and_registration_number_fail(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "duplicate.xlsx"
            row = complete_row("示例医院", "ABC123")
            write_workbook(path, [row, row])
            report = audit_workbook(path)
            codes = {item["code"] for item in report["issues"]}
            self.assertIn("duplicate_canonical_name", codes)
            self.assertIn("duplicate_registration_number", codes)
            self.assertEqual(report["status"], "fail")

    def test_missing_region_fails(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "missing.xlsx"
            row = complete_row("示例医院")
            row[5] = None
            write_workbook(path, [row])
            report = audit_workbook(path)
            self.assertEqual(report["status"], "fail")
            self.assertTrue(
                any(
                    item["code"] == "missing_required_field"
                    and item["field"] == "省份"
                    for item in report["issues"]
                )
            )

    def test_reviewed_subset_duplicate_is_removed(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source.xlsx"
            output = root / "output.xlsx"
            config = root / "repairs.json"
            full = complete_row("示例医院", "ABC123")
            subset = ["ABC123", None, "示例医院"] + [None] * 8
            write_workbook(source, [full, subset])
            config.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "deduplications": [
                            {
                                "canonical_name": "示例医院",
                                "registration_number": "ABC123",
                                "reason": "test",
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            applied = apply_repairs(source, config, output)
            workbook = load_workbook(output, read_only=True)
            self.assertEqual(workbook["最终清洗名单"].max_row, 2)
            workbook.close()
            self.assertEqual(len(applied), 1)


if __name__ == "__main__":
    unittest.main()
