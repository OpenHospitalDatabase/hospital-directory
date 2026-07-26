#!/usr/bin/env python3
"""抓取 99 医院库（yyk.99.com.cn）全国三甲医院清单及简介。

层级：
  /sanjia/                 -> 34 个省级入口
  /sanjia/{province}/      -> 普通省份按城市分组；直辖市/港澳按区县分组（每组列全医院）
  /sanjia/{city}/          -> 按区县分组（用于普通省份的区县归属）
  /{slug}/{id}/jianjie.html -> 名称/别名/等级/类型/性质/电话/地址/简介

产出：
  data/raw/99yyk_cache/                     HTML 缓存（断点续抓）
  data/raw/99yyk_sanjia_hospital_list.json  主清单（省/市/区县归属）
  data/raw/99yyk_sanjia_details.jsonl       每家医院合并记录
  data/working/99医院库-全国三甲医院清单.xlsx

用法：
  python pipelines/legacy/scrape_99yyk_sanjia.py --stage all [--limit 20]
"""

import argparse
import json
import random
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests
from bs4 import BeautifulSoup

BASE = "https://yyk.99.com.cn"
ROOT = Path(__file__).resolve().parents[2]
CACHE_DIR = ROOT / "data" / "raw" / "99yyk_cache"
LIST_JSON = ROOT / "data" / "raw" / "99yyk_sanjia_hospital_list.json"
DETAILS_JSONL = ROOT / "data" / "raw" / "99yyk_sanjia_details.jsonl"
EXCEL_OUT = ROOT / "data" / "working" / "99医院库-全国三甲医院清单.xlsx"

# 省份页即按区县分组的入口（城市 = 省份名）
MUNICIPALITY_SLUGS = {"beijing", "shanghai", "tianjin", "chongqing", "xianggang", "aomen"}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9",
}

_rate_lock = threading.Lock()
_last_request_at = [0.0]
MIN_INTERVAL = 0.22  # 全局限速 ~4.5 req/s


def _throttle():
    with _rate_lock:
        wait = _last_request_at[0] + MIN_INTERVAL - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last_request_at[0] = time.monotonic()
    time.sleep(random.uniform(0, 0.08))


def cache_path(url: str) -> Path:
    slug = url.replace(BASE, "").strip("/").replace("/", "_") or "index"
    return CACHE_DIR / f"{slug}.html"


def fetch(url: str, session: requests.Session, use_cache: bool = True) -> str | None:
    """带缓存与重试的抓取，失败返回 None。"""
    cp = cache_path(url)
    if use_cache and cp.exists() and cp.stat().st_size > 2000:
        return cp.read_text(encoding="utf-8", errors="ignore")
    for attempt in range(3):
        _throttle()
        try:
            resp = session.get(url, headers=HEADERS, timeout=20)
            if resp.status_code == 200:
                resp.encoding = "utf-8"
                html = resp.text
                if len(html) > 2000:
                    cp.parent.mkdir(parents=True, exist_ok=True)
                    cp.write_text(html, encoding="utf-8")
                    return html
                # 异常短页面，视为失败重试
            elif resp.status_code == 404:
                return None
            elif resp.status_code in (403, 429):
                time.sleep(20 * (attempt + 1))
        except requests.RequestException:
            pass
        time.sleep(2 * (attempt + 1))
    print(f"  !! 抓取失败: {url}", file=sys.stderr)
    return None


# ---------------------------------------------------------------- 列表解析

HOSP_HREF = re.compile(r"^(?:https?://yyk\.99\.com\.cn)?/([a-z0-9]+)/(\d+)/$")
SANJIA_HREF = re.compile(r"^(?:https?://yyk\.99\.com\.cn)?/sanjia/([a-z0-9]+)/?$")


