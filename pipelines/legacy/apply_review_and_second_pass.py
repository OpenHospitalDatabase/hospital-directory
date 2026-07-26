#!/usr/bin/env python3
import argparse
import json
import os
import re
import zipfile
from collections import Counter, defaultdict
from copy import copy
from difflib import SequenceMatcher
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

import clean_99yyk_hospitals as base


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = PROJECT_ROOT / "data" / "working" / "99医院库-全国三甲医院清单-清洗去重待审核.xlsx"
DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "working" / "99医院库-全国三甲医院清单-人工复核后二次清洗待审核.xlsx"
REVIEW_SHEET = "清洗去重-待审核"
OUTPUT_SHEET = "二次清洗-待审核"
SECOND_COLUMNS = ["二次清洗改动", "二次处理建议", "二次复核意见"]
ERROR_VALUES = {"#REF!", "#DIV/0!", "#VALUE!", "#N/A", "#NAME?"}
ORDINAL_RE = re.compile(r"第[一二三四五六七八九十零〇0-9]+|[一二三四五六七八九]院|湘雅[一二三]")
SPECIALTIES = {
    "口腔",
    "肿瘤",
    "儿童",
    "妇幼",
    "胸科",
    "脑科",
    "眼科",
    "骨科",
    "精神",
    "传染",
    "康复",
    "结核",
    "皮肤",
    "职业病",
}


def text(value):
    return base.text(value)


def raw_text(value):
    if value is None:
        return ""
    return str(value).strip()


def norm(value):
    return base.norm(value)


def unique(values):
    return base.unique(values)


def split_values(value):
    return unique(part for part in re.split(r"[\n；;、，,/|]+", text(value)) if part)


def split_aliases(value):
    return [part for part in split_values(value) if base.is_name_like(part)]


def split_lines(value):
    if value is None:
        return []
    return [part.strip() for part in str(value).split("\n") if part.strip()]


def aggregate(values, separator="；", limit=32760):
    result = separator.join(unique(values))
    if len(result) <= limit:
        return result
    return result[: limit - 12] + "…（已截断）"


def variant_key(value):
    value = norm(value)
    value = value.replace("中西医院结合医院", "中西医结合医院")
    value = value.replace("中医医院", "中医院")
    value = re.sub(r"市(?=[^市]{0,24}(?:医院|保健院|医疗中心|医学中心|中心)$)", "", value)
    value = re.sub(
        r"第([一二三四五六七八九十零〇0-9]+)附属医院",
        r"附属第\1医院",
        value,
    )
    return value


def soft_key(value):
    value = variant_key(value)
    value = re.sub(r"附属", "", value)
    value = re.sub(r"自治区|特别行政区|[省市区](?=[\u4e00-\u9fff]{2,})", "", value)
    value = value.replace("病医院", "病院").replace("医院院", "医院")
    value = re.sub(r"第(?=[一二三四五六七八九零〇0-9]{2,}医院)", "", value)
    value = re.sub(r"中心医院$", "中心", value)
    return value


def same_area(left, right):
    if norm(left["省份"]) != norm(right["省份"]):
        return False
    left_city = norm(left["城市"])
    right_city = norm(right["城市"])
    return bool(left_city and right_city and left_city == right_city)


def address_keys(row):
    return base.address_keys(row)


def addresses_match(left, right):
    return bool(left["_address_keys"] & right["_address_keys"])


def hard_conflict(left, right):
    if ("中心医院" in left and ("中医院" in right or "中医医院" in right)) or (
        "中心医院" in right and ("中医院" in left or "中医医院" in left)
    ):
        return "中心医院/中医院要素不同"
    left_ord = set(ORDINAL_RE.findall(left))
    right_ord = set(ORDINAL_RE.findall(right))
    if left_ord and right_ord and left_ord != right_ord:
        return "序号要素不同"
    left_specs = {value for value in SPECIALTIES if value in left}
    right_specs = {value for value in SPECIALTIES if value in right}
    if left_specs and right_specs and left_specs != right_specs:
        return "专科要素不同"
    if ("县" in left and "市" in right) or ("县" in right and "市" in left):
        return "市/县行政层级不同"
    return ""


