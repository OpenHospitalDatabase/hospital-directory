#!/usr/bin/env python3
import argparse
import html
import json
import math
import os
import re
import unicodedata
import zipfile
from collections import Counter, defaultdict
from copy import copy
from difflib import SequenceMatcher
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FILE = PROJECT_ROOT / "data" / "working" / "99医院库-全国三甲医院清单.xlsx"
SOURCE_SHEET = "三甲医院清单"
OUTPUT_SHEET = "清洗去重-待审核"
REQUIRED_HEADERS = [
    "名称",
    "别名",
    "省份",
    "城市",
    "区县",
    "等级",
    "类型",
    "性质",
    "地址",
    "电话",
    "官网",
    "简介",
    "医院ID",
    "详情页",
    "区县来源",
    "抓取成功",
]
ERROR_VALUES = {"#REF!", "#DIV/0!", "#VALUE!", "#N/A", "#NAME?"}
ALT_RE = re.compile(r"[（(]([^（）()]*)[)）]")
CAMPUS_RE = re.compile(
    r"院区|分院|门诊部|门诊|分部|医疗区|诊疗中心|治疗中心|"
    r"院本部|本部|总部|总院|新院|老院|"
    r"(?:东|西|南|北)(?:院|区|部)|(?:东|西|南|北)部院区|"
    r"^[一二三四五六七八九十0-9]+部$"
)
ORG_END_RE = re.compile(r"(?:医院|保健院|卫生院|疗养院|医疗中心|医学中心)")
DEPT_RE = re.compile(r"(?:科|专科|医学部|医疗部|整形部|门诊)$")
SUSPICIOUS_RE = re.compile(r"医院网|康复网|哮喘|气管炎治疗科|增高|美容科|整形科|外科$")
FORMAL_MARKERS = (
    "大学附属",
    "医科大学",
    "中医药大学",
    "联勤保障部队",
    "中国人民解放军",
    "中国医学科学院",
)


def text(value):
    if value is None:
        return ""
    value = html.unescape(str(value)).replace("\u200b", "").replace("\xa0", " ")
    return re.sub(r"\s+", " ", value).strip(" \t\r\n；;,，")


def norm(value):
    value = unicodedata.normalize("NFKC", text(value)).lower()
    value = value.translate(str.maketrans({"〇": "零", "○": "零", "Ｏ": "零"}))
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", value)


def unique(values):
    result = []
    seen = set()
    for value in values:
        value = text(value)
        key = norm(value)
        if value and key and key not in seen:
            seen.add(key)
            result.append(value)
    return result


def is_name_like(value):
    value = text(value)
    key = norm(value)
    if not 3 <= len(key) <= 60:
        return False
    if re.search(r"地址|电话|网址|https?|号.{0,4}(?:院|楼|室)$", value, re.I):
        return False
    return bool(re.search(r"医院|医院网|保健院|卫生院|疗养院|医学中心|医疗中心|门诊部|研究所|病院|医务室|附院|[一-鿿]院$", value))


def split_aliases(value):
    parts = re.split(r"[\n；;|/、，,]+", text(value))
    return unique(part for part in parts if is_name_like(part))


def campus_like(value):
    value = text(value)
    return bool(CAMPUS_RE.search(value) or DEPT_RE.search(value))


def clean_display(value):
    value = unicodedata.normalize("NFKC", text(value))
    value = value.replace("(", "（").replace(")", "）")
    return value.strip(" -—·；;")


def parse_name(value):
    original = clean_display(value)
    working = original
    labels = []
    alternatives = []

    for match in list(ALT_RE.finditer(working)):
        inner = clean_display(match.group(1))
        if campus_like(inner):
            labels.append(inner)
            working = working.replace(match.group(0), "", 1)
        elif is_name_like(inner):
            alternatives.append(inner)
            working = working.replace(match.group(0), "", 1)

    working = clean_display(working)
    boundary_matches = list(ORG_END_RE.finditer(working)) + list(re.finditer(r"中心", working))
    for boundary_match in sorted(boundary_matches, key=lambda match: match.end(), reverse=True):
        boundary = boundary_match.end()
        base = clean_display(working[:boundary])
        suffix = clean_display(working[boundary:])
        if suffix and (campus_like(suffix) or DEPT_RE.search(suffix)):
            labels.append(suffix)
            return {
                "original": original,
                "base": base,
                "labels": unique(labels),
                "alternatives": unique(alternatives),
                "branch": True,
                "department": bool(DEPT_RE.search(suffix)),
            }

    return {
        "original": original,
        "base": working or original,
        "labels": unique(labels),
        "alternatives": unique(alternatives),
        "branch": bool(labels),
        "department": any(DEPT_RE.search(label) for label in labels),
    }


