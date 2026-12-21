# -*- coding: utf-8 -*-
"""SPEC-068 12306 高铁票采集适配器（官方公开接口，只读 GET，无鉴权零密钥）。

先例：SPEC-064 §三 Task1 C 路「12306 官方接口全程实取 [A]」。
合规口径（AC2/AC10）：查询间隔 ≥1.2s（现行 2.2–3.0s）；每日 1 轮（4 触发点当日幂等）；
连续 5 次网络级失败熔断；未开售日期如实记 not_yet，不虚构票价；
不规避反爬——拦截即记录失败，不轮换 UA 池、不破解签名、不代理。

解析器 v2（2026-12-21 扩展⑩，全车种全席别）——原始响应字段：
  [34] train_seat_feature  逐段真实席别码（席别码+标志位成对，段数＝[39] 段数）
  [35]                     逐段计价码（无座段按二等座/硬座计价，故与 [34] 可不同）
  [39] yp_info_new         定长 10 字符/段：席别码 1 + 票价 5（×0.1 元）+ 余票 4
                           （无座段余票取末 3 位，首位为标志位）
  余票状态取该席别对应的余票索引字段（「有」/「无」/数字 ≤20/「候补」）。
v1 缺陷（扩展⑩审计定案）：正则只认字母首段→普速/动集全漏；商务座码误作 P（实为 9）；
  普速席别索引错位（[23]=软卧/[29]=硬座 被标成「动卧/无座」「软卧」）。
"""
import json
import re
import time
import urllib.error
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
PARSER_VERSION = 2

# 席别码 → (席别名, 余票字段索引)。2026-12-21 以 570 行原始响应做计数交叉验证
# （余票计数 ≤20 时与索引字段数值逐行相等、计数 0 时字段为「无」）：
#   O→[30] 二等座 32/32 · M→[31] 一等座 330/330 · 9→[32] 商务座 279/279 · P→[25] 特等座 27/27 ·
#   D→[20] 优选一等座 7/7 · 1→[29] 硬座 · 3→[28] 硬卧 · 4→[23] 软卧 54/63 · 6→[21] 高级软卧 4/4 ·
#   I→[23] 一等卧（D190/D36 余票 12/11 逐行相等）· F→[23] 动卧 · J→[28] 二等卧（软卧/动卧/一等卧共列、
#   硬卧/二等卧共列——12306 页面同列语义＋同车相对价位印证）· A→[21] 高级动卧（计数 0↔「无」）·
#   W→[26] 无座（G1052 段末 066↔「有」；G 车 000↔「无」）
# 未实测码（2 软座/E 二等包座/H 其他）按同列语义给出，遇到时照常落库、以席别名呈现。
SEAT_CODES = {
    "9": ("商务座", 32), "P": ("特等座", 25), "D": ("优选一等座", 20),
    "M": ("一等座", 31), "O": ("二等座", 30),
    "6": ("高级软卧", 21), "A": ("高级动卧", 21),
    "4": ("软卧", 23), "F": ("动卧", 23), "I": ("一等卧", 23),
    "3": ("硬卧", 28), "J": ("二等卧", 28), "E": ("二等包座", 28),
    "2": ("软座", 24), "1": ("硬座", 29), "W": ("无座", 26), "H": ("其他", 22),
}
SEAT_ORDER = ["商务座", "特等座", "优选一等座", "一等座", "二等座", "高级软卧", "高级动卧",
              "软卧", "动卧", "一等卧", "硬卧", "二等卧", "二等包座", "软座", "硬座", "无座", "其他"]
# [34]/[39] 结构不符时的降级口径：只取余票状态、不定价（raw 留档供人工），并以 yp_shape 标记
FALLBACK_IDX = [(32, "商务座"), (25, "特等座"), (31, "一等座"), (30, "二等座"),
                (21, "高级软卧"), (23, "软卧/动卧/一等卧"), (28, "硬卧/二等卧"),
                (29, "硬座"), (26, "无座")]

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


_last_ok_ep = None  # 记住最近成功的端点（粘性）：12306 按日切换活跃端点，旧序每次都先打一个被 302 的端点