class DSU:
    def __init__(self, size):
        self.parent = list(range(size))
        self.rank = [0] * size

    def find(self, value):
        if self.parent[value] != value:
            self.parent[value] = self.find(self.parent[value])
        return self.parent[value]

    def union(self, left, right):
        left = self.find(left)
        right = self.find(right)
        if left == right:
            return False
        if self.rank[left] < self.rank[right]:
            left, right = right, left
        self.parent[right] = left
        if self.rank[left] == self.rank[right]:
            self.rank[left] += 1
        return True


def load_review_rows(ws):
    headers = [text(cell.value) for cell in ws[1]]
    if headers[-1] not in ("复核意见", "处理意见"):
        raise ValueError("审核表最后一列必须是复核意见或处理意见")
    opinion_header = headers[-1]
    rows = []
    deleted = []
    stats = Counter()
    for excel_row in range(2, ws.max_row + 1):
        data = {header: raw_text(ws.cell(excel_row, col + 1).value) for col, header in enumerate(headers)}
        opinion = text(data[opinion_header])
        data[opinion_header] = opinion
        data["名称"] = text(data["名称"])
        if opinion == "删除":
            deleted.extend(split_lines(data["医院ID"]))
            stats["人工删除"] += 1
            continue
        original_name = data["名称"]
        duplicate_match = re.search(r"与\s*(\d+)\s*重复", opinion)
        manual_rename = bool(opinion and not duplicate_match)
        if manual_rename:
            data["名称"] = opinion
            stats["人工改名"] += 1
        row = {
            "data": data,
            "excel_row": excel_row,
            "original_name": original_name,
            "manual_rename": manual_rename,
            "duplicate_target": int(duplicate_match.group(1)) if duplicate_match else None,
            "manual_keep": False,
            "_address_keys": address_keys(data),
        }
        rows.append(row)
    return headers, opinion_header, rows, deleted, stats


def connect_rows(rows):
    dsu = DSU(len(rows))
    edges = []
    uncertain_aliases = []
    excel_index = {row["excel_row"]: idx for idx, row in enumerate(rows)}

    def connect(left, right, rule):
        if dsu.union(left, right):
            edges.append((left, right, rule))

    for idx, row in enumerate(rows):
        target_row = row["duplicate_target"]
        if target_row is None:
            continue
        if target_row not in excel_index:
            raise ValueError(f"复核意见引用的第 {target_row} 行不存在或已删除")
        target = excel_index[target_row]
        rows[target]["manual_keep"] = True
        connect(target, idx, "人工意见指定合并")

    groups = defaultdict(list)
    for idx, row in enumerate(rows):
        province = norm(row["data"]["省份"])
        city = norm(row["data"]["城市"])
        if province and city:
            groups[(province, city, variant_key(row["data"]["名称"]))].append(idx)
    for group in groups.values():
        for idx in group[1:]:
            connect(group[0], idx, "同城名称规则等价")

    name_index = defaultdict(list)
    alias_sets = []
    for idx, row in enumerate(rows):
        province = norm(row["data"]["省份"])
        name_index[(province, variant_key(row["data"]["名称"]))].append(idx)
        alias_sets.append({variant_key(value) for value in split_aliases(row["data"]["别名"])} - {""})

    seen = set()
    for idx, row in enumerate(rows):
        province = norm(row["data"]["省份"])
        for alias_key in alias_sets[idx]:
            for other in name_index.get((province, alias_key), []):
                if idx == other:
                    continue
                pair = tuple(sorted((idx, other)))
                if pair in seen:
                    continue
                seen.add(pair)
                reciprocal = variant_key(row["data"]["名称"]) in alias_sets[other]
                same_address = addresses_match(row, rows[other])
                if reciprocal:
                    connect(idx, other, "名称与别名互指")
                elif same_address:
                    connect(idx, other, "名称/别名对应+同址")
                elif same_area(row["data"], rows[other]["data"]):
                    uncertain_aliases.append((idx, other, "单向别名+同城"))

    shared_alias_index = defaultdict(list)
    for idx, aliases in enumerate(alias_sets):
        province = norm(rows[idx]["data"]["省份"])
        for alias_key in aliases:
            if len(alias_key) >= 5:
                shared_alias_index[(province, alias_key)].append(idx)
    seen.clear()
    for group in shared_alias_index.values():
        for pos, left in enumerate(group):
            for right in group[pos + 1:]:
                pair = tuple(sorted((left, right)))
                if pair in seen:
                    continue
                seen.add(pair)
                if addresses_match(rows[left], rows[right]):
                    connect(left, right, "共享别名+同址")
    return dsu, edges, uncertain_aliases


