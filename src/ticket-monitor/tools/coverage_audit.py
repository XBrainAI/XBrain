# -*- coding: utf-8 -*-
"""SPEC-068 采集覆盖审计（只读·离线·零网络）。

回答五问（km 2026-12-19/12-21「复核采集覆盖情况」指令的常备工具）：
① 路线×日期矩阵有无静默缺口——每个查询点要么有记录、要么有显式留痕；
② 票价解析覆盖——哪些车次有席别状态却无票价（按车种 G/D/C/Z/T/K/N/V…分组）；
③ 站内 #transport 提到的车次是否都落在监测库现值里（页内车次 × 监测库对照）；
④ 重点车次（sites.json key_trains）在图性——按运行槽位并轨（调图期间 12306 替换车次号不影响判定）；
⑤ 调图改号——参考周内同一车换号的规模与重点车次的新旧号对照。

数据源：sites.json、data/records-all.jsonl、四季景点/<站>/index.html#transport。
用法：python tools/coverage_audit.py [--site 站名] [--verbose]   （日期口径取 INDEX-STAMP 的上一成功轮参考日）
退出码：恒 0（审计是呈报不是门禁；结论由人判读）。
"""
import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import TZ8, apply_dates  # noqa: E402
from index_db import load_latest  # noqa: E402
from report import route_slots  # noqa: E402

MONITOR_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = MONITOR_ROOT.parent.parent
PRESALE_DAYS = 14

# 页内车次记号：G/D/C/Z/T/K/S/V/L/Y + 1~4 位数字；排除航班号/机型（前导数字或航司代码）
TRAIN_RE = re.compile(r"(?<![A-Za-z0-9])([GDCZTKSVLY])(\d{1,4})(?![0-9A-Za-z])")
FLIGHT_HINT = re.compile(r"航班|机型|空客|波音|九元|春秋|川航|海航|东航|南航|国航|厦航|航司|执飞|开航|直飞")
AIRPORT_HINT = re.compile(r"(白云|宝安|萧山|虹桥|浦东|首都|大兴|天府|双流|咸阳|禄口|新桥|长乐|高崎|地窝堡|周水子|遥墙|吴圩|两江|龙洞堡|长水|美兰|凤凰|机场|航站楼)\s*$")
TRAIN_HINT = re.compile(r"车次|高铁|动车|直达|夜车|动卧|卧铺|始发|终到|发车|开车|候补|开行|开售|\d{1,2}:\d{2}")


def transport_text(site_dir):
    """取 <details id="transport"> 折叠块纯文本（标签替换为空格）。"""
    p = REPO_ROOT / "四季景点" / site_dir / "index.html"
    if not p.is_file():
        return ""
    t = p.read_text(encoding="utf-8")
    i = t.find('id="transport"')
    if i < 0:
        return ""
    seg = t[i:]
    j = seg.find("</details>")
    seg = seg[:j] if j > 0 else seg
    return re.sub(r"<[^>]+>", " ", seg)


def classify_token(token, before, after):
    """train / noise / ambiguous 三分（1~2 位数字记号易与行程日 D1、航站楼 T2、公路 G4 混淆）。

    D+单位数恒为存疑（行程日标签 D1~D9 极常见，现行图无单位数 D 车）；T/K+单位数无车次语境即存疑；
    紧跟机场/航站楼名的记号（白云 T2）为噪声。"""
    if FLIGHT_HINT.search(before[-18:]) or FLIGHT_HINT.search(after[:10]):
        return "noise"
    if AIRPORT_HINT.search(before[-8:]):
        return "noise"
    digits = token[1:]
    if len(digits) >= 3:
        return "train"
    if token[0] == "D":
        return "ambiguous"
    if TRAIN_HINT.search(before[-24:]) or TRAIN_HINT.search(after[:24]):
        return "train"
    return "ambiguous"


def page_tokens(text):
    """页内车次记号 → {token: 首见上下文}（按类别分桶）。"""
    out = {"train": {}, "ambiguous": {}, "noise": set()}
    for m in TRAIN_RE.finditer(text):
        tok = m.group(1) + m.group(2)
        if tok in out["train"] or tok in out["ambiguous"]:
            continue
        before, after = text[max(0, m.start() - 28):m.start()], text[m.end():m.end() + 28]
        kind = classify_token(tok, before, after)
        if kind == "noise":
            out["noise"].add(tok)
        else:
            out[kind][tok] = re.sub(r"\s+", " ", "…" + before + tok + after + "…")
    return out


