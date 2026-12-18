# -*- coding: utf-8 -*-
"""机票源通用采集流程：首轮探针一次 → ok 则逐路线解析 / 否则全路线 blocked 留痕。

诚实语义（AC4）：每源独立成败；blocked 原因（HTTP 码/whaleguard/不可达）逐源留痕；
页面与快照不虚构价格。parse_fn(route, date, body) 返回 (service_no, price, dept, arr, dept_time) 或 None。
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import make_record  # noqa: E402
from ._http import probe_get  # noqa: E402


def collect_with_probe(source_id, air_routes, dates, candidates, parse_fn):
    """candidates: [(url_template, referer)]——url_template 支持 {from_iata}/{to_iata}/{date}。

    返回 (records, meta, raws)。探针取第一条路线第一个日期作代表样本。
    """
    records = []
    raws = {}
    if not air_routes:
        return records, {"note": "no air routes"}, raws
    site, route = air_routes[0]
    date = dates[0]
    probe = {"verdict": "unreachable", "status": 0, "body": ""}
    for tpl, referer in candidates:
        url = tpl.format(from_iata=route.get("iata_from", ""),
                         to_iata=route.get("iata_to", ""),
                         date=date)
        r = probe_get(url, referer=referer)
        probe = r
        raws["probe_response.txt"] = "url=%s\nstatus=%s\nverdict=%s\nbody[:2000]=%s" % (
            url, r["status"], r["verdict"], r["body"][:2000])
        if r["verdict"] == "ok" and parse_fn is not None:
            break
    if probe["verdict"] == "ok" and parse_fn is not None:
        parsed_count = 0
        for site, route in air_routes:
            for date in dates:
                url = candidates[0][0].format(from_iata=route.get("iata_from", ""),
                                              to_iata=route.get("iata_to", ""),
                                              date=date)
                r = probe_get(url, referer=candidates[0][1])
                got = parse_fn(route, date, r["body"]) if r["verdict"] == "ok" else None
                if got:
                    service_no, price, dept, arr, dtime = got
                    records.append(make_record(
                        source_id, site, route["route_id"], date,
                        service_no=service_no, service_name=route.get("label", ""),
                        dept_station=dept, arr_station=arr, dept_time=dtime,
                        price_cny=price, state="on_sale",
                        source_url=url, extra_json={"via": "parse_fn"},
                    ))
                    parsed_count += 1
                else:
                    records.append(make_record(
                        source_id, site, route["route_id"], date,
                        service_name=route.get("label", ""),
                        state="source_blocked",
                        source_url=url,
                        extra_json={"reason": "unparsed_response",
                                    "http_status": r["status"]},
                    ))
                raws.setdefault("sample_route_response.txt",
                                "url=%s\n%s" % (url, r["body"][:4000]))
        meta = {"probe": {"verdict": "ok", "status": probe["status"]},
                "parsed_routes": parsed_count,
                "routes_total": len(air_routes) * len(dates)}
        return records, meta, raws
    # 探针未通过——全部路线×日期记 blocked，证据留痕（不轰炸重试）
    for site, route in air_routes:
        for date in dates:
            records.append(make_record(
                source_id, site, route["route_id"], date,
                service_name=route.get("label", ""),
                state="source_blocked",
                source_url=candidates[0][0].format(
                    from_iata=route.get("iata_from", ""),
                    to_iata=route.get("iata_to", ""), date=date),
                extra_json={"reason": probe["verdict"],
                            "http_status": probe["status"]},
            ))
    meta = {"probe": {"verdict": probe["verdict"], "status": probe["status"],
                      "candidates_tried": len(candidates)},
            "routes_total": len(air_routes) * len(dates)}
    return records, meta, raws