def parse_sections(html: str):
    """解析省份页/城市页的分组板块。

    返回 [{name, slug, declared, hospitals: [{slug, id, name}]}]
    """
    soup = BeautifulSoup(html, "lxml")
    sections = []
    for ltop in soup.select("div.province-ltop"):
        h3 = ltop.find("h3")
        if not h3:
            continue
        title = h3.get_text(strip=True)
        m = re.match(r"(.+?)三甲医院大全\((\d+)\)", title)
        if not m:
            continue
        sec_name, declared = m.group(1), int(m.group(2))
        sec_slug = None
        more = ltop.find("a", href=SANJIA_HREF)
        if more:
            sec_slug = SANJIA_HREF.match(more["href"]).group(1)
        hospitals = []
        cont = ltop.find_next_sibling("div", class_="province-cont")
        if cont:
            for a in cont.select("li a[href]"):
                hm = HOSP_HREF.match(a["href"].strip())
                if hm:
                    hospitals.append(
                        {
                            "slug": hm.group(1),
                            "id": hm.group(2),
                            "name": (a.get("title") or a.get_text(strip=True)).strip(),
                        }
                    )
        sections.append(
            {"name": sec_name, "slug": sec_slug, "declared": declared, "hospitals": hospitals}
        )
    return sections


def parse_provinces(html: str):
    """从 /sanjia/ 主页解析省级入口 [(name, slug)]。"""
    soup = BeautifulSoup(html, "lxml")
    seen = {}
    for a in soup.find_all("a", href=SANJIA_HREF):
        name = a.get_text(strip=True)
        slug = SANJIA_HREF.match(a["href"]).group(1)
        if not name or "更多" in name:
            continue
        seen.setdefault(slug, name)
    return list(seen.items())  # [(slug, name)]


