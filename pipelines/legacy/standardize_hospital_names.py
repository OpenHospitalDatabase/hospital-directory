#!/usr/bin/env python3
import argparse
import re
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SOURCE_NAME = PROJECT_ROOT / "data" / "working" / "2026 全国三甲医院清单-卫健委核对版.xlsx"
OUTPUT_NAME = PROJECT_ROOT / "data" / "working" / "2026 全国三甲医院清单-医院名称标准化去重版.xlsx"

KEY_ALIASES = {
    "东华医院": "东莞东华医院",
    "北京同仁医院南区": "首都医科大学附属北京同仁医院",
    "北京大学第四临床医学院北京积水潭医院": "北京积水潭医院",
    "上海交通大学附属仁济医院": "上海交通大学医学院附属仁济医院",
    "成都市中西医结合医院": "成都市第一人民医院",
    "中国人民解放军第455医院": "中国人民解放军海军特色医学中心",
    "中国人民解放军第四五五医院": "中国人民解放军海军特色医学中心",
}

RAW_CANONICAL_OVERRIDES = {
    "北京同仁医院南区(亦庄院区)": "首都医科大学附属北京同仁医院",
    "东华医院旗峰院区": "东莞东华医院",
    "中国人民解放军总医院第五医学中心南院区": "中国人民解放军总医院第五医学中心",
}

RAW_CAMPUS_OVERRIDES = {
    "北京市第一中西医结合医院东坝院区(原东坝医院)": "东坝院区（原东坝医院）",
    "北京同仁医院南区(亦庄院区)": "南区；亦庄院区",
    "复旦大学附属华山医院分部(华山东方乳房专科医院)": "分部（华山东方乳房专科医院）",
    "山东大学齐鲁医院(青岛)": "青岛院区",
    "重庆市中医院(南桥寺)": "南桥寺院区",
}

SUSPICIOUS_NAMES = {
    "解放军上海第一直属增高总院": "名称疑似营销机构或非标准医疗机构名称",
    "翔安医院(在建)": "名称含“在建”，需核实当前正式名称和运营状态",
    "中国人民解放军第九十一中心医院(合并解放军一六Ｏ医": "名称疑似截断",
    "郑州市153医院东区妇产科": "名称疑似科室级记录",
    "郑州153东区妇产科": "名称疑似科室级记录",
}

PROVINCE_NAME_OVERRIDES = {
    "驻京部队医院": "北京市",
}

GENERIC_HOSTS = {
    "qm120.com",
    "cont.jd.com",
    "jobcareer.sdu.edu.cn",
    "bysyzhaopin.zhiye.com",
    "job.xxmu.edu.cn",
}

PLACE_ALIASES = {
    "北京": "北京市",
    "天津": "天津市",
    "上海": "上海市",
    "重庆": "重庆市",
    "河北": "河北省",
    "山西": "山西省",
    "内蒙古": "内蒙古自治区",
    "辽宁": "辽宁省",
    "吉林": "吉林省",
    "黑龙江": "黑龙江省",
    "江苏": "江苏省",
    "浙江": "浙江省",
    "安徽": "安徽省",
    "福建": "福建省",
    "江西": "江西省",
    "山东": "山东省",
    "河南": "河南省",
    "湖北": "湖北省",
    "湖南": "湖南省",
    "广东": "广东省",
    "广西": "广西壮族自治区",
    "海南": "海南省",
    "四川": "四川省",
    "贵州": "贵州省",
    "云南": "云南省",
    "西藏": "西藏自治区",
    "陕西": "陕西省",
    "甘肃": "甘肃省",
    "青海": "青海省",
    "宁夏": "宁夏回族自治区",
    "新疆": "新疆维吾尔自治区",
}

MUNICIPALITIES = {"北京市", "天津市", "上海市", "重庆市"}

CAMPUS_TOKEN_RE = re.compile(
    r"院区|分院|门诊部|门诊|分部|中医部|本部|本院|总院|新院|老院|"
    r"(?:东|西|南|北)院|(?:东|西|南|北)区|(?:东|西|南|北)部"
)
DIRECT_SUFFIX_RE = re.compile(
    r"^(.+(?:医院|中心))"
    r"([^()]{0,16}(?:院区|分院|门诊部|门诊|分部|中医部)|[本总新老东西南北](?:院|部|区))$"
)
ERROR_VALUES = {"#REF!", "#DIV/0!", "#VALUE!", "#N/A", "#NAME?"}