def address_keys(row):
    address = text(row["地址"])
    if not address:
        return set()
    value = unicodedata.normalize("NFKC", address).lower()
    full = norm(value.removeprefix("地址:").removeprefix("地址："))
    keys = {full} if len(full) >= 6 else set()
    parts = re.split(r"[省市区县旗州盟]", value)
    tail = norm(parts[-1]) if parts else ""
    if len(tail) >= 5 and re.search(r"\d", tail):
        keys.add(tail)
    road_patterns = re.findall(
        r"[\u4e00-\u9fffA-Za-z0-9]{2,14}(?:大街|大道|公路|胡同|环路|街道|路|街|道|巷|环)[\u4e00-\u9fffA-Za-z0-9]{0,8}\d+(?:号|弄|院)?",
        value,
    )
    for item in road_patterns:
        key = norm(item)
        if len(key) >= 5:
            keys.add(key)
    return keys


def addresses_match(left, right):
    return bool(left["address_keys"] & right["address_keys"])


def same_area(left, right):
    if left["province"] != right["province"]:
        return False
    return not left["city"] or not right["city"] or left["city"] == right["city"]


class DSU:
    def __init__(self, size):
        self.parent = list(range(size))
        self.rank = [0] * size

    def find(self, value):
        while self.parent[value] != value:
            self.parent[value] = self.parent[self.parent[value]]
            value = self.parent[value]
        return value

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


def prepare_rows(ws, headers):
    rows = []
    for excel_row in range(2, ws.max_row + 1):
        data = {header: text(ws.cell(excel_row, col + 1).value) for col, header in enumerate(headers)}
        name_meta = parse_name(data["名称"])
        alias_values = split_aliases(data["别名"])
        alias_meta = [parse_name(value) for value in alias_values]
        aliases = []
        for value in alias_values:
            aliases.append(value)
        aliases.extend(name_meta["alternatives"])
        for item in alias_meta:
            aliases.extend(item["alternatives"])
        alias_keys = {norm(value) for value in aliases if norm(value)}
        identifiers = {norm(data["名称"]), norm(name_meta["base"]), *alias_keys}
        identifiers.discard("")
        address_labels = []
        for match in ALT_RE.finditer(data["地址"]):
            if campus_like(match.group(1)):
                address_labels.append(clean_display(match.group(1)))
        branch_labels = list(name_meta["labels"])
        for item in alias_meta:
            branch_labels.extend(item["labels"])
        branch_labels.extend(address_labels)
        rows.append({
            "excel_row": excel_row,
            "data": data,
            "province": norm(data["省份"]),
            "city": norm(data["城市"]),
            "name_key": norm(data["名称"]),
            "name_meta": name_meta,
            "aliases": unique(aliases),
            "alias_keys": alias_keys,
            "identifiers": identifiers,
            "address_keys": address_keys(data),
            "branch_labels": unique(branch_labels),
            "alias_meta": alias_meta,
        })
    return rows


