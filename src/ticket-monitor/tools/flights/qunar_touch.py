# -*- coding: utf-8 -*-
"""机票源：去哪儿 touch 端（候选端点族；无公开文档，逐个探测）。

2026-12-18 实测：lowestflightprice 候补端点 404（页面 404 壳＝服务可达、端点不在）。
同红线：不规避反爬，探测失败如实留痕。
"""
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ._helper import collect_with_probe  # noqa: E402

SOURCE_ID = "qunar_touch"
CANDIDATES = [
    ("https://touch.qunar.com/api/domestic/lowestflightprice"
     "?departureCity={from_iata}&arrivalCity={to_iata}&deptDate={date}",
     "https://touch.qunar.com/"),
    ("https://touch.qunar.com/api/domestic/wbdflightlist"
     "?departureCity={from_iata}&arrivalCity={to_iata}&departureDate={date}",
     "https://touch.qunar.com/"),
]
REFERER = "https://touch.qunar.com/"


def _parse(route, date, body):
    try:
        obj = json.loads(body)
    except Exception:
        return None
    # 未知 schema：能找到 ≤20000 的最低价数字才采（结构化字段留快照人工核对）
    def walk(v):
        if isinstance(v, (int, float)) and 50 < v < 20000:
            return v
        if isinstance(v, dict):
            for k in ("price", "lowestPrice", "minPrice", "min_price"):
                if k in v and isinstance(v[k], (int, float)) and 50 < v[k] < 20000:
                    return v[k]
            for x in v.values():
                r = walk(x)
                if r is not None:
                    return r
        if isinstance(v, list):
            for x in v:
                r = walk(x)
                if r is not None:
                    return r
        return None
    p = walk(obj)
    if p is not None:
        return ("", p, route.get("from_city", ""), route.get("to_city", ""), "")
    return None


def collect(air_routes, dates):
    return collect_with_probe(
        SOURCE_ID, air_routes, dates,
        candidates=CANDIDATES,
        parse_fn=_parse,
    )
