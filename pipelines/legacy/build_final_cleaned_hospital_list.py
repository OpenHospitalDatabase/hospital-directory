#!/usr/bin/env python3
import argparse
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SOURCE = PROJECT_ROOT / "data" / "working" / "2026 全国三甲医院清单-医院名称标准化去重版.xlsx"
OUTPUT = PROJECT_ROOT / "data" / "curated" / "2026 全国三甲医院清单-最终清洗版.xlsx"
SHEET = "最终清洗名单"
HEADERS = [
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
]
SOURCE_COLUMNS = {
    "标准名称": "candidate_name",
    "别名或旧称": "别名",
    "院区分院信息": "院区/分院信息",
    "省份": "province",
    "城市": "city",
    "区县": "district",
    "官网": "official_url",
}
BLANK_COLUMNS = {"登记号", "审批机构", "详细地址", "诊疗科目"}
ERROR_VALUES = {"#REF!", "#DIV/0!", "#VALUE!", "#N/A", "#NAME?"}


def build(source, output):
    src_wb = load_workbook(source, read_only=True, data_only=False)
    src = src_wb["标准化医院名单"]
    src_headers = [cell.value for cell in src[1]]
    missing = set(SOURCE_COLUMNS.values()).difference(src_headers)
    if missing:
        raise ValueError(f"源工作表缺少字段: {', '.join(sorted(missing))}")
    indexes = {name: src_headers.index(name) for name in SOURCE_COLUMNS.values()}

    wb = Workbook()
    ws = wb.active
    ws.title = SHEET
    ws.sheet_properties.tabColor = "FF5B9BD5"
    wb.properties.title = "2026 全国三甲医院最终清洗名单"
    wb.properties.subject = "医院标准名称、别名、院区和基础地理信息"
    wb.properties.creator = "Codex"
    ws.append(HEADERS)

    for source_row in src.iter_rows(min_row=2, values_only=True):
        values = []
        for header in HEADERS:
            if header in BLANK_COLUMNS:
                values.append(None)
            else:
                values.append(source_row[indexes[SOURCE_COLUMNS[header]]])
        ws.append(values)

    header_fill = PatternFill("solid", fgColor="FFD9EAF7")
    header_border = Border(bottom=Side(style="thin", color="FF9EADBA"))
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FF1F2937")
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = header_border
    ws.row_dimensions[1].height = 30
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        url = row[10]
        if isinstance(url.value, str) and url.value.startswith(("http://", "https://")):
            url.hyperlink = url.value
            url.font = Font(color="FF0563C1", underline="single")

    widths = [18, 24, 38, 50, 34, 18, 18, 18, 38, 38, 40]
    for index, width in enumerate(widths, 1):
        ws.column_dimensions[ws.cell(1, index).column_letter].width = width

    output.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output)
    src_wb.close()
    return validate(source, output)


def validate(source, output):
    src_wb = load_workbook(source, read_only=True, data_only=False)
    src = src_wb["标准化医院名单"]
    src_headers = [cell.value for cell in src[1]]
    out_wb = load_workbook(output, read_only=True, data_only=False)
    if out_wb.sheetnames != [SHEET]:
        raise AssertionError(f"工作簿应仅包含 {SHEET}")
    ws = out_wb[SHEET]
    headers = [cell.value for cell in ws[1]]
    if headers != HEADERS:
        raise AssertionError(f"表头不匹配: {headers}")
    if ws.max_row != src.max_row:
        raise AssertionError("最终清单行数与标准化主清单不一致")

    src_indexes = {name: src_headers.index(name) for name in SOURCE_COLUMNS.values()}
    names = []
    formulas = 0
    errors = []
    copied = 0
    blanks = 0
    for src_row, out_row in zip(
        src.iter_rows(min_row=2, values_only=True),
        ws.iter_rows(min_row=2, values_only=True),
    ):
        record = dict(zip(HEADERS, out_row))
        name = record["标准名称"]
        if not name:
            raise AssertionError("存在标准名称空白行")
        names.append(name)
        for header in BLANK_COLUMNS:
            if record[header] not in (None, ""):
                raise AssertionError(f"{header}存在非空值")
            blanks += 1
        for header, source_header in SOURCE_COLUMNS.items():
            if record[header] != src_row[src_indexes[source_header]]:
                raise AssertionError(f"{name}的{header}未按源数据映射")
            copied += 1
        for value in out_row:
            if isinstance(value, str) and value.startswith("="):
                formulas += 1
            if value in ERROR_VALUES:
                errors.append(value)

    if len(names) != len(set(names)):
        raise AssertionError("标准名称重复")
    if errors:
        raise AssertionError(f"Excel错误值: {errors[:10]}")
    return {
        "rows": len(names),
        "sheets": len(out_wb.sheetnames),
        "blank_cells": blanks,
        "copied_cells": copied,
        "formulas": formulas,
        "errors": len(errors),
    }


def main():
    parser = argparse.ArgumentParser(description="生成单Sheet全国三甲医院最终清洗文件")
    parser.add_argument("source", nargs="?", default=SOURCE)
    parser.add_argument("-o", "--output", default=OUTPUT)
    args = parser.parse_args()
    print(build(Path(args.source), Path(args.output)))


if __name__ == "__main__":
    main()
