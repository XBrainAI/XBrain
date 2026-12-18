# -*- coding: utf-8 -*-
"""机票源：携程 lowestPrice 日历接口。

已知受阻先例：2026-12-17 SPEC-064 调研期 432 whaleguard；2026-12-18 本会话实测同 432。
保留适配器的价值＝受阻态可见化（K4 核验点裁定项）：源恢复可用时自动开始采集，
受阻时页面与快照如实显示原因。不规避反爬（不换 UA 池、不破解 whaleguard）。
"""
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ._helper import collect_with_probe  # noqa: E402

SOURCE_ID = "ctrip_lowest"
URL_TPL = ("https://flights.ctrip.com/itinerary/api/12808/lowestPrice"
           "?flightWay=Oneway&dcity={from_iata}&acity={to_iata}&direct=false")
REFERER = "https://flights.ctrip.com/"


def _parse(route, date, body):
    """返回 (service_no, price, dept, arr, dept_time) 或 None。"""
    try:
        obj = json.loads(body)
    except Exception:
        return None
    data = obj.get("data") or {}
    val = data.get(date)
    if isinstance(val, (int, float)) and 50 < val < 20000:
        return ("", val, route.get("from_city", ""), route.get("to_city", ""), "")
    return None


def collect(air_routes, dates):
    return collect_with_probe(
        SOURCE_ID, air_routes, dates,
        candidates=[(URL_TPL, REFERER)],
        parse_fn=_parse,
    )
