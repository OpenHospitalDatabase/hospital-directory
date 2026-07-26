#!/usr/bin/env python3
import argparse
import json
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.comments import Comment


PROJECT_ROOT = Path(__file__).resolve().parents[2]
WORKBOOK = PROJECT_ROOT / "data" / "curated" / "2026 全国三甲医院清单-最终清洗版.xlsx"
JSONL = PROJECT_ROOT / "data" / "raw" / "beijing_wjw_hospital_details.jsonl"
SHEET = "最终清洗名单"
FIELD_MAP = {
    "登记号": "登记号",
    "审批机构": "审批机关",
    "详细地址": "地址",
    "诊疗科目": "诊疗科目",
}
ERROR_VALUES = {"#REF!", "#DIV/0!", "#VALUE!", "#N/A", "#NAME?"}


def load_records(path):
    records = {}
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        record = json.loads(line)
        name = record["standard_name"]
        if name in records:
            raise ValueError(f"JSONL标准名称重复: {name}")
        records[name] = record
    return records


def source_comment(record):
    details = record["details"]
    return Comment(
        "\n".join(
            [
                "Source: 北京市卫生健康委员会医疗机构查询",
                f"网站机构名称: {record['selected_result']['institution_name']}",
                f"数据截止: {details.get('data_cutoff', '')}",
                f"抓取时间: {record.get('fetched_at', '')}",
                f"详情: {details.get('detail_url', '')}",
            ]
        ),
        "Codex",
    )


def merge_aliases(value, previous_name, official_name):
    aliases = []
    for alias in str(value or "").replace(";", "；").split("；"):
        alias = alias.strip()
        if alias and alias != official_name and alias not in aliases:
            aliases.append(alias)
    if previous_name != official_name and previous_name not in aliases:
        aliases.append(previous_name)
    return "；".join(aliases) or None


def match_rows(ws, indexes, records):
    rows_by_name = {}
    for row in range(2, ws.max_row + 1):
        name = ws.cell(row, indexes["标准名称"]).value
        if name in rows_by_name:
            raise ValueError(f"Excel标准名称重复: {name}")
        rows_by_name[name] = row

    matched = {}
    used_rows = set()
    for name, record in records.items():
        candidates = [name]
        if record["status"] == "found":
            candidates.append(record["selected_result"]["institution_name"])
        rows = {rows_by_name[candidate] for candidate in candidates if candidate in rows_by_name}
        if not rows:
            raise ValueError(f"Excel缺少JSONL机构: {name}")
        if len(rows) != 1:
            raise ValueError(f"Excel同时存在原名称和网站名称: {candidates}")
        row = rows.pop()
        if row in used_rows:
            raise ValueError(f"多条JSONL记录匹配到同一Excel行: {name}")
        matched[name] = row
        used_rows.add(row)
    return matched


def apply(source, jsonl, output):
    records = load_records(jsonl)
    if len(records) != 76:
        raise ValueError(f"JSONL应包含76家北京医院，实际{len(records)}家")
    wb = load_workbook(source, data_only=False)
    if wb.sheetnames != [SHEET]:
        raise ValueError("输入工作簿必须仅包含最终清洗名单")
    ws = wb[SHEET]
    headers = [cell.value for cell in ws[1]]
    indexes = {header: headers.index(header) + 1 for header in headers}
    matched_rows = match_rows(ws, indexes, records)

    updated = 0
    renamed = 0
    for name, record in records.items():
        if record["status"] != "found":
            continue
        if record["selected_result"]["level"] != "三级":
            raise ValueError(f"{name}选中结果级别异常")
        fields = record["details"]["fields"]
        if fields.get("级别") != "三级":
            raise ValueError(f"{name}详情级别异常")
        comment = source_comment(record)
        row = matched_rows[name]
        official_name = record["selected_result"]["institution_name"]
        name_cell = ws.cell(row, indexes["标准名称"])
        alias_cell = ws.cell(row, indexes["别名或旧称"])
        existing_name = name_cell.value
        if existing_name != official_name:
            renamed += 1
        name_cell.value = official_name
        alias_cell.value = merge_aliases(alias_cell.value, name, official_name)
        for target, source_field in FIELD_MAP.items():
            value = fields.get(source_field, "")
            if not value:
                raise ValueError(f"{name}缺少{source_field}")
            cell = ws.cell(row, indexes[target])
            cell.value = value
            cell.comment = Comment(comment.text, comment.author)
        updated += 1

    output.parent.mkdir(parents=True, exist_ok=True)
    in_place = source.resolve() == output.resolve()
    saved_output = output.with_name(f".{output.stem}.tmp{output.suffix}") if in_place else output
    wb.save(saved_output)
    result = validate(source, jsonl, saved_output, updated, renamed)
    if in_place:
        saved_output.replace(output)
    return result