def stage_list(session: requests.Session):
    print("== 阶段 1/3：抓取省份页与城市页，构建医院主清单 ==")
    html = fetch(f"{BASE}/sanjia/", session)
    if not html:
        sys.exit("无法抓取 /sanjia/ 主页")
    provinces = parse_provinces(html)
    m = re.search(r"共[^0-9]*(\d+)[^0-9]*家医院", BeautifulSoup(html, "lxml").get_text())
    site_total = int(m.group(1)) if m else None
    print(f"省级入口 {len(provinces)} 个，站点声明总数 {site_total}")

    hospitals = {}  # id -> record（首次出现优先）
    city_pages_to_fetch = []  # (province_name, city_name, city_slug)

    for slug, pname in provinces:
        html = fetch(f"{BASE}/sanjia/{slug}/", session)
        if not html:
            print(f"  !! 省份页失败: {pname}")
            continue
        sections = parse_sections(html)
        is_muni = slug in MUNICIPALITY_SLUGS
        n = 0
        for sec in sections:
            if sec["declared"] != len(sec["hospitals"]):
                print(
                    f"  ?? {pname}/{sec['name']} 声明{sec['declared']} != 实列{len(sec['hospitals'])}"
                )
            for h in sec["hospitals"]:
                n += 1
                if h["id"] in hospitals:
                    continue
                hospitals[h["id"]] = {
                    "id": h["id"],
                    "slug": h["slug"],
                    "list_name": h["name"],
                    "province": pname,
                    "city": pname if is_muni else sec["name"],
                    "district": sec["name"] if is_muni else "",
                    "district_source": "省份页分组" if is_muni else "",
                }
            if not is_muni and sec["slug"] and sec["declared"] > 0:
                city_pages_to_fetch.append((pname, sec["name"], sec["slug"]))
        print(f"  {pname}: 收录 {n} 家（累计去重 {len(hospitals)}）")

    print(f"\n主清单 {len(hospitals)} 家；需抓城市页 {len(city_pages_to_fetch)} 个做区县归属")

    matched = 0
    for i, (pname, cname, cslug) in enumerate(city_pages_to_fetch, 1):
        html = fetch(f"{BASE}/sanjia/{cslug}/", session)
        if not html:
            print(f"  !! 城市页失败: {pname}/{cname}")
            continue
        for sec in parse_sections(html):
            for h in sec["hospitals"]:
                rec = hospitals.get(h["id"])
                if rec is not None and not rec["district"]:
                    rec["district"] = sec["name"]
                    rec["district_source"] = "城市页分组"
                    matched += 1
                elif rec is None:
                    # 城市页出现但省份页没有的医院，补录
                    hospitals[h["id"]] = {
                        "id": h["id"],
                        "slug": h["slug"],
                        "list_name": h["name"],
                        "province": pname,
                        "city": cname,
                        "district": sec["name"],
                        "district_source": "城市页分组",
                    }
        if i % 50 == 0:
            print(f"  城市页进度 {i}/{len(city_pages_to_fetch)}")

    no_district = sum(1 for r in hospitals.values() if not r["district"])
    print(f"区县已归属 {len(hospitals) - no_district}/{len(hospitals)}（待地址兜底 {no_district}）")

    LIST_JSON.parent.mkdir(parents=True, exist_ok=True)
    LIST_JSON.write_text(
        json.dumps(
            {"site_total": site_total, "hospitals": list(hospitals.values())},
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    print(f"主清单已写入 {LIST_JSON}")


# ---------------------------------------------------------------- 详情解析

def parse_jianjie(html: str) -> dict:
    soup = BeautifulSoup(html, "lxml")
    out = {}
    info = soup.select_one("div.info_text")
    if info:
        b = info.find("b")
        if b and b.find("a"):
            out["name"] = b.find("a").get_text(strip=True)
        for cls, key in [("info_txt1", "level"), ("info_txt2", "type"), ("info_txt3", "nature")]:
            el = info.select_one(f"span.{cls}")
            if el:
                out[key] = el.get_text(strip=True)
        for p in info.find_all("p"):
            sp = p.find("span")
            if not sp:
                continue
            label = sp.get_text(strip=True).rstrip("：:")
            val = p.get_text(" ", strip=True)
            val = val.replace(sp.get_text(strip=True), "", 1).strip()
            if "别名" in label:
                out["alias"] = val
            elif "电话" in label:
                out["phone"] = val
    for lt in soup.select("div.left_title"):
        if lt.get_text(strip=True) == "医院介绍":
            cont = lt.find_next_sibling("div", class_="info_cont")
            if cont:
                paras = [p.get_text(strip=True) for p in cont.find_all("p")]
                paras = [p for p in paras if p]
                out["intro"] = "\n".join(paras) if paras else cont.get_text("\n", strip=True)
            break
    infor = soup.select_one("div.infor")
    if infor:
        field_map = {"医院网址": "website", "医院地址": "address", "医院邮件": "email"}
        for li in infor.select("li"):
            sp = li.find("span")
            if not sp:
                continue
            label = sp.get_text(strip=True).rstrip("：:")
            a = li.find("a")
            val = a.get_text(strip=True) if a else ""
            key = field_map.get(label)
            if key and val:
                out[key] = val
    return out


def stage_details(session: requests.Session, limit: int | None = None):
    print("== 阶段 2/3：抓取医院简介页 ==")
    data = json.loads(LIST_JSON.read_text(encoding="utf-8"))
    hospitals = data["hospitals"]
    done_ids = set()
    if DETAILS_JSONL.exists():
        with DETAILS_JSONL.open(encoding="utf-8") as f:
            for line in f:
                try:
                    done_ids.add(json.loads(line)["id"])
                except (json.JSONDecodeError, KeyError):
                    pass
    todo = [h for h in hospitals if h["id"] not in done_ids]
    if limit:
        todo = todo[:limit]
    print(f"总 {len(hospitals)} 家，已完成 {len(done_ids)}，本次待抓 {len(todo)}")
    if not todo:
        return

    write_lock = threading.Lock()
    counter = {"n": 0, "fail": 0}

    def worker(rec):
        url = f"{BASE}/{rec['slug']}/{rec['id']}/jianjie.html"
        html = fetch(url, session)
        detail = parse_jianjie(html) if html else {}
        row = dict(rec)
        row["detail_url"] = url
        row["fetch_ok"] = bool(html)
        row.update(detail)
        with write_lock:
            with DETAILS_JSONL.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            counter["n"] += 1
            if not html:
                counter["fail"] += 1
            if counter["n"] % 100 == 0:
                print(f"  详情进度 {counter['n']}/{len(todo)}（失败 {counter['fail']}）")
        return rec["id"]

    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(worker, rec) for rec in todo]
        for fut in as_completed(futures):
            fut.result()
    print(f"本次完成 {counter['n']}，失败 {counter['fail']}")


# ---------------------------------------------------------------- 导出

DISTRICT_RE = re.compile(r"([一-龥]{1,10}?(?:区|县|旗|盟|市))")


def district_from_address(address: str, province: str, city: str) -> str:
    """从地址中解析区县（去掉省市前缀后取第一个 区/县/旗/市 单位）。"""
    if not address:
        return ""
    s = address
    for prefix in (province, province.rstrip("省市"), city, city.rstrip("市")):
        if prefix and s.startswith(prefix):
            s = s[len(prefix):]
    s = s.lstrip("省市")
    m = DISTRICT_RE.search(s[:20])
    if m:
        d = m.group(1)
        if d != city and len(d) >= 2:
            return d
    return ""


def stage_export():
    print("== 阶段 3/3：合并导出 Excel ==")
    import pandas as pd
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

    rows = {}
    with DETAILS_JSONL.open(encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line)
            rows[rec["id"]] = rec  # 后写覆盖先写，保留最新
    records = []
    for rec in rows.values():
        district = rec.get("district", "")
        dsource = rec.get("district_source", "")
        if not district:
            district = district_from_address(
                rec.get("address", ""), rec.get("province", ""), rec.get("city", "")
            )
            dsource = "地址解析" if district else ""
        intro = (rec.get("intro") or "").strip()
        if len(intro) > 32000:
            intro = intro[:32000] + "…[截断]"
        records.append(
            {
                "名称": rec.get("name") or rec.get("list_name"),
                "别名": rec.get("alias", ""),
                "省份": rec.get("province", ""),
                "城市": rec.get("city", ""),
                "区县": district,
                "等级": rec.get("level", ""),
                "类型": rec.get("type", ""),
                "性质": rec.get("nature", ""),
                "地址": rec.get("address", ""),
                "电话": rec.get("phone", ""),
                "官网": rec.get("website", ""),
                "简介": intro,
                "医院ID": rec.get("id", ""),
                "详情页": rec.get("detail_url", ""),
                "区县来源": dsource,
                "抓取成功": "是" if rec.get("fetch_ok") else "否",
            }
        )
    df = pd.DataFrame(records)
    df = df.sort_values(["省份", "城市", "区县", "名称"], kind="stable").reset_index(drop=True)
    for col in df.columns:
        if df[col].dtype == object:
            df[col] = df[col].map(
                lambda v: ILLEGAL_CHARACTERS_RE.sub("", v) if isinstance(v, str) else v
            )
    with pd.ExcelWriter(EXCEL_OUT, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="三甲医院清单")
        ws = writer.sheets["三甲医院清单"]
        widths = {"A": 34, "B": 30, "C": 10, "D": 12, "E": 12, "F": 10, "G": 12, "H": 8,
                  "I": 40, "J": 30, "K": 24, "L": 60, "M": 10, "N": 44, "O": 12, "P": 10}
        for col, w in widths.items():
            ws.column_dimensions[col].width = w
    print(f"导出 {len(df)} 行 -> {EXCEL_OUT}")
    print("\n各省份数量：")
    print(df["省份"].value_counts().to_string())
    print(f"\n无区县: {(df['区县'] == '').sum()}，无别名: {(df['别名'] == '').sum()}，"
          f"无简介: {(df['简介'] == '').sum()}，抓取失败: {(df['抓取成功'] == '否').sum()}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["all", "list", "details", "export"], default="all")
    ap.add_argument("--limit", type=int, help="details 阶段最多抓取 N 家（测试用）")
    args = ap.parse_args()
    session = requests.Session()
    if args.stage in ("all", "list"):
        stage_list(session)
    if args.stage in ("all", "details"):
        stage_details(session, args.limit)
    if args.stage in ("all", "export"):
        stage_export()


if __name__ == "__main__":
    main()