def text(value):
    if value is None or pd.isna(value):
        return ""
    return str(value).strip()


def unique(values):
    seen = set()
    result = []
    for value in values:
        value = text(value)
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def normalize_place(value):
    value = text(value)
    return PLACE_ALIASES.get(value, value)


def normalize_city(value, province=""):
    value = normalize_place(value)
    province = normalize_place(province)
    if province in MUNICIPALITIES:
        return province
    return value


def domain(url):
    url = text(url)
    if not url:
        return ""
    parsed = urlparse(url if "://" in url else f"https://{url}")
    return (parsed.hostname or "").lower().removeprefix("www.")


def url_score(url, count):
    host = domain(url)
    parsed = urlparse(url if "://" in url else f"https://{url}")
    is_generic = host in GENERIC_HOSTS
    is_https = parsed.scheme == "https"
    is_root = parsed.path in ("", "/") and not parsed.query
    return (not is_generic, count, is_https, is_root, -len(url))


def choose_url(values):
    source_values = [text(value) for value in values if text(value)]
    if not source_values:
        return ""
    values = unique(source_values)
    hosts = Counter(domain(value) for value in source_values)
    return max(values, key=lambda value: url_score(value, hosts[domain(value)]))


def mode(values):
    values = [text(value) for value in values if text(value)]
    if not values:
        return ""
    counts = Counter(values)
    return max(counts, key=lambda value: (counts[value], -values.index(value)))


def campus_like(value):
    return bool(value and CAMPUS_TOKEN_RE.search(value))


def campus_info(raw_name):
    if raw_name in RAW_CAMPUS_OVERRIDES:
        return RAW_CAMPUS_OVERRIDES[raw_name]

    parts = []
    outside = re.sub(r"[（(][^()（）]*[)）]", "", raw_name)
    match = DIRECT_SUFFIX_RE.match(outside)
    if match:
        parts.append(match.group(2))

    for part in re.findall(r"[（(]([^()（）]*)[)）]", raw_name):
        if campus_like(part):
            parts.append(part)

    return "；".join(unique(parts))


def build_name_to_key(df):
    mapping = {}
    for row in df.itertuples(index=False):
        raw = text(row.candidate_name)
        key = text(row.subject_key) or raw
        mapping[raw] = KEY_ALIASES.get(key, key)
    return mapping


def fill_missing_provinces(detail):
    result = detail.copy()
    result.insert(result.columns.get_loc("province"), "原始province", result["province"])
    result.insert(result.columns.get_loc("province") + 1, "省份补齐依据", "")

    group_map = {}
    for canonical, group in result.groupby("医院标准名称", sort=False):
        provinces = [normalize_place(value) for value in group["province"] if text(value)]
        if provinces:
            group_map[canonical] = mode(provinces)

    city_map = {}
    available = result[result["province"].ne("") & result["city"].ne("")]
    for city, group in available.groupby("city", sort=False):
        city_map[text(city)] = mode(normalize_place(value) for value in group["province"])

    city_names = sorted(city_map, key=len, reverse=True)
    for idx, row in result[result["province"].eq("")].iterrows():
        canonical = row["医院标准名称"]
        raw_name = row["原始医院名称"]
        city = text(row["city"])
        province = group_map.get(canonical, "")
        basis = "同一医院主体"

        if not province and city in city_map:
            province = city_map[city]
            basis = "城市映射"
        if not province:
            province = PROVINCE_NAME_OVERRIDES.get(raw_name, "")
            basis = "名称人工规则"
        if not province:
            for city_name in city_names:
                if city_name and city_name in raw_name:
                    province = city_map[city_name]
                    basis = "医院名称地名"
                    break
        if province:
            result.at[idx, "province"] = province
            result.at[idx, "省份补齐依据"] = basis

    return result