def connect_components(rows):
    dsu = DSU(len(rows))
    edges = []

    def connect(left, right, rule, risk="high", allow_cross_province=False):
        if left == right or (
            rows[left]["province"] != rows[right]["province"] and not allow_cross_province
        ):
            return
        if risk == "medium" and dsu.find(left) == dsu.find(right):
            return
        dsu.union(left, right)
        edges.append((left, right, rule, risk))

    name_index = defaultdict(list)
    global_name_index = defaultdict(list)
    identifier_index = defaultdict(list)
    address_index = defaultdict(list)
    province_index = defaultdict(list)
    for idx, row in enumerate(rows):
        province_index[row["province"]].append(idx)
        name_index[(row["province"], row["name_key"])].append(idx)
        global_name_index[row["name_key"]].append(idx)
        for key in row["identifiers"]:
            if len(key) >= 3:
                identifier_index[(row["province"], key)].append(idx)
        for key in row["address_keys"]:
            address_index[(row["province"], key)].append(idx)

    for group in name_index.values():
        for idx in group[1:]:
            connect(group[0], idx, "同省同名")

    checked = set()
    for idx, row in enumerate(rows):
        for alias_key in row["alias_keys"]:
            for other in name_index.get((row["province"], alias_key), []):
                pair = tuple(sorted((idx, other)))
                if pair in checked or idx == other:
                    continue
                checked.add(pair)
                reciprocal = row["name_key"] in rows[other]["alias_keys"]
                if reciprocal:
                    connect(idx, other, "名称与别名互指")
                elif addresses_match(row, rows[other]):
                    connect(idx, other, "名称/别名对应+同址")

    checked.clear()
    for group in identifier_index.values():
        if len(group) < 2:
            continue
        for pos, left in enumerate(group):
            for right in group[pos + 1:]:
                pair = tuple(sorted((left, right)))
                if pair in checked:
                    continue
                checked.add(pair)
                if addresses_match(rows[left], rows[right]):
                    connect(left, right, "共享名称/别名+同址")

    checked.clear()
    for group in address_index.values():
        if len(group) < 2:
            continue
        for pos, left in enumerate(group):
            for right in group[pos + 1:]:
                pair = tuple(sorted((left, right)))
                if pair in checked:
                    continue
                checked.add(pair)
                a = rows[left]
                b = rows[right]
                if not addresses_match(a, b):
                    continue
                base_a = norm(a["name_meta"]["base"])
                base_b = norm(b["name_meta"]["base"])
                base_related = base_a == base_b or base_a == b["name_key"] or base_b == a["name_key"]
                similarity = SequenceMatcher(None, a["name_key"], b["name_key"]).ratio()
                if base_related and (a["name_meta"]["branch"] or b["name_meta"]["branch"]):
                    connect(left, right, "分院区主体名+同址")
                elif similarity >= 0.90 and min(len(a["name_key"]), len(b["name_key"])) >= 5:
                    connect(left, right, "同址+名称高度相似", "medium")

    branch_index = defaultdict(list)
    for idx, row in enumerate(rows):
        if row["name_meta"]["branch"]:
            key = norm(row["name_meta"]["base"])
            if key:
                branch_index[(row["province"], key)].append(idx)
    for group in branch_index.values():
        for idx in group[1:]:
            connect(group[0], idx, "相同主体的分院区记录")

    for idx, row in enumerate(rows):
        if not row["name_meta"]["branch"]:
            continue
        base_key = norm(row["name_meta"]["base"])
        exact = [
            other
            for other in name_index.get((row["province"], base_key), [])
            if other != idx and not rows[other]["name_meta"]["branch"]
        ]
        if exact:
            for other in exact:
                connect(idx, other, "分院区后缀拆分+主体名精确命中")
            continue
        cross_province = [
            other
            for other in global_name_index.get(base_key, [])
            if other != idx
            and rows[other]["province"] != row["province"]
            and not rows[other]["name_meta"]["branch"]
        ]
        explicit_branch = any(re.search(r"分院|院区", label) for label in row["branch_labels"])
        if explicit_branch and len({rows[other]["name_key"] for other in cross_province}) == 1:
            for other in cross_province:
                connect(
                    idx,
                    other,
                    "跨省明确分院区+全表主体名精确命中",
                    "medium",
                    allow_cross_province=True,
                )
            continue
        if len(base_key) < 6:
            continue
        candidates = []
        for other in province_index[row["province"]]:
            if other == idx or rows[other]["name_meta"]["branch"] or not same_area(row, rows[other]):
                continue
            other_key = rows[other]["name_key"]
            loose_base = re.sub(r"自治区|特别行政区|[省市]", "", base_key)
            loose_other = re.sub(r"自治区|特别行政区|[省市]", "", other_key)
            if (
                other_key.endswith(base_key)
                or base_key.endswith(other_key)
                or other_key.startswith(base_key)
                or loose_other.startswith(loose_base)
            ):
                candidates.append(other)
        distinct = {rows[other]["name_key"] for other in candidates}
        if len(distinct) == 1:
            for other in candidates:
                connect(idx, other, "分院区主体简称唯一命中", "medium")

    for idx, row in enumerate(rows):
        if row["name_meta"]["branch"] or not row["name_meta"]["alternatives"]:
            continue
        base_key = norm(row["name_meta"]["base"])
        for other in name_index.get((row["province"], base_key), []):
            if other != idx and same_area(row, rows[other]):
                connect(idx, other, "括号内别称/分院名+主体名命中", "medium")

    return dsu, edges


