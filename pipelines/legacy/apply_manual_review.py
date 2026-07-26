#!/usr/bin/env python3
import argparse
import re
from pathlib import Path

import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

import standardize_hospital_names as std


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_WORKBOOK = PROJECT_ROOT / "data" / "working" / "2026 全国三甲医院清单-医院名称标准化去重版.xlsx"
REQUIRED_SHEETS = {
    "标准化医院名单",
    "院区明细",
    "合并对比",
    "待人工复核",
    "处理说明",
}
SPLIT_OPINIONS = {
    "这是两个医院，需要拆分",
    "拆分为俩医院",
    "三个医院，需要拆分",
}
ERROR_VALUES = {"#REF!", "#DIV/0!", "#VALUE!", "#N/A", "#NAME?"}


def clean(value):
    if value is None or pd.isna(value):
        return ""
    return str(value).strip()


def split_names(value):
    return [part.strip() for part in re.split(r"[\n；]+", clean(value)) if part.strip()]


def add_mapping(mapping, source, target):
    source = clean(source)
    target = clean(target)
    if not source or not target or source == target:
        return
    current = mapping.get(source)
    if current and current != target:
        raise ValueError(f"复核意见冲突: {source} -> {current} / {target}")
    mapping[source] = target


def pair_targets(opinion, involved):
    if opinion.startswith("拆分俩医院，分别是"):
        targets = split_names(opinion.split("分别是", 1)[1])
    elif opinion.startswith("拆分成两个"):
        targets = split_names(opinion.removeprefix("拆分成两个"))
    elif "；第三医院改为" in opinion:
        first, second = opinion.split("；第三医院改为", 1)
        targets = [first, second]
    else:
        return None
    if len(targets) != len(involved):
        raise ValueError(f"拆分意见无法逐项匹配: {involved} -> {targets}")
    return targets


def parse_review(review):
    mapping = {}
    deletions = set()
    decisions = []
    previous = ""

    for row_number, row in review.iterrows():
        involved = split_names(row["涉及名称"])
        opinion = clean(row["处理意见"])
        if not opinion:
            raise ValueError(f"待人工复核第 {row_number + 2} 行缺少处理意见")
        effective = previous if opinion == "同上" else opinion
        if opinion != "同上":
            previous = opinion

        if effective == "删除":
            deletions.update(involved)
            decisions.append(("删除", involved, []))
            continue
        if effective in SPLIT_OPINIONS:
            decisions.append(("保留独立主体", involved, involved))
            continue

        targets = pair_targets(effective, involved)
        if targets:
            for source, target in zip(involved, targets):
                add_mapping(mapping, source, target)
            decisions.append(("分别标准化", involved, targets))
            continue

        target = re.split(r"[（(]", effective, maxsplit=1)[0].strip()
        for source in involved:
            add_mapping(mapping, source, target)
        decisions.append(("合并或确认", involved, [target]))

    return mapping, deletions, decisions


def resolve_mapping(mapping):
    resolved = {}
    for source in mapping:
        target = mapping[source]
        path = {source}
        while target in mapping:
            if target in path:
                raise ValueError(f"复核名称映射存在循环: {source}")
            path.add(target)
            target = mapping[target]
        resolved[source] = target
    return resolved


def apply_review(detail, mapping, deletions):
    result = detail.copy()
    result = result.where(result.notna(), "")
    if "人工复核前标准名称" not in result.columns:
        result.insert(
            result.columns.get_loc("原subject_key") + 1,
            "人工复核前标准名称",
            result["医院标准名称"],
        )

    delete_mask = result["原始医院名称"].isin(deletions)
    missing = deletions.difference(set(result.loc[delete_mask, "原始医院名称"]))
    if missing:
        delete_mask |= result["医院标准名称"].isin(missing)
    result = result.loc[~delete_mask].copy()

    def reviewed_name(row):
        raw = clean(row["原始医院名称"])
        canonical = clean(row["医院标准名称"])
        return mapping.get(raw, mapping.get(canonical, canonical))

    old_names = result["医院标准名称"].copy()
    result["医院标准名称"] = result.apply(reviewed_name, axis=1)
    changed = old_names.ne(result["医院标准名称"])
    for idx in result.index[changed]:
        rules = split_names(result.at[idx, "处理规则"])
        if "人工复核" not in rules:
            rules.append("人工复核")
        result.at[idx, "处理规则"] = "；".join(rules)
    return result.reset_index(drop=True), int(delete_mask.sum()), int(changed.sum())


def aliases_for_group(group, canonical):
    aliases = []
    for column in (
        "原始医院名称",
        "原subject_key",
        "人工复核前标准名称",
        "old_candidate_name",
    ):
        for value in group[column]:
            for name in re.split(r"[\n；;]+", clean(value)):
                name = name.strip()
                if name and name != canonical and name not in aliases:
                    aliases.append(name)
    return "；".join(aliases)