def canonicalize(df):
    name_to_key = build_name_to_key(df)
    names = sorted(name_to_key, key=len, reverse=True)
    canonical_names = []
    campus_values = []
    rules = []

    for row in df.itertuples(index=False):
        raw = text(row.candidate_name)
        source_key = text(row.subject_key) or raw
        campus = campus_info(raw)

        if raw in RAW_CANONICAL_OVERRIDES:
            canonical = RAW_CANONICAL_OVERRIDES[raw]
            rule = "高置信人工映射"
        else:
            canonical = KEY_ALIASES.get(source_key, source_key)
            rule = "现有subject_key" if canonical != raw else "原名保留"

            if campus:
                for base in names:
                    if base == raw or not raw.startswith(base):
                        continue
                    residual = raw[len(base):]
                    if campus_like(residual):
                        canonical = KEY_ALIASES.get(name_to_key[base], name_to_key[base])
                        rule = "主体名称前缀+院区后缀"
                        break

                if canonical == raw:
                    outside = re.sub(r"[（(][^()（）]*[)）]", "", raw)
                    match = DIRECT_SUFFIX_RE.match(outside)
                    if match:
                        canonical = KEY_ALIASES.get(
                            name_to_key.get(match.group(1), match.group(1)),
                            name_to_key.get(match.group(1), match.group(1)),
                        )
                        rule = "院区后缀拆分"

        canonical = KEY_ALIASES.get(canonical, canonical)
        canonical_names.append(canonical)
        campus_values.append(campus)
        rules.append(rule)

    result = df.copy()
    result.insert(0, "源数据行", range(2, len(result) + 2))
    result.insert(1, "原始医院名称", result["candidate_name"])
    result.insert(2, "原subject_key", result["subject_key"])
    result["医院标准名称"] = canonical_names
    result["院区/分院信息"] = campus_values
    result["处理规则"] = rules
    result["原始官网"] = result["official_url"]
    return fill_missing_provinces(result)


def representative(group):
    scored = []
    canonical = group.iloc[0]["医院标准名称"]
    for idx, row in group.iterrows():
        score = 0
        score += 100 if text(row["原始医院名称"]) == canonical else 0
        score += 40 if text(row["原subject_key"]) == canonical else 0
        score += 20 if not text(row["院区/分院信息"]) else 0
        score += 5 if domain(row["原始官网"]) not in GENERIC_HOSTS else 0
        score += sum(bool(text(row[col])) for col in ("登记号", "审批机关", "地址", "诊疗科目"))
        scored.append((score, -int(row["源数据行"]), idx))
    return group.loc[max(scored)[2]]


def conflict_values(group, column, normalize=False):
    values = unique(group[column])
    if normalize:
        values = unique(normalize_place(value) for value in values)
    return values


def city_values(group):
    values = []
    for row in group.itertuples(index=False):
        city = normalize_city(getattr(row, "city"), getattr(row, "province"))
        if city:
            values.append(city)
    return unique(values)


def build_main(detail):
    rows = []
    for canonical, group in detail.groupby("医院标准名称", sort=False):
        rep = representative(group)
        province_values = conflict_values(group, "province", normalize=True)
        city_value_set = city_values(group)
        address_values = conflict_values(group, "地址")
        hosts = unique(domain(value) for value in group["原始官网"] if domain(value))
        selected_url = choose_url(group["原始官网"])
        notes = []
        if len(province_values) > 1:
            notes.append("省份冲突")
        if len(city_value_set) > 1:
            notes.append("城市冲突")
        if len(address_values) > 1:
            notes.append("多个地址见院区明细")
        if len(hosts) > 1:
            notes.append("官网域名冲突")
        if domain(selected_url) in GENERIC_HOSTS:
            notes.append("官网疑似第三方")

        province = normalize_place(rep["province"]) or mode(province_values)
        city = normalize_city(rep["city"], province) or mode(city_value_set)
        district = text(rep["district"]) or mode(group["district"])
        address = text(rep["地址"]) if not text(rep["院区/分院信息"]) else ""
        if not address and len(address_values) == 1:
            address = address_values[0]

        rows.append({
            "登记号": "；".join(unique(group["登记号"])),
            "审批机关": "；".join(unique(group["审批机关"])),
            "candidate_name": canonical,
            "subject_key": canonical,
            "院区/分院信息": "；".join(unique(group["院区/分院信息"])),
            "province": province,
            "省份补齐依据": (
                text(rep["省份补齐依据"])
                if text(rep["省份补齐依据"]) != "同一医院主体"
                else ""
            ),
            "city": city,
            "district": district,
            "地址": address,
            "grade": mode(group["grade"]),
            "old_candidate_name": "；".join(unique(group["old_candidate_name"])),
            "诊疗科目": "；".join(unique(group["诊疗科目"])),
            "official_url": selected_url,
            "合并记录数": len(group),
            "原始名称汇总": "；".join(unique(group["原始医院名称"])),
            "数据质量备注": "；".join(notes),
        })

    result = pd.DataFrame(rows)
    return result.sort_values(
        ["province", "city", "candidate_name"], na_position="last", kind="stable"
    ).reset_index(drop=True)