def candidate_score(display, key, component, rows):
    source_regular = 0
    source_base = 0
    source_regular_count = 0
    source_base_count = 0
    alias_hits = 0
    for idx in component:
        row = rows[idx]
        if norm(row["name_meta"]["base"]) == key:
            if row["name_meta"]["branch"]:
                source_base = 1
                source_base_count += 1
            else:
                source_regular = 1
                source_regular_count += 1
        if row["name_key"] != key:
            alias_hits += sum(norm(parse_name(value)["base"]) == key for value in row["aliases"])
    score = max(source_regular * 120, source_base * 85)
    score += min(source_regular_count, 4) * 6 + min(source_base_count, 4) * 2
    score += min(alias_hits, 4) * 10
    score += min(len(norm(display)), 32)
    score += sum(8 for marker in FORMAL_MARKERS if marker in display)
    score -= 24 if "（" in display or "(" in display else 0
    score -= 60 if campus_like(display) else 0
    score -= 35 if SUSPICIOUS_RE.search(display) else 0
    return score


def choose_canonical(component, rows):
    if len(component) == 1:
        meta = rows[component[0]]["name_meta"]
        return clean_display(meta["base"] if meta["branch"] else meta["base"])

    candidates = defaultdict(list)
    for idx in component:
        row = rows[idx]
        candidates[norm(row["name_meta"]["base"])].append(clean_display(row["name_meta"]["base"]))
        for value in row["aliases"]:
            parsed = parse_name(value)
            candidates[norm(parsed["base"])].append(clean_display(parsed["base"]))
        for value in row["name_meta"]["alternatives"]:
            candidates[norm(value)].append(clean_display(value))
    candidates.pop("", None)

    scored = []
    component_has_branch = any(rows[idx]["name_meta"]["branch"] for idx in component)
    for key, displays in candidates.items():
        display = max(unique(displays), key=lambda value: (len(norm(value)), value))
        score = candidate_score(display, key, component, rows)
        if component_has_branch:
            for other_key in candidates:
                residual = key[len(other_key):] if key.startswith(other_key) else ""
                if other_key != key and 1 <= len(residual) <= 8 and (
                    residual.endswith("医院") or campus_like(residual)
                ):
                    score -= 30
                    break
        scored.append((score, len(norm(display)), display))
    return max(scored)[2]


def representative(component, canonical, rows):
    canonical_key = norm(canonical)
    scored = []
    for idx in component:
        row = rows[idx]
        data = row["data"]
        score = 100 if row["name_key"] == canonical_key else 0
        score += 60 if norm(row["name_meta"]["base"]) == canonical_key else 0
        score += 25 if not row["name_meta"]["branch"] else 0
        score += sum(bool(data[column]) for column in ("地址", "电话", "简介", "区县")) * 3
        score += min(len(data["简介"]), 5000) / 5000
        scored.append((score, -row["excel_row"], idx))
    return max(scored)[2]


def aggregate(values, separator="；", limit=32760):
    result = separator.join(unique(values))
    if len(result) <= limit:
        return result
    return result[: limit - 12] + "…（已截断）"


def build_aliases(component, canonical, rows):
    canonical_key = norm(canonical)
    values = []
    for idx in component:
        row = rows[idx]
        base = row["name_meta"]["base"]
        if norm(base) != canonical_key:
            values.append(base)
        for value in row["aliases"]:
            parsed = parse_name(value)
            if norm(parsed["base"]) != canonical_key and not parsed["branch"]:
                values.append(value)
    return aggregate(values)