def query_od(date, from_code, to_code):
    """单次车次查询：返回 (rows, endpoint)。空列表＝在售窗内无车次（无直达）。

    端点族按「最近成功者优先」回退；重定向（30x）与报错按失败换下一端点，不冒充「无直达」。
    全端点失败抛 RuntimeError——由调用方冷却后重试一次，再败计失败（扩展⑩限流对策：
    2026-12-21 实测查询间隔压到 1.7s 后约 90 次即被间歇 302 拒绝，恢复 3s 量级间隔后正常）。"""
    global _last_ok_ep
    _boot()
    eps = list(QUERY_EPS)
    if _last_ok_ep in eps:
        eps = [_last_ok_ep] + [e for e in eps if e != _last_ok_ep]
    last_err = ""
    for n, ep in enumerate(eps):
        try:
            rows = _query_once(date, from_code, to_code, ep)
            if rows is not None:
                _last_ok_ep = ep
                return rows, ep
            last_err = "%s redirect" % ep
        except urllib.error.HTTPError as e:
            last_err = "%s HTTP %s" % (ep, e.code)
        except Exception as e:
            last_err = "%s %s: %s" % (ep, type(e).__name__, e)
        if n < len(eps) - 1:
            polite_sleep(0.6, 0.4)  # 仅端点回退之间限速；查询间隔由调用方保证
    raise RuntimeError("leftTicket 全端点失败: %s" % last_err)


def _parse_seats(feat, yp, f):
    """[34]+[39] → 席别列表；结构不符时降级取余票状态、不定价。"""
    n = len(yp) // 10
    if n >= 1 and len(yp) % 10 == 0 and len(feat) == 2 * n:
        seats = []
        for k in range(n):
            code = feat[2 * k]
            name, idx = SEAT_CODES.get(code, ("其他", 22))
            price5, cnt = yp[10 * k + 1:10 * k + 6], yp[10 * k + 6:10 * k + 10]
            price = int(price5) / 10.0 if price5.isdigit() else None
            if price is not None and not 1 <= price <= 20000:
                price = None
            seats.append({
                "code": code, "seat": name,
                "avail": f[idx].strip() if idx < len(f) else "",
                "price": price,
                "count": (int(cnt[1:]) if code == "W" else int(cnt)) if cnt.isdigit() else "",
            })
        return seats, "ok"
    seats = [{"code": "", "seat": name,
              "avail": f[i].strip() if i < len(f) else "", "price": None, "count": ""}
             for i, name in FALLBACK_IDX]
    return seats, "unexpected"


def parse_row(raw, from_code, to_code, codemap):
    f = raw.split("|")
    if len(f) < 40:
        return None

    def g(i):
        return f[i].strip() if i < len(f) else ""

    # idx4/idx5 = 车次真实始发站/终点站电报码（走廊级查询的如实标注锚点，2026-12-18 探针裁决）
    org = codemap.get(g(4), codemap.get(from_code, from_code))
    ter = codemap.get(g(5), "")
    seats, shape = _parse_seats(g(34), g(39), f)
    return {
        "train_no": g(2), "service_no": g(3),
        "dept_station": org,
        "arr_station": codemap.get(to_code, to_code),
        "dept_time": g(8), "arr_time": g(9), "duration": g(10),
        "can_buy": g(11), "seats": seats, "yp_shape": shape,
        "train_org": org, "train_ter": ter,
        "raw_price_str": g(39),
    }


def _norm_avail(text):
    t = (text or "").strip()
    if t in ("", "--", "无", "*"):
        return "unavailable"
    if "候补" in t:
        return "standby"
    return "on_sale"