def add_subject_urls(detail, main):
    url_map = dict(zip(main["candidate_name"], main["official_url"]))
    result = detail.copy()
    result["主体官网"] = result["医院标准名称"].map(url_map)
    columns = [
        "源数据行",
        "医院标准名称",
        "院区/分院信息",
        "原始医院名称",
        "原subject_key",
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


def build_comparison(detail):
    rows = []
    for canonical, group in detail.groupby("医院标准名称", sort=False):
        names = unique(group["原始医院名称"])
        campuses = unique(group["院区/分院信息"])
        changed = len(group) > 1 or names != [canonical] or bool(campuses)
        if not changed:
            continue
        provinces = conflict_values(group, "province", normalize=True)
        cities = city_values(group)
        hosts = unique(domain(value) for value in group["原始官网"] if domain(value))
        conflicts = []
        if len(provinces) > 1:
            conflicts.append("省份冲突")
        if len(cities) > 1:
            conflicts.append("城市冲突")
        if len(hosts) > 1:
            conflicts.append("官网域名冲突")
        rows.append({
            "医院标准名称": canonical,
            "源记录数": len(group),
            "原始名称": "\n".join(names),
            "院区/分院信息": "；".join(campuses),
            "省份": "；".join(provinces),
            "城市": "；".join(cities),
            "原始官网": "\n".join(unique(group["原始官网"])),
            "处理依据": "；".join(unique(group["处理规则"])),
            "字段冲突": "；".join(conflicts),
        })
    return pd.DataFrame(rows).sort_values(
        ["源记录数", "医院标准名称"], ascending=[False, True], kind="stable"
    ).reset_index(drop=True)


def geography_summary(group):
    values = []
    for row in group.itertuples(index=False):
        province = normalize_place(getattr(row, "province"))
        city = normalize_city(getattr(row, "city"), getattr(row, "province"))
        place = "/".join(value for value in (province, city) if value)
        if place:
            values.append(place)
    return "；".join(unique(values))


def build_review(detail):
    rows = []

    domain_rows = detail[detail["原始官网"].map(domain).ne("")].copy()
    domain_rows["官网域名"] = domain_rows["原始官网"].map(domain)
    for host, group in domain_rows.groupby("官网域名", sort=True):
        canonicals = unique(group["医院标准名称"])
        if host in GENERIC_HOSTS and len(canonicals) == 1:
            rows.append({
                "优先级": "高",
                "复核类型": "第三方域名复核",
                "标准名称/域名": host,
                "涉及名称": "\n".join(canonicals),
                "省市": geography_summary(group),
                "官网": "\n".join(unique(group["原始官网"])),
                "名称最高相似度": "",
                "建议": "核实并替换为医院官网",
            })
        if len(canonicals) < 2:
            continue
        places = geography_summary(group)
        normalized_provinces = unique(normalize_place(value) for value in group["province"])
        normalized_cities = city_values(group)
        same_area = len(normalized_provinces) <= 1 and len(normalized_cities) <= 1
        similarity = max(
            SequenceMatcher(None, left, right).ratio()
            for i, left in enumerate(canonicals)
            for right in canonicals[i + 1:]
        )
        if host in GENERIC_HOSTS:
            issue = "第三方域名复核"
            priority = "高"
            suggestion = "核实并替换为医院官网"
        elif not same_area:
            issue = "同域名跨地区"
            priority = "高"
            suggestion = "核实官网归属，疑似官网字段错配"
        else:
            issue = "同域名多主体"
            priority = "中" if similarity >= 0.65 else "低"
            suggestion = "核实别名、更名或集团共站关系"
        rows.append({
            "优先级": priority,
            "复核类型": issue,
            "标准名称/域名": host,
            "涉及名称": "\n".join(canonicals),
            "省市": places,
            "官网": "\n".join(unique(group["原始官网"])),
            "名称最高相似度": round(similarity, 3),
            "建议": suggestion,
        })

    for canonical, group in detail.groupby("医院标准名称", sort=True):
        if len(group) < 2:
            continue
        provinces = conflict_values(group, "province", normalize=True)
        cities = city_values(group)
        hosts = unique(domain(value) for value in group["原始官网"] if domain(value))
        if len(provinces) > 1 or len(cities) > 1:
            rows.append({
                "优先级": "高",
                "复核类型": "合并组地域冲突",
                "标准名称/域名": canonical,
                "涉及名称": "\n".join(unique(group["原始医院名称"])),
                "省市": geography_summary(group),
                "官网": "\n".join(unique(group["原始官网"])),
                "名称最高相似度": "",
                "建议": "核实跨地区院区关系和主体归属",
            })
        if len(hosts) > 1:
            rows.append({
                "优先级": "中",
                "复核类型": "合并组官网冲突",
                "标准名称/域名": canonical,
                "涉及名称": "\n".join(unique(group["原始医院名称"])),
                "省市": geography_summary(group),
                "官网": "\n".join(unique(group["原始官网"])),
                "名称最高相似度": "",
                "建议": "确认医院主体官网，院区独立站保留在院区明细",
            })

    sizes = detail.groupby("医院标准名称").size().to_dict()
    for _, row in detail[detail["院区/分院信息"].ne("")].iterrows():
        canonical = row["医院标准名称"]
        if sizes[canonical] > 1:
            continue
        rows.append({
            "优先级": "中",
            "复核类型": "孤立院区记录",
            "标准名称/域名": canonical,
            "涉及名称": row["原始医院名称"],
            "省市": geography_summary(pd.DataFrame([row])),
            "官网": row["原始官网"],
            "名称最高相似度": "",
            "建议": "核实主体标准名称，并补充主体记录",
        })

    for name, reason in SUSPICIOUS_NAMES.items():
        group = detail[detail["原始医院名称"].eq(name)]
        if group.empty:
            continue
        row = group.iloc[0]
        rows.append({
            "优先级": "高",
            "复核类型": "名称质量异常",
            "标准名称/域名": row["医院标准名称"],
            "涉及名称": name,
            "省市": geography_summary(group),
            "官网": row["原始官网"],
            "名称最高相似度": "",
            "建议": reason,
        })

    result = pd.DataFrame(rows).drop_duplicates()
    order = pd.Categorical(result["优先级"], categories=["高", "中", "低"], ordered=True)
    return result.assign(_order=order).sort_values(
        ["_order", "复核类型", "标准名称/域名"], kind="stable"
    ).drop(columns="_order").reset_index(drop=True)


def overview(source, main, detail, comparison, review):
    campus_rows = int(detail["院区/分院信息"].ne("").sum())
    merged_groups = int((main["合并记录数"] > 1).sum())
    return [
        ("源文件", source.name),
        ("源记录数", len(detail)),
        ("标准化医院主体数", len(main)),
        ("减少的重复主体记录", len(detail) - len(main)),
        ("发生合并的主体组数", merged_groups),
        ("识别出的院区/分院记录数", campus_rows),
        ("院区明细省份补齐记录数", int(detail["省份补齐依据"].ne("").sum())),
        ("省份空白记录数", int(detail["province"].eq("").sum())),
        ("合并/改名对比组数", len(comparison)),
        ("待人工复核项", len(review)),
        ("地址字段现有非空记录", int(detail["地址"].ne("").sum())),
        ("处理原则", "医院主体名称去除院区/分院信息；院区级地址与原官网保留在院区明细"),
        ("自动合并边界", "现有subject_key、明确院区名称结构、少量高置信别名；同域名存疑记录进入待人工复核"),
    ]


def write_frame(ws, frame, header_fill):
    headers = list(frame.columns)
    ws.append(headers)
    for values in frame.itertuples(index=False, name=None):
        ws.append([None if pd.isna(value) else value for value in values])

    fill = PatternFill("solid", fgColor=header_fill)
    border = Border(bottom=Side(style="thin", color="FF9EADBA"))
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FF1F2937")
        cell.fill = fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    ws.row_dimensions[1].height = 30

    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            if isinstance(cell.value, str) and cell.value.startswith(("http://", "https://")) and "\n" not in cell.value:
                cell.hyperlink = cell.value
                cell.font = Font(color="FF0563C1", underline="single")

    for idx, header in enumerate(headers, 1):
        values = [text(cell.value) for cell in list(ws.columns)[idx - 1][:200]]
        width = min(max(len(str(header)) + 2, max((len(v.split("\n")[0]) for v in values), default=0) + 2), 45)
        if header in {"原始名称", "原始名称汇总", "涉及名称"}:
            width = 45
        elif "官网" in header or header == "official_url":
            width = 38
        elif header in {"建议", "处理原则", "自动合并边界", "数据质量备注"}:
            width = 42
        elif header in {"医院标准名称", "candidate_name", "subject_key", "原始医院名称", "原subject_key"}:
            width = 34
        elif header in {"院区/分院信息", "处理依据", "省份补齐依据"}:
            width = 30
        ws.column_dimensions[ws.cell(1, idx).column_letter].width = width


def write_workbook(output, source, main, detail, comparison, review):
    wb = Workbook()
    wb.remove(wb.active)
    wb.properties.title = "全国三甲医院名称标准化与院区拆分"
    wb.properties.subject = "医院主体去重、院区信息拆分和人工复核"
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
        write_frame(ws, frame, fill)

    ws = wb.create_sheet("处理说明")
    ws.sheet_properties.tabColor = "FF808080"
    ws.append(["项目", "内容"])
    for key, value in overview(source, main, detail, comparison, review):
        ws.append([key, value])
    fill = PatternFill("solid", fgColor="FFD9EAD3")
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.fill = fill
        cell.alignment = Alignment(horizontal="center")
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    ws.column_dimensions["A"].width = 24
    ws.column_dimensions["B"].width = 90
    ws.freeze_panes = "A2"

    output.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output)