def component_rules(component, edges):
    members = set(component)
    matched = [(rule, risk) for left, right, rule, risk in edges if left in members and right in members]
    return unique(rule for rule, _ in matched), any(risk == "medium" for _, risk in matched)


def format_names(values, max_items=8):
    values = unique(values)
    if len(values) <= max_items:
        return "、".join(values)
    return "、".join(values[:max_items]) + f"等{len(values)}个名称"


def build_output(rows, dsu, edges, headers):
    groups = defaultdict(list)
    for idx in range(len(rows)):
        groups[dsu.find(idx)].append(idx)

    output = []
    for component in sorted(groups.values(), key=lambda values: min(rows[idx]["excel_row"] for idx in values)):
        canonical = choose_canonical(component, rows)
        rep_idx = representative(component, canonical, rows)
        rep = rows[rep_idx]
        rules, medium_risk = component_rules(component, edges)
        branch_labels = unique(label for idx in component for label in rows[idx]["branch_labels"])
        original_names = unique(rows[idx]["data"]["名称"] for idx in component)
        provinces = unique(rows[idx]["data"]["省份"] for idx in component)
        cities = unique(rows[idx]["data"]["城市"] for idx in component)
        districts = unique(rows[idx]["data"]["区县"] for idx in component)
        changed_name = any(norm(rows[idx]["name_meta"]["base"]) != norm(canonical) for idx in component)
        branch_only = bool(branch_labels) and not any(
            not rows[idx]["name_meta"]["branch"] and rows[idx]["name_key"] == norm(canonical)
            for idx in component
        )
        location_conflict = len(provinces) > 1 or len(cities) > 1
        suspicious = any(SUSPICIOUS_RE.search(name) for name in original_names)
        needs_review = medium_risk or branch_only or location_conflict or suspicious

        notes = []
        if len(component) > 1:
            notes.append(f"去重合并{len(component)}条（源数据行：{','.join(str(rows[idx]['excel_row']) for idx in component)}）")
        if changed_name or (len(original_names) == 1 and norm(original_names[0]) != norm(canonical)):
            notes.append(f"名称标准化：{format_names(original_names)} → {canonical}")
        if branch_labels:
            notes.append("分院区归并：" + "、".join(branch_labels))
        if rules:
            notes.append("依据：" + "、".join(rules))
        if branch_only:
            notes.append("风险：本表未找到与拆分后主体名完全一致的非分院区记录")
        if location_conflict:
            notes.append("风险：合并组存在多城市信息")
        if suspicious:
            notes.append("风险：源名称疑似网站/科室级记录")
        if not notes:
            audit = "[无改动]"
        else:
            audit = ("[需重点审核] " if needs_review else "[高置信] ") + "；".join(notes)

        item = {header: rep["data"][header] for header in headers}
        item["名称"] = canonical
        item["别名"] = build_aliases(component, canonical, rows)
        item["分院区"] = aggregate(branch_labels)
        for column in ("省份", "城市", "区县", "等级", "类型", "性质", "区县来源", "抓取成功"):
            item[column] = aggregate(rows[idx]["data"][column] for idx in component)
        for column in ("地址", "电话", "官网", "医院ID", "详情页"):
            item[column] = aggregate((rows[idx]["data"][column] for idx in component), separator="\n")
        item["简介"] = rep["data"]["简介"]
        item["清洗改动（待审核）"] = audit
        output.append({"data": item, "rep_idx": rep_idx, "component": component})

    name_groups = defaultdict(list)
    for pos, item in enumerate(output):
        name_groups[norm(item["data"]["名称"])].append(pos)
    occupied_names = set(name_groups)
    for duplicate_key, positions in list(name_groups.items()):
        if len(positions) < 2:
            continue
        for pos in positions:
            item = output[pos]
            place_tokens = []
            for idx in item["component"]:
                for column in ("省份", "城市"):
                    place = re.sub(r"自治区|特别行政区|[省市区县]$", "", rows[idx]["data"][column])
                    if len(norm(place)) >= 2:
                        place_tokens.append(norm(place))
            candidates = []
            for idx in item["component"]:
                for value in rows[idx]["aliases"]:
                    parsed = parse_name(value)
                    candidate = clean_display(parsed["base"])
                    key = norm(candidate)
                    if (
                        key
                        and key != duplicate_key
                        and key not in occupied_names
                        and not parsed["branch"]
                        and any(token in key for token in place_tokens)
                    ):
                        candidates.append(candidate)
            if not candidates:
                continue
            candidate = max(unique(candidates), key=lambda value: (len(norm(value)), value))
            old_name = item["data"]["名称"]
            item["data"]["名称"] = candidate
            item["data"]["别名"] = build_aliases(item["component"], candidate, rows)
            audit = item["data"]["清洗改动（待审核）"]
            if audit == "[无改动]":
                audit = "[需重点审核]"
            elif audit.startswith("[高置信]"):
                audit = audit.replace("[高置信]", "[需重点审核]", 1)
            item["data"]["清洗改动（待审核）"] = (
                audit + f"；同名异地消歧：{old_name} → {candidate}（别名含所属省市）"
            )
            occupied_names.add(norm(candidate))

    name_groups = defaultdict(list)
    for pos, item in enumerate(output):
        name_groups[norm(item["data"]["名称"])].append(pos)
    for positions in name_groups.values():
        if len(positions) < 2:
            continue
        places = [
            f"{output[pos]['data']['省份']}/{output[pos]['data']['城市']}"
            for pos in positions
        ]
        for pos in positions:
            audit = output[pos]["data"]["清洗改动（待审核）"]
            if audit == "[无改动]":
                audit = "[需重点审核]"
            elif audit.startswith("[高置信]"):
                audit = audit.replace("[高置信]", "[需重点审核]", 1)
            output[pos]["data"]["清洗改动（待审核）"] = (
                audit + "；同名异地保留：" + "、".join(places)
            )
    return output