def in_window(date, today):
    try:
        return datetime.strptime(date, "%Y-%m-%d").date() <= today + timedelta(days=PRESALE_DAYS)
    except ValueError:
        return False


def audit(cfg, latest, today, only_site=None, verbose=False):
    R = {"gaps": [], "zero_trains": [], "price_by_prefix": {}, "seat_rows": {},
         "key_missing": [], "key_partial": [], "key_renamed": [], "renamed": 0, "sites": {}}
    by_site_route_date = defaultdict(list)
    for key, rec in latest.items():
        by_site_route_date[(key[0], key[1], key[2])].append(rec)
    prefix_stat = defaultdict(lambda: {"trains": set(), "unpriced": set(), "seat_rows": 0, "priced": 0})
    seat_stat = defaultdict(lambda: [0, 0])
    for s in cfg["sites"]:
        site = s["site"]
        if only_site and site != only_site:
            continue
        info = {"rail": 0, "air": 0, "matrix_gaps": 0, "zero": [], "page": None}
        renamed = 0
        site_trains = set()
        route_trains = defaultdict(set)
        route_day = defaultdict(lambda: defaultdict(set))
        ref = set(cfg["defaults"].get("ref_dates", []))
        for r in s["routes"]:
            for date in cfg["defaults"]["all_dates"]:
                recs = by_site_route_date.get((site, r["route_id"], date), [])
                if not recs:
                    info["matrix_gaps"] += 1
                    R["gaps"].append((site, r["route_id"], date))
                    continue
                if r["type"] == "air":
                    info["air"] += 1
                    continue
                info["rail"] += 1
                svc = defaultdict(list)
                for rec in recs:
                    if rec.get("service_no"):
                        svc[rec["service_no"]].append(rec)
                if not svc and in_window(date, today):
                    info["zero"].append((r["route_id"], date, recs[0]["state"],
                                         (recs[0].get("extra_json") or "")[:60]))
                for no, rows in svc.items():
                    site_trains.add(no)
                    route_trains[r["route_id"]].add(no)
                    route_day[r["route_id"]][date].add(no)
                    p = no[0]
                    st = prefix_stat[p]
                    st["trains"].add((site, r["route_id"], no))
                    priced = False
                    for rec in rows:
                        sc, has = rec.get("seat_class") or "", rec.get("price_cny") not in ("", None)
                        is_hsr = p in "GDC"
                        seat_stat[(sc, "GD/C" if is_hsr else p)][0] += 1
                        if has:
                            seat_stat[(sc, "GD/C" if is_hsr else p)][1] += 1
                        if rec.get("state") in ("on_sale", "standby") and rec.get("price_cny") not in ("", None):
                            st["seat_rows"] += 1
                            st["priced"] += 1
                            priced = True
                        elif rec.get("state") in ("on_sale", "standby"):
                            st["seat_rows"] += 1
                    if not priced:
                        st["unpriced"].add((site, r["route_id"], no))
            # 重点车次在图性（按运行槽位：调图期间车次号被替换不影响判定——report.route_slots）
            if r["type"] != "air":
                _slots, _ = route_slots({date: by_site_route_date.get((site, r["route_id"], date), [])
                                         for date in cfg["defaults"]["all_dates"]})
                renamed += sum(1 for sl in _slots if len(sl["nos"]) > 1)
                for kt in r.get("key_trains") or []:
                    hit = next((sl for sl in _slots if kt in sl["nos"]), None)
                    if hit is None:
                        elsewhere = [rid for rid, nos in route_trains.items() if kt in nos]
                        R["key_missing"].append((site, r["route_id"], kt,
                                                 "站内他路线命中:" + "/".join(elsewhere) if elsewhere else "全站未命中"))
                        continue
                    first = {}
                    for d in sorted(hit["by_date"]):
                        first.setdefault(hit["by_date"][d], d)
                    alt = [(no, d) for no, d in first.items() if no != kt]
                    note = ("%s 起 → %s" % (alt[0][1][5:], alt[0][0])) if alt else ""
                    days = sum(1 for d in ref if d in hit["by_date"])
                    if days < len(ref):
                        R["key_partial"].append((site, r["route_id"], kt, "参考周 %d/%d 天开行%s"
                                                 % (days, len(ref), ("；改号 " + note) if note else "")))
                    elif note:
                        R["key_renamed"].append((site, r["route_id"], kt, note))
        info["renamed"] = renamed
        R["renamed"] += renamed
        info["zero"] = info["zero"]
        R["zero_trains"].extend((site,) + z for z in info["zero"])
        if s.get("dir"):
            toks = page_tokens(transport_text(s["dir"]))
            unc = {t: c for t, c in toks["train"].items() if t not in site_trains}
            amb = {t: c for t, c in toks["ambiguous"].items() if t not in site_trains}
            info["page"] = {"train": len(toks["train"]), "covered": len(toks["train"]) - len(unc),
                            "uncovered": unc, "ambiguous": amb}
        R["sites"][site] = info
    for p, st in prefix_stat.items():
        R["price_by_prefix"][p] = {"trains": len(st["trains"]), "unpriced": len(st["unpriced"]),
                                   "seat_rows": st["seat_rows"], "priced": st["priced"],
                                   "unpriced_list": sorted(st["unpriced"]) if verbose else sorted(st["unpriced"])[:6]}
    R["seat_rows"] = {"%s|%s" % k: v for k, v in sorted(seat_stat.items())}
    return R