def validate(source, jsonl, output, expected_updated, expected_renamed):
    records = load_records(jsonl)
    before = load_workbook(source, read_only=True, data_only=False)[SHEET]
    after_wb = load_workbook(output, read_only=True, data_only=False)
    if after_wb.sheetnames != [SHEET]:
        raise AssertionError("输出工作簿Sheet数异常")
    after = after_wb[SHEET]
    before_headers = [cell.value for cell in before[1]]
    after_headers = [cell.value for cell in after[1]]
    if before_headers != after_headers or before.max_row != after.max_row:
        raise AssertionError("输出工作簿表头或行数发生变化")
    indexes = {header: after_headers.index(header) for header in after_headers}
    records_by_official = {
        record["selected_result"]["institution_name"]: record
        for record in records.values()
        if record["status"] == "found"
    }
    mutable = set(FIELD_MAP) | {"标准名称", "别名或旧称"}
    updated = 0
    renamed = 0
    formulas = 0
    errors = []
    names = set()

    for before_row, after_row in zip(
        before.iter_rows(min_row=2, values_only=True),
        after.iter_rows(min_row=2, values_only=True),
    ):
        before_name = before_row[indexes["标准名称"]]
        name = after_row[indexes["标准名称"]]
        if name in names:
            raise AssertionError(f"标准名称重复: {name}")
        names.add(name)
        record = records.get(before_name) or records_by_official.get(before_name)
        found = record and record["status"] == "found"
        for header, index in indexes.items():
            if header not in mutable and before_row[index] != after_row[index]:
                raise AssertionError(f"{name}的{header}被意外修改")
            if not found:
                expected = before_row[index]
            elif header == "标准名称":
                expected = record["selected_result"]["institution_name"]
            elif header == "别名或旧称":
                expected = merge_aliases(
                    before_row[index],
                    record["standard_name"],
                    record["selected_result"]["institution_name"],
                )
            elif header in FIELD_MAP:
                expected = record["details"]["fields"][FIELD_MAP[header]]
            else:
                expected = before_row[index]
            if after_row[index] != expected:
                raise AssertionError(f"{name}的{header}回填错误")
        if found:
            updated += 1
            if before_name != name:
                renamed += 1
        for value in after_row:
            if isinstance(value, str) and value.startswith("="):
                formulas += 1
            if value in ERROR_VALUES:
                errors.append((name, value))

    if len(names) != after.max_row - 1:
        raise AssertionError("标准名称重复")
    if updated != expected_updated:
        raise AssertionError("回填行数异常")
    if renamed != expected_renamed:
        raise AssertionError("名称校准行数异常")
    if errors:
        raise AssertionError(errors[:10])
    return {
        "rows": after.max_row - 1,
        "beijing_records": len(records),
        "updated": updated,
        "renamed": renamed,
        "not_found": sum(record["status"] == "not_found" for record in records.values()),
        "formulas": formulas,
        "errors": len(errors),
    }


def main():
    parser = argparse.ArgumentParser(description="将北京市卫健委三级医疗机构详情回填到最终清洗表")
    parser.add_argument("source", nargs="?", default=WORKBOOK)
    parser.add_argument("--jsonl", default=JSONL)
    parser.add_argument("-o", "--output", default=WORKBOOK)
    args = parser.parse_args()
    print(apply(Path(args.source), Path(args.jsonl), Path(args.output)))


if __name__ == "__main__":
    main()