def write_sheet(wb, source_ws, rows, output, headers):
    if OUTPUT_SHEET in wb.sheetnames:
        del wb[OUTPUT_SHEET]
    ws = wb.create_sheet(OUTPUT_SHEET)
    ws.sheet_properties.tabColor = "FFF4B183"
    out_headers = ["名称", "别名", "分院区", *headers[2:], "清洗改动（待审核）"]
    source_col = {header: idx + 1 for idx, header in enumerate(headers)}

    for col, header in enumerate(out_headers, 1):
        ref = source_ws.cell(1, source_col.get(header, 1))
        cell = ws.cell(1, col, header)
        cell._style = copy(ref._style)
        cell.font = copy(ref.font)
        cell.alignment = Alignment(horizontal="center", vertical="top", wrap_text=True)
        if header == "分院区":
            cell.fill = PatternFill("solid", fgColor="FFE2F0D9")
        if header == "清洗改动（待审核）":
            cell.fill = PatternFill("solid", fgColor="FFFFE699")
            cell.font = Font(name=cell.font.name, size=cell.font.sz, bold=True, color="FF9C5700")

    for out_row, item in enumerate(output, 2):
        rep_excel_row = rows[item["rep_idx"]]["excel_row"]
        for col, header in enumerate(out_headers, 1):
            ref_col = source_col.get(header, 1 if header == "清洗改动（待审核）" else 2)
            ref = source_ws.cell(rep_excel_row, ref_col)
            cell = ws.cell(out_row, col, item["data"].get(header, ""))
            cell._style = copy(ref._style)
            cell.alignment = Alignment(vertical="top", wrap_text=header not in ("简介",))
            if header == "清洗改动（待审核）":
                value = item["data"][header]
                color = "FFFCE4D6" if value.startswith("[需重点审核]") else "FFFFF2CC"
                if value == "[无改动]":
                    color = "FFE2F0D9"
                cell.fill = PatternFill("solid", fgColor=color)
            if header in ("官网", "详情页") and "\n" not in text(cell.value) and text(cell.value).startswith("http"):
                cell.hyperlink = text(cell.value)
                cell.style = "Hyperlink"
        ws.row_dimensions[out_row].height = 36

    for col, header in enumerate(out_headers, 1):
        letter = get_column_letter(col)
        if header in source_col:
            source_letter = get_column_letter(source_col[header])
            ws.column_dimensions[letter].width = source_ws.column_dimensions[source_letter].width
        elif header == "分院区":
            ws.column_dimensions[letter].width = 32
        else:
            ws.column_dimensions[letter].width = 100
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(out_headers))}{len(output) + 1}"
    ws.sheet_view.showGridLines = True
    return ws, out_headers


