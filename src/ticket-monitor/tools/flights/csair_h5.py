# -*- coding: utf-8 -*-
"""机票源：南航官方 H5（广州枢纽主承运航司；候选端点族，无公开文档逐个探测）。

探测通过且能解析最低价才采；否则如实 blocked/unparsed。不登录、零密钥。
"""
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ._helper import collect_with_probe  # noqa: E402

SOURCE_ID = "csair_h5"
CANDIDATES = [
    ("https://www.csair.com/cainiao/lowprice/{from_iata}/{to_iata}/{date}",
     "https://www.csair.com/"),
    ("https://www.csair.com/cn/tobook/flight/search?dcity={from_iata}&acity={to_iata}&ddate={date}",
     "https://www.csair.com/"),
]


def _parse(route, date, body):
    try:
        obj = json.loads(body)
    except Exception:
        return None  # 官方页多为 HTML，非 JSON 不硬解析

    def walk(v):
        if isinstance(v, (int, float)) and 50 < v < 20000:
            return v
        if isinstance(v, dict):
            for k in ("price", "minPrice", "lowestPrice", "fare"):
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