def validate(output, source_rows):
    from openpyxl import load_workbook

    wb = load_workbook(output, data_only=False, read_only=True)
    required = {"标准化医院名单", "院区明细", "合并对比", "待人工复核", "处理说明"}
    assert required.issubset(wb.sheetnames)
    assert wb["院区明细"].max_row - 1 == source_rows
    assert wb["标准化医院名单"].max_row - 1 < source_rows
    for sheet_name in ("标准化医院名单", "院区明细"):
        ws = wb[sheet_name]
        headers = [cell.value for cell in next(ws.iter_rows(min_row=1, max_row=1))]
        province_idx = headers.index("province")
        blanks = [row[0].row for row in ws.iter_rows(min_row=2) if not text(row[province_idx].value)]
        assert not blanks, f"{sheet_name}省份空白行: {blanks[:20]}"
    errors = []
    formulas = 0
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    formulas += 1
                if cell.value in ERROR_VALUES:
                    errors.append(f"{ws.title}!{cell.coordinate}:{cell.value}")
    assert formulas == 0
    assert not errors, errors
    return {
        "source_rows": source_rows,
        "main_rows": wb["标准化医院名单"].max_row - 1,
        "detail_rows": wb["院区明细"].max_row - 1,
        "comparison_rows": wb["合并对比"].max_row - 1,
        "review_rows": wb["待人工复核"].max_row - 1,
        "province_blanks": 0,
        "formulas": formulas,
        "errors": len(errors),
    }