def score_name(name, component, rows):
    score = len(norm(name))
    score += 28 if "中医医院" in name else 0
    score += 10 if "大学附属" in name else 0
    score += 8 if "中国人民解放军" in name or "联勤保障部队" in name else 0
    for idx in component:
        row = rows[idx]
        province = re.sub(r"自治区|特别行政区|[省市]$", "", row["data"]["省份"])
        city = re.sub(r"[市县]$", "", row["data"]["城市"])
        score += 5 if province and province in name else 0
        score += 7 if city and city in name else 0
    score -= 30 if "医院网" in name or "康复网" in name else 0
    return score


def choose_canonical(component, rows):
    renamed = unique(rows[idx]["data"]["名称"] for idx in component if rows[idx]["manual_rename"])
    if len(renamed) > 1:
        raise ValueError("同一合并组存在多个人工标准名：" + "；".join(renamed))
    if renamed:
        return renamed[0]
    manual_targets = [rows[idx]["data"]["名称"] for idx in component if rows[idx]["manual_keep"]]
    if manual_targets:
        return manual_targets[0]
    names = unique(rows[idx]["data"]["名称"] for idx in component)
    return max(names, key=lambda name: (score_name(name, component, rows), len(norm(name)), name))


def representative(component, canonical, rows):
    canonical_key = norm(canonical)
    scored = []
    for idx in component:
        row = rows[idx]
        data = row["data"]
        score = 200 if row["manual_keep"] else 0
        score += 180 if row["manual_rename"] else 0
        score += 100 if norm(data["名称"]) == canonical_key else 0
        score += sum(bool(data[column]) for column in ("地址", "电话", "简介", "区县")) * 3
        score += min(len(data["简介"]), 5000) / 5000
        scored.append((score, -row["excel_row"], idx))
    return max(scored)[2]


def component_edges(component, edges):
    members = set(component)
    return unique(rule for left, right, rule in edges if left in members and right in members)


def component_has_address_overlap(component, rows):
    for pos, left in enumerate(component):
        for right in component[pos + 1:]:
            if addresses_match(rows[left], rows[right]):
                return True
    return False


def build_items(rows, dsu, edges, headers, opinion_header):
    groups = defaultdict(list)
    for idx in range(len(rows)):
        groups[dsu.find(idx)].append(idx)
    items = []
    for component in sorted(groups.values(), key=lambda group: min(rows[idx]["excel_row"] for idx in group)):
        canonical = choose_canonical(component, rows)
        rep_idx = representative(component, canonical, rows)
        rep = rows[rep_idx]
        names = unique(rows[idx]["data"]["名称"] for idx in component)
        alias_values = []
        for idx in component:
            row = rows[idx]
            if norm(row["data"]["名称"]) != norm(canonical):
                alias_values.append(row["data"]["名称"])
            if row["manual_rename"] and norm(row["original_name"]) != norm(canonical):
                alias_values.append(row["original_name"])
            alias_values.extend(split_aliases(row["data"]["别名"]))
        aliases = aggregate(value for value in alias_values if norm(value) != norm(canonical))

        item = {header: rep["data"].get(header, "") for header in headers}
        item["名称"] = canonical
        item["别名"] = aliases
        for column in ("分院区", "省份", "城市", "区县", "等级", "类型", "性质", "区县来源", "抓取成功"):
            item[column] = aggregate(
                value
                for idx in component
                for value in split_values(rows[idx]["data"][column])
            )
        for column in ("地址", "电话", "官网", "医院ID", "详情页", "清洗改动（待审核）"):
            item[column] = aggregate(
                (
                    value
                    for idx in component
                    for value in split_lines(rows[idx]["data"][column])
                ),
                separator="\n",
            )
        item["简介"] = rep["data"]["简介"]
        item[opinion_header] = aggregate(rows[idx]["data"][opinion_header] for idx in component)

        rules = component_edges(component, edges)
        changes = []
        for idx in component:
            row = rows[idx]
            if row["manual_rename"]:
                changes.append(f"人工意见改名：{row['original_name']} → {row['data']['名称']}")
            if row["duplicate_target"] is not None:
                changes.append(f"人工意见指定合并：原审核表第{row['excel_row']}行 → 第{row['duplicate_target']}行")
        if len(component) > 1:
            changes.append(
                f"二次归并{len(component)}条（原审核表行：{','.join(str(rows[idx]['excel_row']) for idx in component)}）"
            )
        if len(names) > 1 or any(norm(name) != norm(canonical) for name in names):
            changes.append("标准名称：" + "、".join(names) + f" → {canonical}")
        if rules:
            changes.append("依据：" + "、".join(rules))
        item["二次清洗改动"] = "[已调整] " + "；".join(unique(changes)) if changes else "[无二次改动]"

        review_hints = []
        if len(component) > 1 and "同城名称规则等价" in rules and not component_has_address_overlap(component, rows):
            review_hints.append(
                "[自动归并待抽查] 名称规则等价且同城，地址未直接互证；需要拆分时请在二次复核意见填写“拆分”"
            )
        if len(component) > 1 and "名称与别名互指" in rules and not component_has_address_overlap(component, rows):
            review_hints.append("[自动归并待抽查] 名称与别名互指，各记录地址不同")
        item["二次处理建议"] = "\n".join(review_hints)
        item["二次复核意见"] = ""
        items.append({
            "data": item,
            "component": component,
            "rep_idx": rep_idx,
            "province_keys": {norm(rows[idx]["data"]["省份"]) for idx in component if norm(rows[idx]["data"]["省份"])},
            "city_keys": {norm(rows[idx]["data"]["城市"]) for idx in component if norm(rows[idx]["data"]["城市"])},
            "address_keys": set().union(*(rows[idx]["_address_keys"] for idx in component)),
        })
    return items