def add_aliases(main, detail):
    aliases = {
        canonical: aliases_for_group(group, canonical)
        for canonical, group in detail.groupby("医院标准名称", sort=False)
    }
    result = main.copy()
    result.insert(
        result.columns.get_loc("subject_key") + 1,
        "别名",
        result["candidate_name"].map(aliases).fillna(""),
    )
    return result


def add_subject_urls(detail, main):
    result = detail.copy()
    url_map = dict(zip(main["candidate_name"], main["official_url"]))
    result["主体官网"] = result["医院标准名称"].map(url_map).fillna("")
    columns = [
        "源数据行",
        "医院标准名称",
        "院区/分院信息",
        "原始医院名称",
        "原subject_key",
        "人工复核前标准名称",
        "处理规则",
        "登记号",
        "审批机关",
        "原始province",
        "province",
        "省份补齐依据",
        "city",
        "district",
        "地址",
        "grade",
        "old_candidate_name",
        "诊疗科目",
        "主体官网",
        "原始官网",
    ]
    return result[columns].sort_values(
        ["医院标准名称", "院区/分院信息", "源数据行"], kind="stable"
    ).reset_index(drop=True)


def label_review(review, decisions, mapping):
    result = review.copy()
    result = result.where(result.notna(), "")
    result = result.drop(columns=["处理状态", "处理结果"], errors="ignore")
    statuses = []
    outcomes = []
    for kind, involved, targets in decisions:
        statuses.append("已处理")
        if kind == "删除":
            outcomes.append("已删除：" + "；".join(involved))
        elif kind == "保留独立主体":
            outcomes.append(f"保留为 {len(involved)} 个独立医院主体")
        elif kind == "分别标准化":
            final_targets = [mapping.get(target, target) for target in targets]
            outcomes.append("分别标准化为：" + "；".join(final_targets))
        else:
            target = mapping.get(targets[0], targets[0])
            if len(involved) == 1 and involved[0] == target:
                outcomes.append("已确认标准名称：" + target)
            else:
                outcomes.append("已合并/标准化为：" + target)
    opinion = result.pop("处理意见")
    result["处理状态"] = statuses
    result["处理结果"] = outcomes
    result["处理意见"] = opinion
    return result


def overview(source_name, source_rows, main, detail, comparison, review, deleted, changed):
    return [
        ("原始源文件", source_name),
        ("原始源记录数", source_rows),
        ("人工复核后院区明细数", len(detail)),
        ("人工复核删除记录数", deleted),
        ("人工复核调整名称记录数", changed),
        ("标准化医院主体数", len(main)),
        ("减少的重复主体记录", len(detail) - len(main)),
        ("发生合并的主体组数", int((main["合并记录数"] > 1).sum())),
        ("别名非空主体数", int(main["别名"].ne("").sum())),
        ("合并/改名对比组数", len(comparison)),
        ("人工复核意见数", len(review)),
        ("待处理人工复核项", int(review["处理状态"].ne("已处理").sum())),
        ("处理原则", "人工意见指定标准名称和主体归并；明确拆分的医院保留独立主体；删除意见移除对应明细"),
        ("别名字段口径", "汇总原始医院名称、原subject_key、人工复核前标准名称和old_candidate_name，排除最终标准名称并去重"),
        ("可追溯性", "院区明细保留源数据行、原始名称、原subject_key、人工复核前标准名称和原始官网"),
    ]


def write_workbook(output, source_name, source_rows, main, detail, comparison, review, deleted, changed):
    wb = Workbook()
    wb.remove(wb.active)
    wb.properties.title = "全国三甲医院名称标准化与人工复核"
    wb.properties.subject = "医院主体去重、院区信息拆分、别名保留和人工复核"
    wb.properties.creator = "Codex"

    sheets = [
        ("标准化医院名单", main, "FFD9EAF7", "FF5B9BD5"),
        ("院区明细", detail, "FFE2F0D9", "FF70AD47"),
        ("合并对比", comparison, "FFFFE699", "FFFFC000"),
        ("待人工复核", review, "FFF4CCCC", "FFC00000"),
    ]
    for title, frame, fill, tab in sheets:
        ws = wb.create_sheet(title)
        ws.sheet_properties.tabColor = tab
        std.write_frame(ws, frame, fill)

    ws = wb.create_sheet("处理说明")
    ws.sheet_properties.tabColor = "FF808080"
    ws.append(["项目", "内容"])
    for key, value in overview(
        source_name, source_rows, main, detail, comparison, review, deleted, changed
    ):
        ws.append([key, value])
    fill = PatternFill("solid", fgColor="FFD9EAD3")
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.fill = fill
        cell.alignment = Alignment(horizontal="center")
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["B"].width = 100
    ws.freeze_panes = "A2"
    output.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output)


