# -*- coding: utf-8 -*-
"""SPEC-068 12306 高铁票采集适配器（官方公开接口，只读 GET，无鉴权零密钥）。

先例：SPEC-064 §三 Task1 C 路「12306 官方接口全程实取 [A]」。
合规口径（AC2/AC10）：限速 ≥1.2s/查询；每日 1 轮（4 触发点当日幂等）；
连续 5 次网络级失败熔断；未开售日期如实记 not_yet，不虚构票价；
不规避反爬——拦截即记录失败，不轮换 UA 池、不破解签名、不代理。

字段映射为 2026-12-18 首轮实采探针校验（.tmp/tm/probe1~5，G696/G408/G1554/
G2078/G942/Z168 真实响应交叉验证：席别索引 30/31/32 与价格串 M/O 段计数一致）。
"""
import json
import re
import time
import urllib.parse
import urllib.request
import http.cookiejar
from datetime import datetime, timedelta
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    NetworkAbort, SelfCheckError, make_record, now_iso, polite_sleep, TZ8,
)

SOURCE_ID = "rail12306"
BASE = "https://kyfw.12306.cn"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
# leftTicket 查询端点族——12306 按负载动态切换，逐个回退（302/报错即下一个）
QUERY_EPS = ["queryZ", "queryG", "query", "queryA", "queryC", "queryF", "queryE", "queryD"]
# 官方 15 天预售含乘车当天 → today+14 为最后一日（project-context §11.11 开售日历口径）
PRESALE_DAYS = 14

# 席别字段索引（探针校验：26=硬座〔普速〕/无座〔高铁〕共用位，23=动卧/无座计数位）
SEAT_IDX = [
    (32, "商务座"), (31, "一等座"), (30, "二等座"),
    (29, "软卧"), (28, "硬卧"), (27, "动卧"),
    (26, "硬座/无座"), (23, "动卧/无座"),
]
# 价格串（idx39）字母 → 席别；仅 G/D 车字母段格式，普速纯数字段不解析（留 raw）
PRICE_LETTER = {"O": "二等座", "M": "一等座", "P": "商务座", "F": "动卧", "W": "无座"}