def add_candidates(items, rows, dsu, uncertain_aliases):
    pair_info = {}

    def add_pair(left, right, reason, priority, conflict=""):
        if left == right:
            return
        left, right = sorted((left, right))
        key = (left, right)
        info = pair_info.setdefault(key, {"reasons": set(), "priority": priority, "conflicts": set()})
        info["reasons"].add(reason)
        info["priority"] = min(info["priority"], priority)
        if conflict:
            info["conflicts"].add(conflict)

    root_to_item = {}
    for item_pos, item in enumerate(items):
        for idx in item["component"]:
            root_to_item[dsu.find(idx)] = item_pos
    for left, right, reason in uncertain_aliases:
        add_pair(root_to_item[dsu.find(left)], root_to_item[dsu.find(right)], reason, 1)

    address_index = defaultdict(list)
    for pos, item in enumerate(items):
        for province in item["province_keys"]:
            for address in item["address_keys"]:
                address_index[(province, address)].append(pos)
    seen = set()
    for group in address_index.values():
        for pos, left in enumerate(group):
            for right in group[pos + 1:]:
                pair = tuple(sorted((left, right)))
                if pair in seen:
                    continue
                seen.add(pair)
                left_name = items[left]["data"]["名称"]
                right_name = items[right]["data"]["名称"]
                left_key = variant_key(left_name)
                right_key = variant_key(right_name)
                similarity = SequenceMatcher(None, left_key, right_key).ratio()
                contains = left_key in right_key or right_key in left_key
                conflict = hard_conflict(left_name, right_name)
                if similarity >= 0.50 or (contains and min(len(left_key), len(right_key)) >= 5):
                    reason = f"同址+名称相似度{similarity:.3f}"
                    add_pair(left, right, reason, 0, conflict)

    city_index = defaultdict(list)
    for pos, item in enumerate(items):
        for province in item["province_keys"]:
            for city in item["city_keys"]:
                city_index[(province, city)].append(pos)
    seen.clear()
    for group in city_index.values():
        for pos, left in enumerate(group):
            for right in group[pos + 1:]:
                pair = tuple(sorted((left, right)))
                if pair in seen:
                    continue
                seen.add(pair)
                left_name = items[left]["data"]["名称"]
                right_name = items[right]["data"]["名称"]
                conflict = hard_conflict(left_name, right_name)
                if conflict:
                    continue
                left_key = variant_key(left_name)
                right_key = variant_key(right_name)
                contains = left_key in right_key or right_key in left_key
                if soft_key(left_name) == soft_key(right_name) and soft_key(left_name):
                    similarity = SequenceMatcher(None, left_key, right_key).ratio()
                    add_pair(left, right, f"同城软规则等价，名称相似度{similarity:.3f}", 1)
                elif contains and min(len(left_key), len(right_key)) >= 7:
                    similarity = SequenceMatcher(None, left_key, right_key).ratio()
                    add_pair(left, right, f"同城名称包含，名称相似度{similarity:.3f}", 2)

    ranked = sorted(
        pair_info.items(),
        key=lambda item: (
            item[1]["priority"],
            -SequenceMatcher(
                None,
                variant_key(items[item[0][0]]["data"]["名称"]),
                variant_key(items[item[0][1]]["data"]["名称"]),
            ).ratio(),
            item[0],
        ),
    )
    for number, ((left, right), info) in enumerate(ranked, 1):
        candidate_id = f"C{number:03d}"
        priority = {0: "高", 1: "中", 2: "低"}[info["priority"]]
        left_row = left + 2
        right_row = right + 2
        reasons = "、".join(sorted(info["reasons"]))
        conflict = "；需重点核对：" + "、".join(sorted(info["conflicts"])) if info["conflicts"] else ""
        left_message = (
            f"[{candidate_id}][{priority}] 疑似与第{right_row}行「{items[right]['data']['名称']}」重复；依据：{reasons}{conflict}"
        )
        right_message = (
            f"[{candidate_id}][{priority}] 疑似与第{left_row}行「{items[left]['data']['名称']}」重复；依据：{reasons}{conflict}"
        )
        for pos, message in ((left, left_message), (right, right_message)):
            current = items[pos]["data"]["二次处理建议"]
            items[pos]["data"]["二次处理建议"] = "\n".join(value for value in (current, message) if value)
    return len(ranked), len({pos for pair, _ in ranked for pos in pair})