def run(source, output):
    df = pd.read_excel(source, dtype=str).fillna("")
    expected = {
        "登记号", "审批机关", "candidate_name", "subject_key", "province", "city",
        "district", "地址", "grade", "old_candidate_name", "诊疗科目", "official_url",
    }
    missing = expected.difference(df.columns)
    if missing:
        raise ValueError(f"源文件缺少字段: {', '.join(sorted(missing))}")

    detail = canonicalize(df)
    main = build_main(detail)
    assert detail["province"].ne("").all(), detail.loc[detail["province"].eq(""), "原始医院名称"].tolist()
    assert main["province"].ne("").all(), main.loc[main["province"].eq(""), "candidate_name"].tolist()
    detail = add_subject_urls(detail, main)
    comparison = build_comparison(detail)
    review = build_review(detail)
    write_workbook(output, source, main, detail, comparison, review)
    return validate(output, len(df))


def main():
    parser = argparse.ArgumentParser(description="标准化医院名称并拆分院区信息")
    parser.add_argument("source", nargs="?", default=SOURCE_NAME)
    parser.add_argument("-o", "--output", default=OUTPUT_NAME)
    args = parser.parse_args()
    result = run(Path(args.source), Path(args.output))
    print(result)


if __name__ == "__main__":
    main()