_cj = http.cookiejar.CookieJar()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """不跟随 30x——被拒查询即刻短路，不拉回重定向整页（礼貌采集＋提速）。"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_opener = urllib.request.build_opener(
    urllib.request.HTTPCookieProcessor(_cj), _NoRedirect)
_booted = False


def _get(url, referer=None, timeout=15):
    hdr = {"User-Agent": UA, "Accept": "*/*", "Accept-Language": "zh-CN,zh;q=0.9"}
    if referer:
        hdr["Referer"] = referer
    req = urllib.request.Request(url, headers=hdr)
    with _opener.open(req, timeout=timeout) as r:
        return r.getcode(), r.read()


def _boot():
    """cookie bootstrap：访问 leftTicket/init 拿会话 cookie（公开页常规访问形态）。"""
    global _booted
    if not _booted:
        _get(BASE + "/otn/leftTicket/init", referer=BASE + "/otn/")
        _booted = True


def load_station_codes(data_dir: Path):
    """中文名→电报码：官方 station_name.js，本地缓存 30 天。"""
    cache = Path(data_dir) / "station_codes.json"
    if cache.is_file():
        obj = json.loads(cache.read_text(encoding="utf-8"))
        age = datetime.now(TZ8) - datetime.strptime(
            obj["fetched_at"][:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=TZ8)
        if age < timedelta(days=30) and obj.get("count", 0) >= 100:
            return obj["codes"]
    _boot()
    code, raw = _get(BASE + "/otn/resources/js/framework/station_name.js")
    text = raw.decode("utf-8", errors="replace")
    codes = {}
    for m in re.finditer(r"@([^|]+)\|([^|]+)\|([A-Z]+)\|", text):
        codes[m.group(2)] = m.group(3)  # 中文名 → 电报码
    if len(codes) < 100:
        raise SelfCheckError("station_name.js 解析条数异常: %d" % len(codes))
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({
        "fetched_at": now_iso(),
        "source_url": BASE + "/otn/resources/js/framework/station_name.js",
        "count": len(codes), "codes": codes,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    return codes


def _query_once(date, from_code, to_code, ep):
    qs = urllib.parse.urlencode({
        "leftTicketDTO.train_date": date,
        "leftTicketDTO.from_station": from_code,
        "leftTicketDTO.to_station": to_code,
        "purpose_codes": "ADULT",
    })
    url = "%s/otn/leftTicket/%s?%s" % (BASE, ep, qs)
    code, raw = _get(url, referer=BASE + "/otn/leftTicket/init")
    if code in (301, 302, 303, 307):
        return None
    obj = json.loads(raw.decode("utf-8-sig", errors="replace"))
    return (obj.get("data") or {}).get("result") or []


def query_od(date, from_code, to_code, beyond_presale=False):
    """单次车次查询：返回 (rows, endpoint)。

    超预售期日期只试单端点（12306 对超窗日期全族拒绝，探针实证）；
    失败返回 (None, ep)——由调用方记 not_yet（区别于 in-window 空结果=无直达）。
    """
    _boot()
    eps = QUERY_EPS[:1] if beyond_presale else QUERY_EPS
    last_err = ""
    for ep in eps:
        try:
            rows = _query_once(date, from_code, to_code, ep)
            return rows or [], ep
        except urllib.error.HTTPError as e:
            last_err = "%s HTTP %s" % (ep, e.code)
        except Exception as e:
            last_err = "%s %s: %s" % (ep, type(e).__name__, e)
        polite_sleep(0.6, 0.4)
    if beyond_presale:
        return None, last_err
    raise RuntimeError("leftTicket 全端点失败: %s" % last_err)


def parse_row(raw, from_code, to_code, codemap):
    f = raw.split("|")
    if len(f) < 40:
        return None

    def g(i):
        return f[i].strip() if i < len(f) else ""

    seats = [(name, g(idx)) for idx, name in SEAT_IDX]
    prices = _parse_price_str(g(39))
    # idx4/idx5 = 车次真实始发站/终点站电报码（走廊级查询的如实标注锚点，2026-12-18 探针裁决）
    org = codemap.get(g(4), codemap.get(from_code, from_code))
    ter = codemap.get(g(5), "")
    return {
        "train_no": g(2), "service_no": g(3),
        "dept_station": org,
        "arr_station": codemap.get(to_code, to_code),
        "dept_time": g(8), "arr_time": g(9), "duration": g(10),
        "can_buy": g(11), "seats": seats, "prices": prices,
        "train_org": org, "train_ter": ter,
        "raw_price_str": g(39),
    }


def _parse_price_str(s):
    """idx39 价格串：G/D 车为 <字母><7位价×1000><计数> 段（探针交叉验证）；
    每字母取首现段；普速纯数字串不解析（返回 {}，raw 留档）。"""
    out = {}
    for m in re.finditer(r"([A-Z])(\d{7})(\d{1,3})", s or ""):
        letter, digits, cnt = m.group(1), m.group(2), m.group(3)
        if letter in PRICE_LETTER and letter not in out:
            try:
                price = int(digits) / 1000.0
                if 20 <= price <= 6000:
                    out[letter] = {"seat": PRICE_LETTER[letter],
                                   "price": price, "count": int(cnt)}
            except ValueError:
                continue
    return out


def _norm_avail(text):
    t = (text or "").strip()
    if t in ("", "--", "无"):
        return "unavailable"
    if "候补" in t:
        return "standby"
    return "on_sale"


def collect_site_route(site, route, date, codemap):
    """一条路线×一日期 → 记录列表（席别级）；空结果按未开售/无直达二分如实记态。"""
    out = []
    today = datetime.now(TZ8).date()
    beyond = datetime.strptime(date, "%Y-%m-%d").date() > today + timedelta(days=PRESALE_DAYS)
    rows, ep = query_od(date, route["_fc"], route["_tc"], beyond_presale=beyond)
    polite_sleep(0.3, 0.3) if (rows is None) else polite_sleep()
    if rows is None:
        # 超预售期且单端点试探被拒——未开售如实记录（不虚构票价）
        out.append(make_record(
            SOURCE_ID, site, route["route_id"], date,
            service_name=route.get("label", ""),
            dept_station=route["from"], arr_station=route["to"],
            state="not_yet", source_url=BASE + "/otn/leftTicket/init",
            extra_json={"reason": "beyond_presale_query_rejected", "endpoint": ep},
        ))
        return out
    if not rows:
        state = "not_yet" if beyond else "unavailable"
        out.append(make_record(
            SOURCE_ID, site, route["route_id"], date,
            service_name=route.get("label", ""),
            dept_station=route["from"], arr_station=route["to"],
            state=state, source_url=BASE + "/otn/leftTicket/init",
            extra_json={"reason": "empty_result", "beyond_presale": beyond,
                        "endpoint": ep},
        ))
        return out
    for raw in rows:
        t = parse_row(raw, route["_fc"], route["_tc"], codemap)
        if not t or not t["service_no"]:
            continue
        for seat, avail in t["seats"]:
            if avail == "":
                continue
            state = _norm_avail(avail)
            if t["can_buy"] == "IS_TIME_NOT_BUY" or beyond:
                state = "not_yet"
            price = ""
            for info in t["prices"].values():
                if info["seat"] == seat:
                    price = info["price"]
                    break
            out.append(make_record(
                SOURCE_ID, site, route["route_id"], date,
                service_no=t["service_no"], service_name=route.get("label", ""),
                dept_station=t["dept_station"], arr_station=t["arr_station"],
                dept_time=t["dept_time"], arr_time=t["arr_time"],
                duration=t["duration"], seat_class=seat, price_cny=price,
                state=state, source_url=BASE + "/otn/leftTicket/init",
                extra_json={
                    "avail_raw": avail, "can_buy": t["can_buy"],
                    "avail_count": next((i["count"] for i in t["prices"].values()
                                         if i["seat"] == seat), ""),
                    "train_org": t["train_org"], "train_ter": t["train_ter"],
                    "raw_price_str": t["raw_price_str"][:120],
                },
            ))
    return out


def collect_all(sites_cfg, data_dir, log=print):
    """主入口：遍历 sites.json 全部 rail 路线 → 记录列表。

    返回 (records, meta_extra)。连续 5 次网络级失败熔断本轮（AC9）。
    """
    codemap = load_station_codes(data_dir)
    # 解析层全部按电报码查名（idx4/查询回显均为电报码）——传反向表（2026-12-18 修复：此前误传正向表致站名落库为电报码）
    codemap_r = {v: k for k, v in codemap.items()}
    records = []
    queries = fail_pages = total_pages = 0
    fail_streak = 0
    for site in sites_cfg["sites"]:
        if not site.get("enabled", True):
            continue
        dates = sites_cfg["defaults"]["all_dates"]
        for route in site.get("routes", []):
            if route.get("type") != "rail":
                continue
            route["_fc"] = codemap.get(route["from"])
            route["_tc"] = codemap.get(route["to"])
            if not route["_fc"] or not route["_tc"]:
                raise SelfCheckError("站名无电报码: %s→%s (%s)"
                                     % (route["from"], route["to"], route["route_id"]))
            for date in route.get("dates", dates):
                total_pages += 1
                try:
                    recs = collect_site_route(site["site"], route, date, codemap_r)
                    records.extend(recs)
                    fail_streak = 0
                except (RuntimeError, urllib.error.URLError, OSError) as e:
                    fail_pages += 1
                    fail_streak += 1
                    log("[rail12306] 查询失败 %s %s %s: %s"
                        % (route["route_id"], date, type(e).__name__, e))
                    if fail_streak >= 5:
                        raise NetworkAbort("连续 %d 次网络级失败，熔断本轮" % fail_streak)
                    polite_sleep(3.0, 2.0)
                    continue
                queries += 1
                polite_sleep()
    meta = {
        "source_url": BASE + "/otn/leftTicket/init",
        "queries_ok": queries, "queries_fail": fail_pages,
        "queries_total": total_pages, "presale_days": PRESALE_DAYS,
        "seat_index_map": {str(i): n for i, n in SEAT_IDX},
        "price_letter_map": PRICE_LETTER,
    }
    return records, meta