def write_sheet(wb, source_ws, rows, items, headers):
    if OUTPUT_SHEET in wb.sheetnames:
        del wb[OUTPUT_SHEET]
    ws = wb.create_sheet(OUTPUT_SHEET)
    ws.sheet_properties.tabColor = "FF5B9BD5"
    out_headers = headers + SECOND_COLUMNS
    source_col = {header: idx + 1 for idx, header in enumerate(headers)}

    for col, header in enumerate(out_headers, 1):
        ref = source_ws.cell(1, source_col.get(header, 1))
        cell = ws.cell(1, col, header)
        cell._style = copy(ref._style)
        cell.font = copy(ref.font)
        cell.alignment = Alignment(horizontal="center", vertical="top", wrap_text=True)
        if header == "二次清洗改动":
            cell.fill = PatternFill("solid", fgColor="FFD9EAF7")
        elif header == "二次处理建议":
            cell.fill = PatternFill("solid", fgColor="FFFFE699")
            cell.font = Font(name=cell.font.name, size=cell.font.sz, bold=True, color="FF9C5700")
        elif header == "二次复核意见":
            cell.fill = PatternFill("solid", fgColor="FFE2F0D9")

    for out_row, item in enumerate(items, 2):
        rep_excel_row = rows[item["rep_idx"]]["excel_row"]
        for col, header in enumerate(out_headers, 1):
            ref_col = source_col.get(header, 1)
            ref = source_ws.cell(rep_excel_row, ref_col)
            cell = ws.cell(out_row, col, item["data"].get(header, ""))
            cell._style = copy(ref._style)
            cell.alignment = Alignment(vertical="top", wrap_text=header != "简介")
            if header == "二次清洗改动":
                cell.fill = PatternFill("solid", fgColor="FFDDEBF7")
            elif header == "二次处理建议":
                color = "FFFCE4D6" if "[高]" in text(cell.value) else "FFFFF2CC"
                if not text(cell.value):
                    color = "FFE2F0D9"
                cell.fill = PatternFill("solid", fgColor=color)
            elif header == "二次复核意见":
                cell.fill = PatternFill("solid", fgColor="FFE2F0D9")
            if header in ("官网", "详情页") and "\n" not in str(cell.value or "") and str(cell.value or "").startswith("http"):
                cell.hyperlink = str(cell.value)
                cell.style = "Hyperlink"
        ws.row_dimensions[out_row].height = 42

    for col, header in enumerate(out_headers, 1):
        letter = get_column_letter(col)
        if header in source_col:
            source_letter = get_column_letter(source_col[header])
            ws.column_dimensions[letter].width = source_ws.column_dimensions[source_letter].width
        elif header == "二次清洗改动":
            ws.column_dimensions[letter].width = 78
        elif header == "二次处理建议":
            ws.column_dimensions[letter].width = 100
        else:
            ws.column_dimensions[letter].width = 32
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(out_headers))}{len(items) + 1}"
    return ws