def main():
    for stream in (sys.stdout, sys.stderr):  # Windows 控制台默认 GBK，遇 ⇄/▸ 等字符会抛 UnicodeEncodeError
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--site")
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args()
    cfg = json.loads((MONITOR_ROOT / "sites.json").read_text(encoding="utf-8"))
    if "ref_dates" not in cfg["defaults"]:  # 与页面同口径：取上一成功轮的参考日
        try:
            stamp = json.loads((MONITOR_ROOT / "data" / "INDEX-STAMP.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            stamp = {}
        apply_dates(cfg, stamp.get("ref_dates"))
    latest = load_latest(MONITOR_ROOT)
    today = datetime.now(TZ8).date()
    R = audit(cfg, latest, today, a.site, a.verbose)
    p = print
    p("== ① 路线×日期矩阵缺口：%d ==" % len(R["gaps"]))
    for g in R["gaps"][:20]:
        p("   缺:", g)
    p("== ① b 在窗零车次路线：%d ==" % len(R["zero_trains"]))
    for z in R["zero_trains"][:30]:
        p("   ", z)
    p("== ② 票价解析覆盖（在售/候补席别行）按车种 ==")
    for pre in sorted(R["price_by_prefix"]):
        v = R["price_by_prefix"][pre]
        p("   %s | 车次 %4d | 无价车次 %4d | 席别行 %5d | 有价 %5d (%.0f%%) | 样例 %s"
          % (pre, v["trains"], v["unpriced"], v["seat_rows"], v["priced"],
             100.0 * v["priced"] / v["seat_rows"] if v["seat_rows"] else 0,
             "; ".join("%s/%s" % (x[1], x[2]) for x in v["unpriced_list"][:4])))
    p("== ② b 席别行明细（席别|车种: 总行数/有价行数）==")
    for k, v in R["seat_rows"].items():
        p("   %-22s %5d / %5d" % (k, v[0], v[1]))
    p("== ③ 页内车次 × 监测库 ==")
    for site, info in R["sites"].items():
        pg = info["page"]
        if not pg:
            continue
        p("   %s | 页内车次 %d | 已覆盖 %d | 未覆盖 %d | 存疑 %d"
          % (site, pg["train"], pg["covered"], len(pg["uncovered"]), len(pg["ambiguous"])))
        for t, c in pg["uncovered"].items():
            p("      未覆盖 %s  %s" % (t, c[:96]))
        if pg["ambiguous"]:
            p("      存疑记号: %s" % " ".join(sorted(pg["ambiguous"])))
    p("== ④ 重点车次在图性（按运行槽位并轨）：参考周未开行 %d ｜ 部分日开行 %d ｜ 参考周内改号 %d =="
      % (len(R["key_missing"]), len(R["key_partial"]), len(R["key_renamed"])))
    for k in R["key_missing"]:
        p("    未开行", k)
    for k in R["key_partial"]:
        p("    部分  ", k)
    p("== ⑤ 调图改号（参考周内同一车换号，按时刻并轨识别；站页/汇总页以「→」标注）：共 %d 班 ==" % R["renamed"])
    p("   " + " ｜ ".join("%s %d" % (site, v.get("renamed", 0)) for site, v in R["sites"].items()))
    for k in R["key_renamed"]:
        p("    重点车次改号", k)
    return 0


if __name__ == "__main__":
    sys.exit(main())