def snapshot(ws):
    return tuple(tuple(cell.value for cell in row) for row in ws.iter_rows())


def validate(path, source_snapshot, source_ids, expected_rows):
    with zipfile.ZipFile(path) as archive:
        if archive.testzip() is not None:
            raise AssertionError("xlsx 压缩包结构损坏")
    wb = load_workbook(path, read_only=False, data_only=False)
    if SOURCE_SHEET not in wb.sheetnames or OUTPUT_SHEET not in wb.sheetnames:
        raise AssertionError("清洗工作表写入失败")
    if snapshot(wb[SOURCE_SHEET]) != source_snapshot:
        raise AssertionError("原始工作表内容发生变化")
    ws = wb[OUTPUT_SHEET]
    if ws.max_row - 1 != expected_rows:
        raise AssertionError("清洗表行数与预期不一致")
    headers = [cell.value for cell in ws[1]]
    id_col = headers.index("医院ID") + 1
    output_ids = []
    for row in range(2, ws.max_row + 1):
        raw_ids = "" if ws.cell(row, id_col).value is None else str(ws.cell(row, id_col).value).strip()
        output_ids.extend(part.strip() for part in raw_ids.split("\n") if part.strip())
    if Counter(output_ids) != Counter(source_ids):
        raise AssertionError("清洗后的医院ID无法完整回溯源数据")
    formulas = 0
    errors = []
    for sheet in wb.worksheets:
        for row in sheet.iter_rows():
            for cell in row:
                if cell.data_type == "f":
                    formulas += 1
                if cell.data_type == "e" or cell.value in ERROR_VALUES:
                    errors.append(f"{sheet.title}!{cell.coordinate}:{cell.value}")
    if errors:
        raise AssertionError("工作簿存在 Excel 错误值：" + "；".join(errors[:10]))
    return formulas


def main():
    parser = argparse.ArgumentParser(description="仅基于99医院库目标工作簿的名称、别名、地址去重和分院区拆分")
    parser.add_argument("workbook", nargs="?", default=DEFAULT_FILE)
    args = parser.parse_args()
    path = Path(args.workbook).resolve()
    tmp = path.with_name(path.stem + ".tmp.xlsx")

    wb = load_workbook(path, read_only=False, data_only=False)
    if SOURCE_SHEET not in wb.sheetnames:
        raise ValueError(f"找不到源工作表：{SOURCE_SHEET}")
    source_ws = wb[SOURCE_SHEET]
    headers = [text(cell.value) for cell in source_ws[1]]
    if headers != REQUIRED_HEADERS:
        raise ValueError(f"源表头与预期不一致：{headers}")
    source_snapshot = snapshot(source_ws)
    source_ids = [text(source_ws.cell(row, headers.index("医院ID") + 1).value) for row in range(2, source_ws.max_row + 1)]

    rows = prepare_rows(source_ws, headers)
    dsu, edges = connect_components(rows)
    output = build_output(rows, dsu, edges, headers)
    write_sheet(wb, source_ws, rows, output, headers)
    wb.calculation.fullCalcOnLoad = True
    wb.calculation.forceFullCalc = True
    wb.save(tmp)
    formulas = validate(tmp, source_snapshot, source_ids, len(output))
    os.replace(tmp, path)

    changed = sum(item["data"]["清洗改动（待审核）"] != "[无改动]" for item in output)
    priority = sum(item["data"]["清洗改动（待审核）"].startswith("[需重点审核]") for item in output)
    branches = sum(bool(item["data"]["分院区"]) for item in output)
    print(json.dumps({
        "file": str(path),
        "source_rows": len(rows),
        "cleaned_rows": len(output),
        "removed_duplicate_rows": len(rows) - len(output),
        "changed_or_flagged_rows": changed,
        "priority_review_rows": priority,
        "rows_with_branch_info": branches,
        "formulas": formulas,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