def validate(output, expected_review_rows):
    wb = load_workbook(output, read_only=True, data_only=False)
    if not REQUIRED_SHEETS.issubset(wb.sheetnames):
        raise AssertionError("工作簿缺少必需工作表")

    main = wb["标准化医院名单"]
    detail = wb["院区明细"]
    review = wb["待人工复核"]
    main_headers = [cell.value for cell in main[1]]
    detail_headers = [cell.value for cell in detail[1]]
    review_headers = [cell.value for cell in review[1]]
    if "别名" not in main_headers or "人工复核前标准名称" not in detail_headers:
        raise AssertionError("缺少别名或人工复核追溯字段")
    if review.max_row - 1 != expected_review_rows:
        raise AssertionError("人工复核记录数发生变化")
    if review_headers[-1] != "处理意见":
        raise AssertionError("处理意见必须保持为复核表最后一列")
    status_idx = review_headers.index("处理状态")
    pending = [
        row[0].row
        for row in review.iter_rows(min_row=2)
        if clean(row[status_idx].value) != "已处理"
    ]
    if pending:
        raise AssertionError(f"存在未处理的人工复核行: {pending[:10]}")

    name_idx = main_headers.index("candidate_name")
    alias_idx = main_headers.index("别名")
    names = []
    for row in main.iter_rows(min_row=2, values_only=True):
        name = clean(row[name_idx])
        names.append(name)
        aliases = split_names(row[alias_idx])
        if name in aliases or len(aliases) != len(set(aliases)):
            raise AssertionError(f"别名字段异常: {name}")
    if len(names) != len(set(names)):
        raise AssertionError("标准化医院名称重复")

    for ws, headers in ((main, main_headers), (detail, detail_headers)):
        province_idx = headers.index("province")
        blanks = [row[0].row for row in ws.iter_rows(min_row=2) if not clean(row[province_idx].value)]
        if blanks:
            raise AssertionError(f"{ws.title}存在省份空白行: {blanks[:10]}")

    errors = []
    formulas = 0
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                value = cell.value
                if isinstance(value, str) and value.startswith("="):
                    formulas += 1
                if value in ERROR_VALUES:
                    errors.append(f"{ws.title}!{cell.coordinate}:{value}")
    if errors:
        raise AssertionError(errors)
    return {
        "main_rows": main.max_row - 1,
        "detail_rows": detail.max_row - 1,
        "review_rows": review.max_row - 1,
        "aliases": sum(
            1 for row in main.iter_rows(min_row=2, values_only=True) if clean(row[alias_idx])
        ),
        "formulas": formulas,
        "errors": len(errors),
    }


def run(source, output):
    wb = load_workbook(source, read_only=True, data_only=False)
    if not REQUIRED_SHEETS.issubset(wb.sheetnames):
        raise ValueError("输入工作簿缺少必需工作表")
    notes = {
        clean(row[0].value): row[1].value
        for row in wb["处理说明"].iter_rows(min_row=2)
        if clean(row[0].value)
    }
    source_name = clean(notes.get("原始源文件") or notes.get("源文件")) or source.name
    source_rows = int(
        notes.get("原始源记录数")
        or notes.get("源记录数")
        or wb["院区明细"].max_row - 1
    )
    wb.close()

    detail = pd.read_excel(source, sheet_name="院区明细", dtype=object)
    review = pd.read_excel(source, sheet_name="待人工复核", dtype=object)
    detail = detail.where(detail.notna(), "")
    review = review.where(review.notna(), "")
    mapping, deletions, decisions = parse_review(review)
    mapping = resolve_mapping(mapping)
    detail, _, _ = apply_review(detail, mapping, deletions)
    deleted = source_rows - len(detail)
    changed = int(
        detail["医院标准名称"].ne(detail["人工复核前标准名称"]).sum()
    )
    source_order = detail.sort_values("源数据行", kind="stable").reset_index(drop=True)
    main = add_aliases(std.build_main(source_order), source_order)
    comparison = std.build_comparison(source_order)
    detail = add_subject_urls(source_order, main)
    review = label_review(review, decisions, mapping)
    write_workbook(
        output,
        source_name,
        source_rows,
        main,
        detail,
        comparison,
        review,
        deleted,
        changed,
    )
    result = validate(output, len(review))
    result.update({"deleted": deleted, "renamed_detail_rows": changed})
    return result


def main():
    parser = argparse.ArgumentParser(description="应用人工复核意见并更新医院标准化清单")
    parser.add_argument("source", nargs="?", default=DEFAULT_WORKBOOK)
    parser.add_argument("-o", "--output")
    args = parser.parse_args()
    source = Path(args.source)
    output = Path(args.output) if args.output else source
    print(run(source, output))


if __name__ == "__main__":
    main()