def collect_site_route(site, route, date, codemap):
    """一条路线×一日期 → 记录列表（席别级）；空结果如实记「无直达」。

    日期三态（扩展⑩）：① 早于今日——防御性跳过（12306 对过去日期全端点 302，查询即被计失败）；
    ② 超出预售期（>today+14）——按日历直接记 not_yet，不发请求（旧实现每轮为此多打数百次被拒请求）；
    ③ 在售窗内——实采。"""
    out = []
    today = datetime.now(TZ8).date()
    d = datetime.strptime(date, "%Y-%m-%d").date()
    base = dict(service_name=route.get("label", ""),
                dept_station=route["from"], arr_station=route["to"],
                source_url=BASE + "/otn/leftTicket/init")
    if d < today:
        out.append(make_record(SOURCE_ID, site, route["route_id"], date, state="unavailable",
                               extra_json={"reason": "past_date_skipped"}, **base))
        return out
    if d > today + timedelta(days=PRESALE_DAYS):
        out.append(make_record(SOURCE_ID, site, route["route_id"], date, state="not_yet",
                               extra_json={"reason": "beyond_presale_by_calendar",
                                           "presale_days": PRESALE_DAYS}, **base))
        return out
    rows, ep = query_od(date, route["_fc"], route["_tc"])
    if not rows:
        out.append(make_record(SOURCE_ID, site, route["route_id"], date, state="unavailable",
                               extra_json={"reason": "empty_result", "endpoint": ep}, **base))
        return out
    for raw in rows:
        t = parse_row(raw, route["_fc"], route["_tc"], codemap)
        if not t or not t["service_no"]:
            continue
        seen = set()
        for seat in t["seats"]:
            if seat["avail"] == "":
                continue
            name = seat["seat"]
            if name in seen:  # 同列双席别（如软卧＋动卧同映射 [23]）——以码后缀保键唯一
                name = "%s(%s)" % (name, seat["code"])
            seen.add(name)
            state = _norm_avail(seat["avail"])
            if t["can_buy"] == "IS_TIME_NOT_BUY":  # 开售时点未到（当日 D-14 且未到该站起售时刻）
                state = "not_yet"
            out.append(make_record(
                SOURCE_ID, site, route["route_id"], date,
                service_no=t["service_no"], service_name=route.get("label", ""),
                dept_station=t["dept_station"], arr_station=t["arr_station"],
                dept_time=t["dept_time"], arr_time=t["arr_time"],
                duration=t["duration"], seat_class=name,
                price_cny=seat["price"] if seat["price"] is not None else "",
                state=state, source_url=BASE + "/otn/leftTicket/init",
                extra_json={
                    "seat_code": seat["code"], "avail_raw": seat["avail"],
                    "can_buy": t["can_buy"], "avail_count": seat["count"],
                    "train_org": t["train_org"], "train_ter": t["train_ter"],
                    "yp_shape": t["yp_shape"], "yp_info": t["raw_price_str"],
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
                recs = None
                err = None
                for attempt in (1, 2):
                    try:
                        recs = collect_site_route(site["site"], route, date, codemap_r)
                        err = None
                        break
                    except (RuntimeError, urllib.error.URLError, OSError) as e:
                        err = e
                        log("[rail12306] 查询失败(第 %d 次) %s %s %s: %s%s"
                            % (attempt, route["route_id"], date, type(e).__name__, e,
                               "——冷却 90s 后重试" if attempt == 1 else ""))
                        if attempt == 1:
                            time.sleep(90)  # 限流冷却：被 302 拒绝后给对端恢复窗口，不计入熔断
                if err is not None:
                    fail_pages += 1
                    fail_streak += 1
                    if fail_streak >= 5:
                        raise NetworkAbort("连续 %d 次网络级失败，熔断本轮" % fail_streak)
                    polite_sleep(3.0, 2.0)
                    continue
                records.extend(recs)
                fail_streak = 0
                queries += 1
                polite_sleep(2.2, 0.8)  # 查询间隔 2.2–3.0s（规格下限 1.2s；2026-12-21 实测更快会触发间歇限流）
        log("[rail12306] %s 完成：累计 %d 条记录、查询 %d（失败 %d）"
            % (site["site"], len(records), queries, fail_pages))
    meta = {
        "source_url": BASE + "/otn/leftTicket/init",
        "queries_ok": queries, "queries_fail": fail_pages,
        "queries_total": total_pages, "presale_days": PRESALE_DAYS,
        "parser_version": PARSER_VERSION,
        "seat_codes": {k: v[0] for k, v in SEAT_CODES.items()},
        "seat_index_map": {str(v[1]): v[0] for v in SEAT_CODES.values()},
    }
    return records, meta