def snapshot(ws):
    return tuple(tuple(cell.value for cell in row) for row in ws.iter_rows())


def validate(path, original_snapshots, expected_ids, expected_rows):
    with zipfile.ZipFile(path) as archive:
        if archive.testzip() is not None:
            raise AssertionError("xlsx 压缩包结构损坏")
    wb = load_workbook(path, read_only=False, data_only=False)
    for title, expected in original_snapshots.items():
        if title not in wb.sheetnames or snapshot(wb[title]) != expected:
            raise AssertionError(f"原有工作表 {title} 内容发生变化")
    if OUTPUT_SHEET not in wb.sheetnames:
        raise AssertionError("缺少二次清洗工作表")
    ws = wb[OUTPUT_SHEET]
    if ws.max_row - 1 != expected_rows:
        raise AssertionError("二次清洗行数与预期不一致")
    headers = [cell.value for cell in ws[1]]
    id_col = headers.index("医院ID") + 1
    name_col = headers.index("名称") + 1
    actual_ids = []
    names = []
    for row in range(2, ws.max_row + 1):
        actual_ids.extend(split_lines(ws.cell(row, id_col).value))
        names.append(norm(ws.cell(row, name_col).value))
    if Counter(actual_ids) != Counter(expected_ids):
        raise AssertionError("二次清洗后的医院ID无法完整回溯")
    if len(names) != len(set(names)):
        raise AssertionError("二次清洗结果存在重复标准名称")
    formulas = 0
    errors = []
    for sheet in wb.worksheets:
        for row in sheet.iter_rows():
            for cell in row:
                formulas += cell.data_type == "f"
                if cell.data_type == "e" or cell.value in ERROR_VALUES:
                    errors.append(f"{sheet.title}!{cell.coordinate}:{cell.value}")
    if errors:
        raise AssertionError("工作簿存在 Excel 错误值：" + "；".join(errors[:10]))
    return formulas, len(actual_ids)


def main():
    parser = argparse.ArgumentParser(description="落实人工审核意见并执行二次医院名称清洗")
    parser.add_argument("input", nargs="?", default=DEFAULT_INPUT)
    parser.add_argument("output", nargs="?", default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    input_path = Path(args.input).resolve()
    output_path = Path(args.output).resolve()
    tmp = output_path.with_name(output_path.stem + ".tmp.xlsx")

    wb = load_workbook(input_path, read_only=False, data_only=False)
    if REVIEW_SHEET not in wb.sheetnames:
        raise ValueError(f"找不到审核工作表：{REVIEW_SHEET}")
    original_snapshots = {ws.title: snapshot(ws) for ws in wb.worksheets}
    review_ws = wb[REVIEW_SHEET]
    headers, opinion_header, rows, deleted_ids, stats = load_review_rows(review_ws)
    dsu, edges, uncertain_aliases = connect_rows(rows)
    items = build_items(rows, dsu, edges, headers, opinion_header)
    candidate_pairs, candidate_rows = add_candidates(items, rows, dsu, uncertain_aliases)
    write_sheet(wb, review_ws, rows, items, headers)
    wb.calculation.fullCalcOnLoad = True
    wb.calculation.forceFullCalc = True
    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(tmp)

    input_ids = []
    id_col = headers.index("医院ID") + 1
    for excel_row in range(2, review_ws.max_row + 1):
        input_ids.extend(split_lines(review_ws.cell(excel_row, id_col).value))
    expected_ids = list((Counter(input_ids) - Counter(deleted_ids)).elements())
    formulas, output_id_count = validate(tmp, original_snapshots, expected_ids, len(items))
    os.replace(tmp, output_path)

    rule_counts = Counter(rule for _, _, rule in edges)
    result = {
        "input": str(input_path),
        "output": str(output_path),
        "reviewed_rows": review_ws.max_row - 1,
        "manual_delete_rows": stats["人工删除"],
        "manual_rename_rows": stats["人工改名"],
        "manual_merge_groups": rule_counts["人工意见指定合并"],
        "variant_merge_edges": rule_counts["同城名称规则等价"],
        "safe_alias_merge_edges": sum(
            rule_counts[rule]
            for rule in ("名称与别名互指", "名称/别名对应+同址", "共享别名+同址")
        ),
        "second_pass_rows": len(items),
        "candidate_pairs": candidate_pairs,
        "candidate_rows": candidate_rows,
        "output_hospital_ids": output_id_count,
        "formulas": formulas,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
