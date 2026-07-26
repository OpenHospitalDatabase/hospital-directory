import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment

from ohdb_hospital_directory.audit import EXPECTED_HEADERS
from ohdb_hospital_directory.sample import (
    build_sample,
    parse_chinese_date,
    stable_hospital_id,
)


SOURCE_COMMENT = """Source: 北京市卫生健康委员会医疗机构查询
网站机构名称: 示例医院
数据截止: 2026年7月12日0时
抓取时间: 2026-07-16T03:36:58.760Z
详情: https://example.org/detail/1"""


def write_source_workbook(path: Path) -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "最终清洗名单"
    sheet.append(EXPECTED_HEADERS)
    for index, name in enumerate(("甲医院", "乙医院"), 1):
        sheet.append(
            [
                f"REG{index}",
                "北京市卫生健康委员会",
                name,
                None,
                None,
                "北京市",
                "北京市",
                "朝阳区",
                "示例地址",
                "内科",
                "https://example.org/",
            ]
        )
        for column in (1, 2, 9, 10):
            sheet.cell(index + 1, column).comment = Comment(
                SOURCE_COMMENT.replace("示例医院", name).replace(
                    "/1", f"/{index}"
                ),
                "Test",
            )
    workbook.save(path)
    workbook.close()


class SampleTests(unittest.TestCase):
    def test_chinese_date_is_normalized(self) -> None:
        self.assertEqual(parse_chinese_date("2026年7月12日0时"), "2026-07-12")

    def test_stable_id_is_repeatable(self) -> None:
        self.assertEqual(
            stable_hospital_id("REG1"),
            stable_hospital_id("REG1"),
        )

    def test_builds_deterministic_official_sample(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "source.xlsx"
            write_source_workbook(path)
            records, manifest = build_sample(path, 2)
            self.assertEqual([record["canonicalName"] for record in records], ["乙医院", "甲医院"])
            self.assertEqual(manifest["eligibleRecords"], 2)
            self.assertTrue(manifest["allHaveOfficialFieldEvidence"])
            self.assertTrue(all(record["provenance"]["sources"] for record in records))


if __name__ == "__main__":
    unittest.main()
