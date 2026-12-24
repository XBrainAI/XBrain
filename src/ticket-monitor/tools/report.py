# -*- coding: utf-8 -*-
"""SPEC-068 票务页生成器：监测数据库现值 → 15 张 四季景点/<站>/tickets.html ＋ 四季景点/票务汇总.html。

单文件自包含（内联 CSS/JS、零外链字体——TD-034 教训、零图片）；
品牌四件套从山西站 index.html 原文提取注入（单一事实源，S3.1 断言兼容）；
诚实语义：未采得/受阻/未开售一律显式呈现（AC6），不虚构价格。

日期口径（扩展⑩）：参考日＝滚动一周（today+3…today+9，捕获隔日/星期/调图后开行车次）；
春运窗口日期未开售记「未开售」。站页＝「车次 × 日期」矩阵（逐格最低票价＋票况）；
汇总页＝参考周并集里取每个目的地的去/返程最优车次。
"""
import html
import json
import re
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402
from common import now_iso  # noqa: E402
from index_db import load_latest  # noqa: E402
from rail12306 import SEAT_ORDER  # noqa: E402

MONITOR_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = MONITOR_ROOT.parent.parent          # 仓库根
BRAND_SRC = REPO_ROOT / "四季景点" / "山西春节家庭游" / "index.html"
SITE_DIRS = {
    "山西": "山西春节家庭游", "青岛": "青岛春节家庭游", "宁波": "宁波春节家庭游",
    "甘肃": "甘肃春节家庭游", "潮汕": "潮州汕头春节家庭游", "三峡": "长江三峡家庭游",
    "滇线": "滇线春节家庭游", "贵州": "贵州春节家庭游", "湖南": "湖南春节家庭游",
    "厦门": "厦门春节家庭游", "广西": "广西春节家庭游", "延吉": "延吉春节六日游",
    "大连": "大连春节家庭游", "威海": "威海春节家庭游", "重庆": "重庆春节家庭游",
    "青甘环线": "青甘环线春节家庭游",
}
STATE_LABEL = {
    "on_sale": ("在售", "#0a7d43"), "standby": ("候补", "#b96a00"),
    "not_yet": ("未开售", "#6b7280"), "unavailable": ("无票/无直达", "#9d2f2f"),
    "source_blocked": ("源受阻", "#6b7280"), "no_data": ("无快照", "#6b7280"),
}
STATE_BG = {
    "on_sale": "#e8f6ee", "standby": "#fff3e0", "not_yet": "#f1f2f4",
    "unavailable": "#fdeeee", "source_blocked": "#f1f2f4", "no_data": "#f1f2f4",
}
SEAT_RANK = {name: i for i, name in enumerate(SEAT_ORDER)}
WEEKDAY = "一二三四五六日"

_CSS = """
:root{--ink:#1c2330;--muted:#667085;--line:#e4e7ec;--bg:#f7f8fa;--card:#ffffff;--accent:#1a5fb4}
*{box-sizing:border-box}html{word-break:break-word}
body{margin:0;padding:0 12px 40px;background:var(--bg);color:var(--ink);
 font:16px/1.65 "PingFang SC","Microsoft YaHei","Noto Sans CJK SC",sans-serif;max-width:1180px}
a{color:var(--accent)}
.xbrain-brand{display:inline-flex;align-items:center;gap:10px;padding:8px 14px;border:1px solid var(--line);
 border-radius:12px;background:var(--card);text-decoration:none;color:var(--ink);margin-bottom:4px}
.xbrain-brand svg{width:30px;height:30px}
.xbrain-text{font-weight:700;letter-spacing:1px}
h1{font-size:22px;margin:18px 0 6px}h2{font-size:19px;margin:28px 0 10px;border-left:4px solid var(--accent);padding-left:10px}
h3{font-size:16px;margin:20px 0 6px;color:#333a48}
.meta{color:var(--muted);font-size:13.5px}
.notice{background:#fff9ec;border:1px solid #ecd9a0;border-radius:10px;padding:10px 14px;font-size:14px;margin:14px 0}
.blocked{background:#f1f2f4;border:1px dashed #c4c9d4;border-radius:10px;padding:8px 14px;font-size:14px;margin:10px 0}
table{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--line);border-radius:10px;
 overflow:hidden;font-size:14px;margin:8px 0 16px}
.tblwrap{overflow-x:auto}
th,td{border-top:1px solid var(--line);padding:6px 8px;text-align:left;white-space:nowrap}
thead th{background:#eef1f5;border-top:none;font-size:13px}
.chip{display:inline-block;padding:1px 8px;border-radius:999px;font-size:12.5px;border:1px solid transparent;margin:1px 3px 1px 0}
.empty{color:var(--muted);font-style:italic}
footer{margin-top:36px;border-top:1px solid var(--line);padding-top:14px;color:var(--muted);font-size:13px}
.nav{margin:10px 0}
nav.toc{margin:6px 0 18px;font-size:13.5px}
nav.toc a{margin-right:12px}
.mx-table th,.mx-table td{padding:5px 7px;font-size:13.5px}
th.mx-h{text-align:center;font-weight:600;line-height:1.25}
th.mx-h.ref{background:#dfe9f6}
th.mx-h.win{background:#e9e9ee}
td.mx{text-align:center;min-width:58px}
td.mx.on_sale{background:#e8f6ee}
td.mx.standby{background:#fff3e0}
td.mx.unavailable{background:#fdf3f3}
td.mx b{font-size:14px}
.mxs{display:block;font-size:11.5px;color:var(--muted);line-height:1.2}
td.mx-no{color:#c4c9d4;text-align:center}
.key-ok{color:#0a7d43;font-weight:600}
.key-no{color:#9d2f2f;font-weight:600}
.rsum{font-size:13.5px;color:#444c5c;margin:4px 0 6px}
.rsum b{color:var(--ink)}
td small.reno{display:block;font-size:11.5px;line-height:1.25;color:var(--muted);white-space:nowrap;margin-top:1px}
td small.reno b{font-weight:600;color:#444c5c}
@media (max-width:640px){nav a{display:inline-block;padding:10px 6px;min-height:44px;line-height:24px}}
"""

PAGE_TMPL = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>{css}</style>
</head>
<body id="top">
{brand}
<nav class="nav"><a href="index.html">← 返回本站首页</a>｜<a href="../春节家庭游/index.html">春节家庭游线路池</a>｜<a href="../票务汇总.html">票务汇总</a></nav>
<h1>{site}·春运票务监测</h1>
<p class="meta">监测范围：{site_routes}｜数据截止：<b>{data_time}</b>｜采集程序：src/ticket-monitor（SPEC-068）
｜本页由监测数据库每轮自动再生成，改这里没用——改 sites.json。</p>
{notice}
<nav class="toc"><b>本页目录：</b>{toc}</nav>
{body}
<footer>
票价与余票为采集时点快照，<b>春运实时价与时刻以 12306、航司与购票平台实显为准</b>；机票为多源尽力采集，
未采得与源受阻显式标注、不虚构。取数约定：同键（站×路线×日期×源×车次×席别）取采集时点最新一条——机票按源独立取现值、互不覆盖。
席别与票价解析自 12306 原始响应逐段还原（全车种全席别；2026-12-21 起）。
数据文件：src/ticket-monitor/data/records-all.jsonl（gitignore 本地面）。<br>
related: <a href="index.html">{site}子站</a> ｜ <a href="../index.html">四季景点门户</a> ｜
<a href="../春节家庭游/index.html">春节·家庭游线路池</a> ｜ <a href="../票务汇总.html">春运票务汇总</a> ｜ 参考: SPEC-068
</footer>
</body>
</html>
"""


def extract_brand():
    """从山西站页面原文提取品牌四件套（S3.1 兼容、单一事实源）。"""
    t = BRAND_SRC.read_text(encoding="utf-8")
    m = re.search(r'<a class="xbrain-brand".*?</a>', t, re.S)
    if not m or ".xbrain-text" not in m.group(0) and "<span>X</span>" not in t:
        raise RuntimeError("品牌组件提取失败（S3.1 四件套缺位）")
    return m.group(0)


def _read_stamp():
    p = MONITOR_ROOT / "data" / "INDEX-STAMP.json"
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def ensure_dates(cfg):
    """保证 cfg.defaults 带 ref_dates/window_dates/all_dates：
    采集流程里 refresh.py 已按当日解析；单独跑本文件时取上一成功轮（INDEX-STAMP）的口径，
    保证页面与库里已采数据同一组日期（旧戳无该字段时按今日推算）。"""
    if "ref_dates" not in cfg["defaults"]:
        common.apply_dates(cfg, _read_stamp().get("ref_dates"))
    return cfg["defaults"]


# ============ 全局票务汇总页（SPEC-068 范围扩展，km 2026-12-18 指令） ============
SUMMARY_OUT = REPO_ROOT / "四季景点" / "票务汇总.html"
SPRING_DEPART = "2027-02-02"
SPRING_RETURN = "2027-02-08"

SUMMARY_TMPL = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>{css}</style>
</head>
<body id="top">
{brand}
<nav class="nav"><a href="index.html">← 四季景点门户</a>｜<a href="春节家庭游/index.html">春节·家庭游线路池</a></nav>
<h1>四季景点·春运票务汇总（{stcount} 站）</h1>
<p class="meta">全局决策视图：{stcount} 个春节子站高铁/机票票务监测一屏横比｜采集程序：src/ticket-monitor（SPEC-068）
｜本页由监测数据库每轮自动再生成；逐站明细点各站「票务页」。</p>
{notice}
{body}
<footer>
票价与余票为采集时点快照，<b>春运实时价与时刻以 12306、航司与购票平台实显为准</b>；机票为多源尽力采集，
未采得与源受阻显式标注、不虚构。取数约定：同键（站×路线×日期×源×车次×席别）取采集时点最新一条——机票按源独立取现值、互不覆盖。
席别与票价解析自 12306 原始响应逐段还原（全车种全席别；2026-12-21 起）。
数据文件：src/ticket-monitor/data/records-all.jsonl（gitignore 本地面）。<br>
related: <a href="index.html">四季景点门户</a> ｜ <a href="春节家庭游/index.html">春节·家庭游线路池</a> ｜ 参考: SPEC-068
</footer>
</body>
</html>
"""


def _dur_min(d):
    try:
        h, m = str(d).split(":")
        return int(h) * 60 + int(m)
    except (ValueError, AttributeError):
        return None


def _price_of(rec):
    p = rec.get("price_cny")
    return float(p) if p not in ("", None) else None


def _best(tlist):
    """一(路线×日期)内的最低价车次：同价优先有座席别（无座与二等座同价时不取无座）。"""
    best = None
    for t in tlist:
        for seat, _stt, p in t["s"]:
            if p is None:
                continue
            k = (p, 0 if seat != "无座" else 1, SEAT_RANK.get(seat, 99))
            if best is None or k < best[0]:
                best = (k, p, seat, t["no"])
    return best


_HS_SEATS = ("商务座", "特等座", "优选一等座", "一等座", "二等座", "动卧", "高级动卧")


def route_slots(recs_by_date):
    """一条路线的跨日车次并轨（车次号在调图前后不是稳定键——见 common.train_slots）。

    → (slots, {(date, 当日车次号): [recs]})。"""
    by, sig = {}, {}
    for date, recs in recs_by_date.items():
        d_by = {}
        for rec in recs:
            if rec.get("service_no"):
                d_by.setdefault(rec["service_no"], []).append(rec)
        d_sig = {}
        for no, rs in d_by.items():
            by[(date, no)] = rs
            r0 = rs[0]
            try:
                ex = json.loads(r0.get("extra_json") or "{}")
            except json.JSONDecodeError:
                ex = {}
            dep, arr = _dur_min(r0["dept_time"]), _dur_min(r0["arr_time"])
            if dep is None or arr is None:
                continue
            d_sig[no] = (dep, arr, ex.get("train_org") or r0["dept_station"],
                         frozenset(x["seat_class"] for x in rs))
        sig[date] = d_sig
    slots, _ = common.train_slots(sorted(sig), sig)
    return slots, by


def slot_train(slot, by, di=None, nd=0):
    """槽位 → 并集车次：时刻/席别取最近有车日；no＝主号、alt＝[[后续车次号, 首见日期]…]；dates＝开行位图。"""
    t = None
    for date in sorted(slot["by_date"]):
        rs = by[(date, slot["by_date"][date])]
        if t is None:
            t = {"no": "", "alt": [], "dep": "", "arr": "", "dur": "", "org": "", "s": [],
                 "dates": ["0"] * nd if nd else []}
        if di is not None:
            t["dates"][di[date]] = "1"
        seats = []
        for rec in sorted(rs, key=lambda x: SEAT_RANK.get(x["seat_class"], 99)):
            try:
                ex = json.loads(rec.get("extra_json") or "{}")
            except json.JSONDecodeError:
                ex = {}
            seats.append([rec["seat_class"], rec["state"], _price_of(rec)])
            if ex.get("train_org"):
                t["org"] = ex["train_org"]
        t["s"] = seats
        t["dep"], t["arr"], t["dur"] = rs[0]["dept_time"], rs[0]["arr_time"], rs[0]["duration"]
    hs = any(sc in _HS_SEATS for sc, _st, _p in t["s"])
    t["no"] = common.slot_primary(slot, hs)
    first = {}
    for date in sorted(slot["by_date"]):
        first.setdefault(slot["by_date"][date], date)
    t["alt"] = [[no, first[no]] for no in slot["nos"] if no != t["no"]]
    return t


def _slot_alt_tip(slot, kt):
    """重点车次在参考周内改号提示：<small>首见日 起 → 新号</small>（未改号返回空串）。"""
    first = {}
    for date in sorted(slot["by_date"]):
        first.setdefault(slot["by_date"][date], date)
    others = [(no, d) for no, d in first.items() if no != kt]
    if not others:
        return ""
    return " <small>%s 起 → %s</small>" % (_md(others[0][1]), _esc(others[0][0]))


def build_summary_data(sites_cfg, latest):
    """汇总页数据面。

    routes[rk]：每条铁路路线的并集车次（参考周去重），train.dates 为 0/1 串（与 all_dates 对位）；
    rows：路线×日期聚合行（tm 串＝该车次集合在本日期是否开行，与 routes[rk].trains 对位）。"""
    dd = ensure_dates(sites_cfg)
    all_dates = dd["all_dates"]
    di = {d: i for i, d in enumerate(all_dates)}
    nd = len(all_dates)
    grouped = {}
    for key, rec in latest.items():
        grouped.setdefault((key[0], key[1], key[2]), []).append(rec)
    rows, stations, routes = [], [], {}
    for s in sites_cfg["sites"]:
        site = s["site"]
        stations.append({"site": site, "dir": SITE_DIRS[site]})
        for r in s["routes"]:
            rid, rtype = r["route_id"], r["type"]
            rk = "%s|%s" % (site, rid)
            label, direction = r.get("label", rid), r.get("direction", "")
            base = {"site": site, "dir": SITE_DIRS[site], "rid": rid, "rk": rk,
                    "label": label, "direction": direction, "type": rtype,
                    "from": r.get("from") or r.get("from_city", ""),
                    "to": r.get("to") or r.get("to_city", "")}
            recs_by_date = {date: grouped.get((site, rid, date), []) for date in all_dates}
            tlist_by_date = None
            if rtype != "air":
                routes[rk] = {"site": site, "label": label, "direction": direction, "type": rtype,
                              "from": base["from"], "to": base["to"], "trains": []}
                slots, by = route_slots(recs_by_date)
                t_of = [(slot_train(s, by, di, nd), s) for s in slots]
                routes[rk]["trains"] = [t for t, _s in t_of]
                tlist_by_date = {date: [t for t, s in t_of if date in s["by_date"]] for date in all_dates}
            for date in all_dates:
                recs = recs_by_date[date]
                if rtype == "air":
                    srcs, best = [], None
                    for rec in recs:
                        p = _price_of(rec) if rec["state"] == "on_sale" else None
                        srcs.append([rec.get("source", ""), rec["state"], p])
                        if p is not None and (best is None or p < best[1]):
                            best = (rec.get("source", ""), p)
                    if best:
                        st, mp, mn = "on_sale", best[1], best[0]
                    elif recs:
                        st = ("source_blocked"
                              if all(x["state"] == "source_blocked" for x in recs) else recs[0]["state"])
                        mp, mn = None, ""
                    else:
                        st, mp, mn = "no_data", None, ""
                    rows.append(dict(base, date=date, state=st, ntrains=0, min_price=mp, min_price_seat="",
                                     min_price_no=mn, min_dur=None, trains=[], note="", air_srcs=srcs))
                    continue
                not_yet = any(rec["state"] == "not_yet" for rec in recs)
                tlist = tlist_by_date[date]
                if not tlist:
                    if not_yet:
                        st, note = "not_yet", "未开售（开售后自动出实价）"
                    elif not recs:
                        st, note = "no_data", "暂无快照（采集后自动更新）"
                    else:
                        st, note = "unavailable", "无直达车次（采集时点）"
                    rows.append(dict(base, date=date, state=st, ntrains=0, min_price=None, min_price_seat="",
                                     min_price_no="", min_dur=None, note=note))
                    continue
                seat_states = {stt for t in tlist for _s, stt, _p in t["s"]}
                st = ("on_sale" if "on_sale" in seat_states
                      else "standby" if "standby" in seat_states else "unavailable")
                best = _best(tlist)
                durs = [_dur_min(t["dur"]) for t in tlist]
                durs = [x for x in durs if x is not None]
                rows.append(dict(base, date=date, state=st, ntrains=len(tlist),
                                 min_price=best[1] if best else None,
                                 min_price_seat=best[2] if best else "",
                                 min_price_no=best[3] if best else "",
                                 min_dur=min(durs) if durs else None, note=""))
    for row in rows:  # 车次开行位图（与 routes[rk].trains 对位）
        if row["type"] != "air" and row["rk"] in routes:
            row["tm"] = "".join(t["dates"][di[row["date"]]] for t in routes[row["rk"]]["trains"])
    return {"generated_at": "", "ref_dates": dd["ref_dates"], "window_dates": dd["window_dates"],
            "all_dates": all_dates, "stations": stations, "routes": routes, "rows": rows}


_SUMMARY_CSS = _CSS + """
/* ---- summary interactive extras ---- */
.fbar{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center;background:var(--card);
 border:1px solid var(--line);border-radius:10px;padding:10px 12px;margin:10px 0}
.fbar label{font-size:13px;color:var(--muted);display:inline-flex;gap:5px;align-items:center}
.fbar select{font:inherit;font-size:13.5px;padding:4px 6px;border:1px solid var(--line);
 border-radius:8px;background:#fff;color:var(--ink)}
.fbar .fbtn{font:inherit;font-size:13px;padding:5px 14px;border:1px solid var(--line);
 border-radius:999px;background:#f4f6f9;cursor:pointer;color:var(--ink)}
.fbar .fbtn.active{background:#e8f0fe;border-color:#1a5fb4;color:#1a5fb4;font-weight:600}
.tm-table th{cursor:pointer;user-select:none}
.tm-table th .sind{color:#1a5fb4;font-size:11px}
.tm-table th.sorted-asc .sind::before{content:"▲"}
.tm-table th.sorted-desc .sind::before{content:"▼"}
.fchips{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}
.fchip{font:inherit;font-size:13px;padding:4px 12px;border:1px solid var(--line);
 border-radius:999px;background:var(--card);cursor:pointer;color:var(--ink);text-decoration:none}
.fchip.active{background:#e8f0fe;border-color:#1a5fb4;color:#1a5fb4;font-weight:600}
.tm-table td,.tm-table th{white-space:normal}
tr.rrow{cursor:pointer}
tr.rrow:hover td{background:#f4f7fd}
tr.rdet{display:none}
tr.rdet td{padding:2px 8px 10px;border-top:none}
.rdet-box{border:1px dashed var(--line);border-radius:8px;padding:8px;background:#fafbfd}
#tm-data{display:none}
.dv-table td{white-space:normal;vertical-align:top}
tr.drow{cursor:pointer}
tr.drow:hover td{background:#f0f5fd}
.dv-table .chead{min-width:120px}
.seg{display:inline-flex;border:1px solid var(--line);border-radius:999px;overflow:hidden;vertical-align:middle}
.seg .fbtn{border:none;border-radius:0;border-right:1px solid var(--line)}
.seg .fbtn:last-child{border-right:none}
.seg .fbtn.active{background:#1a5fb4;color:#fff;font-weight:600}
.fbar input[type=text]{font:inherit;font-size:13.5px;padding:5px 10px;border:1px solid var(--line);
 border-radius:8px;width:180px;background:#fff;color:var(--ink)}
.fbar input[type=text]:focus{outline:2px solid #1a5fb433;border-color:#1a5fb4}
.run{font-size:11.5px;color:var(--muted)}
@media (max-width:640px){.dv-table .hide-m{display:none}.fbar input[type=text]{width:130px}
.fbar .fbtn{padding:12px 18px}.fbar select,.fbar input[type=text]{padding:12px;font-size:15px}
.fchip{padding:10px 18px;font-size:15px}}
"""

_SUMMARY_JS = r"""
(function () {
  'use strict';
  function el(id) { return document.getElementById(id); }
  var DATA = JSON.parse(el('tm-data').textContent);
  var ROWS = DATA.rows;
  var RT = DATA.routes;
  var REF = DATA.ref_dates, NR = REF.length;
  /* 扩展⑨（家庭出行查询口径）：最优口径三档（最低价/最快/适老·白天到）＋行内直显最优车次＋车次/站名搜索；
     扩展⑩：参考周并集——routes[rk].trains 为滚动一周去重车次，train.dates 为逐日开行位图。 */
  var ST = { sites: {}, gz: false, direct: false, price: 0, dur: 0, from: 'all', to: 'all', org: 'all', mode: 'price', q: '' };
  var OG4 = ['广州', '广州东', '广州白云', '广州南'];
  var SORT = { key: null, dir: 1 };
  var STRANK = { on_sale: 0, standby: 1, unavailable: 2, not_yet: 3, source_blocked: 4, no_data: 5 };
  var SLabel = { on_sale: '在售', standby: '候补', not_yet: '未开售', unavailable: '无票/无直达', source_blocked: '源受阻', no_data: '无快照' };
  var SColor = { on_sale: '#0a7d43', standby: '#b96a00', not_yet: '#6b7280', unavailable: '#9d2f2f', source_blocked: '#6b7280', no_data: '#6b7280' };
  var SBg = { on_sale: '#e8f6ee', standby: '#fff3e0', not_yet: '#f1f2f4', unavailable: '#fdeeee', source_blocked: '#f1f2f4', no_data: '#f1f2f4' };
  var MODE_NAME = { price: '最低价', fast: '最快', elder: '适老·白天到' };
  function esc(x) {
    return String(x == null ? '' : x).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  var SEAT_LABEL = { on_sale: '有票', standby: '候补', unavailable: '无票' }; /* 席别级短标签（路线级「无票/无直达」不适用于车次明细） */
  function chip(st, extra, label) {
    var c = SColor[st] || '#6b7280';
    var b = SBg[st] || '#f1f2f4';
    return '<span class="chip" style="color:' + c + ';background:' + b + ';border-color:' + c + '44">'
      + (label || SLabel[st] || esc(st)) + (extra ? '·' + extra : '') + '</span>';
  }
  function fmtDur(m) {
    if (m == null) return '—';
    var h = Math.floor(m / 60);
    var r = m % 60;
    return h + 'h' + (r ? r + 'm' : '');
  }
  function parseHM(s) {
    if (!s) return null;
    var m = /^(\d{1,2}):(\d{2})/.exec(String(s));
    return m ? (+m[1]) * 60 + (+m[2]) : null;
  }
  function parseDur(s) {
    if (s == null) return null;
    var t = String(s), m;
    m = /^(\d+):(\d{1,2})$/.exec(t); if (m) return (+m[1]) * 60 + (+m[2]);
    m = /^(\d+)h(\d{1,2})m?$/.exec(t); if (m) return (+m[1]) * 60 + (+m[2]);
    m = /^(\d+)h$/.exec(t); if (m) return (+m[1]) * 60;
    return null;
  }
  function trainPrice(t) {
    var p = null, seat = '';
    for (var i = 0; i < t.s.length; i++) {
      if (t.s[i][2] == null) continue;
      var c = t.s[i][2], free = t.s[i][0] !== '无座';
      if (p == null || c < p || (c === p && free && seat === '无座')) { p = c; seat = t.s[i][0]; }
    }
    return p == null ? null : { p: p, seat: seat };
  }
  function runDays(t) {
    var n = 0;
    for (var i = 0; i < NR && i < t.dates.length; i++) { if (t.dates[i] === '1') n++; }
    return n;
  }
  function arrClock(t) {
    var dep = parseHM(t.dep), d = parseDur(t.dur);
    if (dep == null || d == null) return null;
    return (dep + d) % 1440;
  }
  function hasSleeper(t) {
    for (var i = 0; i < t.s.length; i++) {
      if (/卧/.test(t.s[i][0])) return true;
    }
    return false;
  }
  function isElderDay(t) {
    var dep = parseHM(t.dep), arr = arrClock(t), d = parseDur(t.dur);
    if (dep == null || arr == null || d == null) return false;
    /* 单日白天班：07:00 后出发、当日 07:10-21:30 到达、历时≤14h（跨多日慢车时钟巧合不算白天到） */
    return d <= 840 && dep >= 420 && arr >= 430 && arr <= 1290;
  }
  function isElderNight(t) {
    /* 动卧/卧铺夜车（站内「老人优选」）：18:00 后出发、次日 08:30 前到达＋含卧铺席别 */
    var dep = parseHM(t.dep), arr = arrClock(t);
    if (dep == null || arr == null) return false;
    return dep >= 1080 && arr <= 510 && hasSleeper(t);
  }
  function bestOf(tlist, mode) {
    if (!tlist || !tlist.length) return null;
    var cand = tlist.slice();
    var eff = mode;
    if (mode === 'elder') {
      var e = cand.filter(isElderDay);
      if (e.length) cand = e;
      else eff = 'fast'; /* 无白天适老车 → 按最快（动卧夜车以「适老·动卧」章标示） */
    }
    var best = null, bp = null;
    for (var i = 0; i < cand.length; i++) {
      var t = cand[i], pr = trainPrice(t), dm = parseDur(t.dur), key;
      if (eff === 'fast') { key = dm == null ? 99999 : dm; }
      else if (pr) { key = pr.p; }
      else { key = 99999; }
      if (bp == null || key < bp) { bp = key; best = t; }
    }
    if (!best) return null;
    var pr2 = trainPrice(best);
    return { no: best.no, alt: best.alt || [], dep: best.dep, arr: best.arr, dur: parseDur(best.dur),
             price: pr2 ? pr2.p : null, seat: pr2 ? pr2.seat : '',
             elder: isElderDay(best), night: isElderNight(best), org: best.org || '',
             run: runDays(best) };
  }
  function shortDate(d) { return String(d).slice(5); }
  function dirName(d) { return d === 'depart' ? '去程' : d === 'return' ? '返程' : d === 'local' ? '境内' : '—'; }
  function sitesChosen() { for (var k in ST.sites) { return true; } return false; }
  var DESTS = {};
  (function buildDests() {
    var SD = DATA.spring_depart, SR = DATA.spring_return;
    var i, s, k;
    for (i = 0; i < DATA.stations.length; i++) {
      s = DATA.stations[i];
      DESTS[s.site] = { site: s.site, dir: s.dir, gz: false, has_dep: false, train_d: false,
        depT: [], retT: [], orgs: {},
        spring: 'not_yet', has_air: false, air_price: null, air_src: '', air_blocked: 0 };
    }
    for (k in RT) {
      var rt = RT[k], d0 = DESTS[rt.site];
      if (!d0) continue;
      if (String(rt.from).indexOf('广州') >= 0 || String(rt.to).indexOf('广州') >= 0) d0.gz = true;
      if (!rt.trains.length) continue;
      if (rt.direction === 'depart') {
        d0.has_dep = true; d0.train_d = true;
        d0.depT = d0.depT.concat(rt.trains);
        for (var ti = 0; ti < rt.trains.length; ti++) {
          var og = rt.trains[ti].org || '未知';
          d0.orgs[og] = (d0.orgs[og] || 0) + 1;
        }
      } else if (rt.direction === 'return') {
        d0.retT = d0.retT.concat(rt.trains);
      }
    }
    for (i = 0; i < ROWS.length; i++) {
      var r = ROWS[i];
      var d = DESTS[r.site];
      if (!d) continue;
      if (r.type === 'air') {
        if (String(r.from).indexOf('广州') >= 0 || String(r.to).indexOf('广州') >= 0) d.gz = true;
        d.has_air = true;
        if (r.state === 'on_sale' && r.min_price != null
            && (d.air_price == null || r.min_price < d.air_price)) {
          d.air_price = r.min_price;
          d.air_src = r.min_price_no || '';
        }
        if (r.state === 'source_blocked') d.air_blocked++;
        continue;
      }
      if (REF.indexOf(r.date) >= 0) continue;
      if (r.date === SD || r.date === SR) {
        if (r.state === 'on_sale') d.spring = 'on_sale';
        else if (r.state === 'standby' && d.spring !== 'on_sale') d.spring = 'standby';
        else if (r.state === 'unavailable' && d.spring === 'not_yet') d.spring = 'unavailable';
      }
    }
    for (var kk in DESTS) {
      var d2 = DESTS[kk];
      d2.bestd = { price: bestOf(d2.depT, 'price'), fast: bestOf(d2.depT, 'fast'), elder: bestOf(d2.depT, 'elder') };
      d2.bestr = { price: bestOf(d2.retT, 'price'), fast: bestOf(d2.retT, 'fast'), elder: bestOf(d2.retT, 'elder') };
    }
  })();
  function trainsOf(rk) { var rt = RT[rk]; return rt ? rt.trains : []; }
  /* 车次号在调图前后会被 12306 整体替换（同一车、同时刻、号变了）：t.no＝主号，t.alt＝[[后续显示号, 首见日期]…] */
  function noHit(t, q) {
    if (!q || t.no.indexOf(q) >= 0) return !!q;
    for (var i = 0; i < (t.alt || []).length; i++) { if (t.alt[i][0].indexOf(q) >= 0) return true; }
    return false;
  }
  function altTag(alt, withDate) {
    if (!alt || !alt.length) return '';
    var a = alt[alt.length - 1];
    return ' <span class="meta" title="该车在参考周内后续日期的车次号（12306 调图期间替换车次号，购票以 12306 实显为准）">→'
      + esc(a[0]) + (withDate ? '<br>' + shortDate(a[1]) + ' 起' : '') + '</span>';
  }
  function bestFor(d, which) {
    var b = which === 'r' ? d.bestr : d.bestd;
    return b && b[ST.mode] ? b[ST.mode] : null;
  }
  function qHit(d) {
    var q = ST.q, i;
    if (d.site.indexOf(q) >= 0) return true;
    for (i = 0; i < d.depT.length; i++) { if (noHit(d.depT[i], q)) return true; }
    for (i = 0; i < d.retT.length; i++) { if (noHit(d.retT[i], q)) return true; }
    for (i = 0; i < ROWS.length; i++) {
      var r = ROWS[i];
      if (r.site === d.site && ((r.from && r.from.indexOf(q) >= 0) || (r.to && r.to.indexOf(q) >= 0))) return true;
    }
    return false;
  }
  function rowMatch(r) {
    if (sitesChosen() && !ST.sites[r.site]) return false;
    if (ST.from !== 'all' && r.from !== ST.from) return false;
    if (ST.to !== 'all' && r.to !== ST.to) return false;
    if (ST.gz && String(r.from).indexOf('广州') < 0 && String(r.to).indexOf('广州') < 0) return false;
    return true;
  }
  function siteHasMatch(site) {
    for (var i = 0; i < ROWS.length; i++) {
      if (ROWS[i].site === site && rowMatch(ROWS[i])) return true;
    }
    return false;
  }
  function destMatch(d) {
    if (sitesChosen() && !ST.sites[d.site]) return false;
    if (ST.gz && !d.gz) return false;
    if (ST.direct && !d.train_d) return false;
    var bd = bestFor(d, 'd');
    if (ST.price > 0 && !(bd && bd.price != null && bd.price <= ST.price)) return false;
    if (ST.dur > 0 && !(bd && bd.dur != null && bd.dur <= ST.dur)) return false;
    if ((ST.from !== 'all' || ST.to !== 'all') && !siteHasMatch(d.site)) return false;
    if (ST.org !== 'all' && !orgHit(d)) return false;
    if (ST.q && !qHit(d)) return false;
    return true;
  }
  function orgHit(d) {
    var k, any = 0, other = 0;
    for (k in d.orgs) {
      any += d.orgs[k];
      if (OG4.indexOf(k) < 0) other += d.orgs[k];
    }
    if (!any) return false;
    if (ST.org === '其它始发') return other > 0;
    return (d.orgs[ST.org] || 0) > 0;
  }
  function sortVal(d, k) {
    if (k === 'site') return d.site;
    if (k === 'p_d') { var b = bestFor(d, 'd'); return b && b.price != null ? b.price : null; }
    if (k === 'p_r') { var b2 = bestFor(d, 'r'); return b2 && b2.price != null ? b2.price : null; }
    if (k === 'dur') { var b3 = bestFor(d, 'd'); return b3 && b3.dur != null ? b3.dur : null; }
    if (k === 'spring') return STRANK[d.spring] != null ? STRANK[d.spring] : null;
    if (k === 'air') return d.air_price != null ? d.air_price : (d.has_air ? 1e8 : null);
    return null;
  }
  function updateSortInd() {
    var ths = el('tm-head').children;
    for (var i = 0; i < ths.length; i++) {
      var k = ths[i].getAttribute('data-k');
      var base = ths[i].getAttribute('data-baseclass');
      if (base == null) {
        base = ths[i].className || '';
        ths[i].setAttribute('data-baseclass', base); /* 保留 hide-m 等静态类 */
      }
      var sortCls = (SORT.key && k === SORT.key) ? (SORT.dir > 0 ? ' sorted-asc' : ' sorted-desc') : '';
      ths[i].className = base + sortCls;
    }
  }
  function bestCell(d, which) {
    var b = bestFor(d, which);
    if (!b) return '<span class="empty">—</span>';
    var h = '<b>' + esc(b.no) + '</b>' + altTag(b.alt) + ' <span class="meta">' + esc(b.dep) + '→' + esc(b.arr) + '</span>';
    h += '<br><span class="meta">' + fmtDur(b.dur) + (b.org ? '·始发 ' + esc(b.org) : '') + '</span>';
    if (b.price != null) h += ' <b style="color:#9d2f2f">¥' + b.price + '</b><span class="meta"> ' + esc(b.seat) + '</span>';
    else h += ' <span class="empty">有车未析价</span>';
    if (b.elder) h += '<br><span class="chip" style="color:#0a7d43;background:#e8f6ee;border-color:#0a7d4344">适老·白天到</span>';
    else if (b.night) h += '<br><span class="chip" style="color:#1a5fb4;background:#e8f0fe;border-color:#1a5fb444">适老·动卧夜车</span>';
    if (b.run < NR) h += '<br><span class="run">参考周 ' + b.run + '/' + NR + ' 天开行</span>';
    return h;
  }
  function destRowHtml(d) {
    var air = !d.has_air ? '<span class="meta">—（纯高铁）</span>'
      : d.air_price != null ? '<b>¥' + d.air_price + '</b> 起<span class="meta">（' + esc(d.air_src) + '）</span>'
      : '<span class="empty">未采得</span><span class="meta">·源受阻' + d.air_blocked + '</span>';
    var note = (!d.train_d && !d.has_dep) ? '<br><span class="meta">无直达·中转/机票口径</span>' : '';
    if (d.train_d) {
      var parts = [], other = 0, k, i;
      for (k in d.orgs) {
        if (OG4.indexOf(k) < 0) { other += d.orgs[k]; }
      }
      for (i = 0; i < OG4.length; i++) {
        if (d.orgs[OG4[i]]) parts.push(OG4[i] + '×' + d.orgs[OG4[i]]);
      }
      if (other) parts.push('其它始发×' + other);
      if (parts.length) note += '<br><span class="meta">参考周开行 ' + d.depT.length + ' 班·始发 ' + esc(parts.join('·')) + '</span>';
    }
    return '<tr class="drow" data-d="' + esc(d.site) + '" title="点开/收起该站路线×日期明细">'
      + '<td>▸ <b>' + esc(d.site) + '</b>' + note
      + '<br><span class="meta"><a href="' + esc(d.dir) + '/tickets.html">票务页›</a> <a href="' + esc(d.dir) + '/index.html">子站›</a></span></td>'
      + '<td>' + bestCell(d, 'd') + '</td>'
      + '<td>' + bestCell(d, 'r') + '</td>'
      + '<td>' + (function () { var b = bestFor(d, 'd'); return '<span class="meta">' + (b ? fmtDur(b.dur) : '—') + '</span>'; })() + '</td>'
      + '<td>' + chip(d.spring) + '</td>'
      + '<td class="hide-m">' + air + '</td></tr>'
      + '<tr class="ddet"><td colspan="6"><div class="rdet-box" id="ddet-' + esc(d.site) + '"></div></td></tr>';
  }
  function detailRowsHtml(site) {
    var h = '<div class="tblwrap"><table class="tm-table"><thead><tr><th>区间</th><th>日期</th><th>票况</th>'
      + '<th>车次</th><th>最低价</th><th>最快历时</th></tr></thead><tbody>';
    var n = 0;
    for (var i = 0; i < ROWS.length; i++) {
      var r = ROWS[i];
      if (r.site !== site || !rowMatch(r)) continue;
      n++;
      var price = r.min_price != null
        ? '<b>¥' + r.min_price + '</b><span class="meta">（' + esc(r.min_price_no) + (r.min_price_seat ? '·' + esc(r.min_price_seat) : '') + '）</span>'
        : '<span class="empty">—</span>';
      h += '<tr class="rrow" data-i="' + i + '">'
        + '<td>' + esc(r.from) + ' → ' + esc(r.to) + '<span class="meta">[' + dirName(r.direction)
        + '·' + (r.type === 'air' ? '机票' : '高铁') + ']</span></td>'
        + '<td>' + shortDate(r.date) + (REF.indexOf(r.date) >= 0 ? '<span class="meta"> 参考</span>' : '<span class="meta"> 春运</span>') + '</td>'
        + '<td>' + chip(r.state) + '</td>'
        + '<td>' + (r.ntrains || '—') + '</td>'
        + '<td>' + price + '</td>'
        + '<td>' + fmtDur(r.min_dur) + '</td></tr>'
        + '<tr class="rdet"><td colspan="6"><div class="rdet-box" id="rdet-' + i + '"></div></td></tr>';
    }
    if (!n) h += '<tr><td colspan="6"><span class="empty">无匹配行</span></td></tr>';
    return h + '</tbody></table></div>';
  }
  function detailHtml(r) {
    if (r.type === 'air') {
      var srcs = r.air_srcs || [];
      if (!srcs.length) return '<p class="meta">' + esc(r.note || '机票走廊——无快照') + '</p>';
      var priced = [];
      var blocked = [];
      for (var i = 0; i < srcs.length; i++) {
        if (srcs[i][1] === 'on_sale') priced.push('<b>' + esc(srcs[i][0]) + '</b>：¥' + srcs[i][2] + '/人起');
        else blocked.push(esc(srcs[i][0]) + ' ' + chip(srcs[i][1]));
      }
      var h = '';
      if (priced.length) h += '<p>' + priced.join(' ｜ ') + '</p>';
      if (blocked.length) h += '<div class="blocked">未采得——' + blocked.join('；') + '。机票免费公开源受限（多源尽力口径，裁定 TD-071），价格以 OTA 实显为准。</div>';
      return h;
    }
    var all = trainsOf(r.rk), list = [], j;
    for (j = 0; j < all.length; j++) { if (r.tm && r.tm[j] === '1') list.push(all[j]); }
    if (!list.length) return '<p class="meta">' + esc(r.note || '无车次明细') + '</p>';
    list.sort(function (a, b) { var x = parseDur(a.dur), y = parseDur(b.dur); return (x == null ? 99999 : x) - (y == null ? 99999 : y); });
    var h2 = '<p class="meta">本日开行 ' + list.length + ' 班（按历时升序）·席别状态取该车最近一次快照</p>'
      + '<div class="tblwrap"><table><thead><tr><th>车次</th><th>始发站</th><th>时刻</th><th>历时</th>'
      + '<th>参考周开行</th><th>席别·状态·票价</th></tr></thead><tbody>';
    for (var k = 0; k < list.length; k++) {
      var t = list[k];
      var hit = ST.q && noHit(t, ST.q);
      h2 += '<tr><td>' + (hit ? '<b style="outline:2px solid #1a5fb4;border-radius:4px;padding:0 3px">' + esc(t.no) + '</b>' : '<b>' + esc(t.no) + '</b>') + altTag(t.alt, true)
        + '</td><td>' + esc(t.org || '—') + '</td><td>' + esc(t.dep) + ' → ' + esc(t.arr)
        + '</td><td>' + esc(t.dur) + (isElderDay(t) ? ' <span class="chip" style="color:#0a7d43;background:#e8f6ee;border-color:#0a7d4344">适老</span>' : isElderNight(t) ? ' <span class="chip" style="color:#1a5fb4;background:#e8f0fe;border-color:#1a5fb444">适老·动卧</span>' : '')
        + '</td><td>' + runDays(t) + '/' + NR + '</td><td>';
      for (var m = 0; m < t.s.length; m++) h2 += chip(t.s[m][1], t.s[m][2] != null ? '¥' + t.s[m][2] : '', SEAT_LABEL[t.s[m][1]]) + ' ';
      h2 += '</td></tr>';
    }
    return h2 + '</tbody></table></div>';
  }
  function render() {
    var list = [];
    for (var i = 0; i < DATA.stations.length; i++) {
      var d = DESTS[DATA.stations[i].site];
      if (destMatch(d)) list.push(d.site);
    }
    if (SORT.key) {
      list.sort(function (a, b) {
        var va = sortVal(DESTS[a], SORT.key);
        var vb = sortVal(DESTS[b], SORT.key);
        if (va == null && vb == null) return 0;
        if (va == null) return 1;
        if (vb == null) return -1;
        var c = (typeof va === 'number') ? va - vb : (va < vb ? -1 : va > vb ? 1 : 0);
        return c * SORT.dir;
      });
    }
    updateSortInd();
    var html = '';
    var j;
    for (j = 0; j < list.length; j++) html += destRowHtml(DESTS[list[j]]);
    if (!list.length) html = '<tr><td colspan="6"><span class="empty">无匹配目的地——放宽筛选条件试试。</span></td></tr>';
    el('tm-body').innerHTML = html;
    el('tm-count').innerHTML = '匹配 <b>' + list.length + '</b> / ' + DATA.stations.length + ' 站'
      + '｜最优口径：<b>' + MODE_NAME[ST.mode] + '</b>';
    var hits = '';
    for (j = 0; j < list.length; j++) {
      var d2 = DESTS[list[j]];
      hits += '<a class="fchip active" href="' + esc(d2.dir) + '/tickets.html">' + esc(d2.site) + '</a> ';
    }
    el('tm-sites-hit').innerHTML = hits;
  }
  function buildSiteChips() {
    var html = '';
    for (var i = 0; i < DATA.stations.length; i++) {
      html += '<button type="button" class="fchip" data-site="' + esc(DATA.stations[i].site) + '">'
        + esc(DATA.stations[i].site) + '</button>';
    }
    var c = el('tm-sites');
    c.innerHTML = html;
    c.addEventListener('click', function (e) {
      var t = e.target;
      if (!t.getAttribute) return;
      var s = t.getAttribute('data-site');
      if (!s) return;
      if (ST.sites[s]) { delete ST.sites[s]; t.className = 'fchip'; }
      else { ST.sites[s] = 1; t.className = 'fchip active'; }
      render();
    });
  }
  function fillOrgSelect() {
    var opts = ['<option value="all">全部</option>'];
    var i;
    for (i = 0; i < OG4.length; i++) opts.push('<option value="' + esc(OG4[i]) + '">' + esc(OG4[i]) + '</option>');
    opts.push('<option value="其它始发">其它始发</option>');
    el('f-org').innerHTML = opts.join('');
  }
  function fillStationSelect(id, field) {
    var seen = {};
    var opts = ['<option value="all">全部</option>'];
    for (var i = 0; i < ROWS.length; i++) {
      var v = ROWS[i][field];
      if (v && !seen[v]) {
        seen[v] = 1;
        opts.push('<option value="' + esc(v) + '">' + esc(v) + '</option>');
      }
    }
    el(id).innerHTML = opts.join('');
  }
  function bindSelect(id, key, cast) {
    el(id).addEventListener('change', function (e) {
      ST[key] = cast ? cast(e.target.value) : e.target.value;
      render();
    });
  }
  function bindThSort() {
    el('tm-head').addEventListener('click', function (e) {
      var t = e.target;
      while (t && String(t.tagName).toUpperCase() !== 'TH') t = t.parentElement;
      if (!t) return;
      var k = t.getAttribute('data-k');
      if (!k) return;
      if (SORT.key === k) SORT.dir = -SORT.dir;
      else { SORT.key = k; SORT.dir = 1; }
      render();
    });
  }
  function bindModeSeg() {
    var seg = el('f-mode');
    seg.addEventListener('click', function (e) {
      var t = e.target;
      if (!t.getAttribute) return;
      var m = t.getAttribute('data-mode');
      if (!m) return;
      ST.mode = m;
      var bs = seg.children;
      for (var i = 0; i < bs.length; i++) {
        bs[i].className = bs[i].getAttribute('data-mode') === m ? 'fbtn active' : 'fbtn';
      }
      render();
    });
  }
  var qTimer = null;
  function bindSearch() {
    el('f-q').addEventListener('input', function (e) {
      var v = e.target.value;
      if (qTimer) clearTimeout(qTimer);
      qTimer = setTimeout(function () {
        ST.q = String(v || '').trim().toUpperCase();
        render();
      }, 180);
    });
  }
  function toggleTrain(tr) {
    var i = tr.getAttribute('data-i');
    var box = el('rdet-' + i);
    if (!box.getAttribute('data-done')) {
      box.innerHTML = detailHtml(ROWS[Number(i)]);
      box.setAttribute('data-done', '1');
    }
    var open = box.style.display !== 'block';
    box.style.display = open ? 'block' : 'none';
    var x = tr.nextElementSibling;
    if (x) x.style.display = open ? '' : 'none';
  }
  function toggleDest(tr) {
    var site = tr.getAttribute('data-d');
    var box = el('ddet-' + site);
    if (!box.getAttribute('data-done')) {
      box.innerHTML = detailRowsHtml(site);
      box.setAttribute('data-done', '1');
    }
    var open = box.style.display !== 'block';
    box.style.display = open ? 'block' : 'none';
    var x = tr.nextElementSibling;
    if (x) x.style.display = open ? '' : 'none';
  }
  function bindExpand() {
    el('tm-body').addEventListener('click', function (e) {
      if (e.target && String(e.target.tagName).toUpperCase() === 'A') return;
      var t = e.target, rr = null, dr = null;
      while (t) {
        var cn = String(t.className || '');
        if (!rr && cn.indexOf('rrow') >= 0 && t.getAttribute && t.getAttribute('data-i') != null) rr = t;
        if (!dr && cn.indexOf('drow') >= 0 && t.getAttribute && t.getAttribute('data-d') != null) dr = t;
        t = t.parentElement;
      }
      if (rr) { toggleTrain(rr); return; }
      if (dr) toggleDest(dr);
    });
  }
  function updateSaleCount() {
    var n = el('sale-count');
    if (!n) return;
    var now = Date.now();
    var t1 = new Date('2027-01-19T00:00:00+08:00').getTime();
    var t2 = new Date('2027-01-25T00:00:00+08:00').getTime();
    var d1 = Math.ceil((t1 - now) / 86400000);
    var d2 = Math.ceil((t2 - now) / 86400000);
    if (d1 > 0) n.innerHTML = '距 01-19 去程开售还有 <b>' + d1 + '</b> 天（返程 ' + d2 + ' 天后开售）';
    else if (d2 > 0) n.innerHTML = '去程已开售——筛「广州往返」看实价；返程还有 <b>' + d2 + '</b> 天开售';
    else n.innerHTML = '去返程均已开售——每日快照自动刷新实价与候补';
  }
  function reset() {
    ST.sites = {}; ST.gz = false; ST.direct = false;
    ST.price = 0; ST.dur = 0; ST.from = 'all'; ST.to = 'all'; ST.org = 'all';
    ST.mode = 'price'; ST.q = '';
    SORT.key = null; SORT.dir = 1;
    el('f-from').value = 'all';
    el('f-to').value = 'all';
    el('f-org').value = 'all';
    el('f-price').value = '0';
    el('f-dur').value = '0';
    el('f-q').value = '';
    el('f-gz').className = 'fbtn';
    el('f-direct').className = 'fbtn';
    var bs = el('f-mode').children;
    for (var i = 0; i < bs.length; i++) bs[i].className = bs[i].getAttribute('data-mode') === 'price' ? 'fbtn active' : 'fbtn';
    var chips = el('tm-sites').children;
    for (var j = 0; j < chips.length; j++) chips[j].className = 'fchip';
    render();
  }
  buildSiteChips();
  fillStationSelect('f-from', 'from');
  fillStationSelect('f-to', 'to');
  bindSelect('f-from', 'from');
  bindSelect('f-to', 'to');
  bindSelect('f-org', 'org');
  bindSelect('f-price', 'price', Number);
  bindSelect('f-dur', 'dur', Number);
  el('f-gz').addEventListener('click', function () {
    ST.gz = !ST.gz;
    el('f-gz').className = ST.gz ? 'fbtn active' : 'fbtn';
    render();
  });
  el('f-direct').addEventListener('click', function () {
    ST.direct = !ST.direct;
    el('f-direct').className = ST.direct ? 'fbtn active' : 'fbtn';
    render();
  });
  el('f-reset').addEventListener('click', reset);
  bindModeSeg();
  bindSearch();
  bindThSort();
  bindExpand();
  updateSaleCount();
  render();
  window.__tm = { ROWS: ROWS, DESTS: DESTS, ST: ST, SORT: SORT, REF: REF, destMatch: destMatch, render: render,
                  bestFor: bestFor, isElderDay: isElderDay, isElderNight: isElderNight, trainsOf: trainsOf,
                  detailHtml: detailHtml, noHit: noHit };
})();
"""


def _esc(v):
    return html.escape(str(v), quote=True)


def _chip(state, extra=""):
    label, color = STATE_LABEL.get(state, (state, "#6b7280"))
    bg = STATE_BG.get(state, "#f1f2f4")
    return ('<span class="chip" style="color:%s;background:%s;border-color:%s44">%s%s</span>'
            % (color, bg, color, _esc(label), ("·" + extra) if extra else ""))


_SHORT = {"on_sale": "有票", "standby": "候补", "unavailable": "无票", "not_yet": "未开售"}


def _seat_chip(rec):
    """席别胶囊：席别名＋票价＋短状态（矩阵末列用——多席别并列时必须能分清是哪个席别）。"""
    label, color = STATE_LABEL.get(rec["state"], (rec["state"], "#6b7280"))
    bg = STATE_BG.get(rec["state"], "#f1f2f4")
    price = _price_of(rec)
    txt = "%s %s·%s" % (rec["seat_class"], ("¥%g" % price) if price is not None else "未析价" if rec["state"] in ("on_sale", "standby") else "—",
                        _SHORT.get(rec["state"], label))
    return ('<span class="chip" style="color:%s;background:%s;border-color:%s44">%s</span>'
            % (color, bg, color, _esc(txt)))


def _fmt_price(v):
    if v in ("", None):
        return ""
    try:
        return "¥%g" % float(v)
    except (TypeError, ValueError):
        return _esc(v)


def _md(date):
    return date[5:10]


def _wd(date):
    try:
        from datetime import date as _date
        return "周" + WEEKDAY[_date.fromisoformat(date).weekday()]
    except ValueError:
        return ""


def _best_rec(recs):
    """一车次当日记录 → (state, price, seat)：同价优先非无座。"""
    best, states = None, set()
    for rec in recs:
        states.add(rec["state"])
        p = _price_of(rec)
        if p is None:
            continue
        k = (p, 0 if rec["seat_class"] != "无座" else 1, SEAT_RANK.get(rec["seat_class"], 99))
        if best is None or k < best[0]:
            best = (k, p, rec["seat_class"])
    st = "on_sale" if "on_sale" in states else "standby" if "standby" in states else "unavailable"
    return st, (best[1] if best else None), (best[2] if best else "")


def _mx_cell(recs):
    if not recs:
        return '<td class="mx-no" title="当日不开行">·</td>'
    st, p, seat = _best_rec(recs)
    if p is None:
        if st == "on_sale":
            return '<td class="mx %s" title="有票·票价未解析">—<span class="mxs">有·未析价</span></td>' % st
        return '<td class="mx %s">—</td>' % st
    return '<td class="mx %s" title="%s"><b>¥%g</b><span class="mxs">%s</span></td>' % (
        st, _esc(seat), p, {"on_sale": "有票", "standby": "候补", "unavailable": "无票"}[st])


def _group_site(latest, site):
    grouped = {}
    for key, rec in latest.items():
        if key[0] == site:
            grouped.setdefault((key[1], key[2]), []).append(rec)
    return grouped


def render_site(site, cfg, grouped, all_time):
    routes = cfg["routes"]
    ref = set(cfg["ref_dates"])
    dates = cfg["dates"]
    parts = []

    # —— 高铁区：车次 × 日期 矩阵 ——
    for r in [x for x in routes if x["type"] == "rail"]:
        rid = r["route_id"]
        recs_by_date = {date: grouped.get((rid, date), []) for date in dates}
        slots, by = route_slots(recs_by_date)  # 跨日并轨：车次号变更不影响开行位图与在图性
        run_on = {date: {si: s["by_date"][date] for si, s in enumerate(slots) if date in s["by_date"]}
                  for date in dates}
        note_states = {}  # date → route-level state (无车次时)
        for date in dates:
            if not run_on[date]:
                rs = recs_by_date[date]
                note_states[date] = rs[0]["state"] if rs else "no_data"
        cols = [d for d in dates if d in ref or run_on[d]]
        pending = [d for d in dates if d not in cols and note_states.get(d) == "not_yet"]
        nodata = [d for d in dates if d not in cols and note_states.get(d) == "no_data"]
        trains = [slot_train(s, by) for s in slots]
        order = sorted(range(len(slots)), key=lambda si: (trains[si]["dep"], trains[si]["no"]))
        renm = [si for si in order if trains[si]["alt"]]  # 参考周内车次号变更的车（调图临时号）
        parts.append("<h3>%s <span class='meta'>[%s]</span></h3>" % (_esc(r.get("label", rid)), _esc(r.get("direction", ""))))
        # 路线小结：参考周开行车次、每日/部分日、重点车次在图性
        daily = [si for si in order if all(d in slots[si]["by_date"] for d in ref)]
        ref_n = len(ref)
        parts.append("<p class='rsum'>参考周 %s～%s：开行 <b>%d</b> 班（每日开行 %d 班·部分日开行 %d 班）%s</p>" % (
            _md(min(ref)) if ref else "—", _md(max(ref)) if ref else "—", len(slots), len(daily),
            max(0, len(slots) - len(daily)),
            ("；春运窗口 %s 未开售" % "、".join(_md(d) for d in pending)) if pending else ""))
        if renm:
            parts.append("<p class='meta'>其中 %d 班在参考周内变更车次号（→后为后续日期 12306 显示号；"
                         "调图期间 12306 会替换车次号，购票以 12306 实显为准）</p>" % len(renm))
        keys = r.get("key_trains") or []
        if keys:
            segs = []
            for kt in keys:
                hit = next((si for si, s in enumerate(slots) if kt in s["nos"]), None)
                if hit is None:
                    segs.append("<span class='key-no'>%s ✗ 未开行</span>" % _esc(kt))
                    continue
                days = sum(1 for d in ref if d in slots[hit]["by_date"])
                tip = _slot_alt_tip(slots[hit], kt)
                if days:
                    segs.append("<span class='key-ok'>%s ✓ %d/%d 天%s</span>" % (_esc(kt), days, ref_n, tip))
                elif any(d in slots[hit]["by_date"] for d in cols):
                    segs.append("<span class='key-ok'>%s ✓ 春运日%s</span>" % (_esc(kt), tip))
                else:
                    segs.append("<span class='key-no'>%s ✗ 参考周未开行</span>" % _esc(kt))
            parts.append("<p class='rsum'>站内重点车次在图性：%s</p>" % "　".join(segs))
        if nodata:
            parts.append("<p class='meta'>%s：暂无快照（采集后自动更新）</p>" % "、".join(_md(d) for d in nodata))
        if not slots:
            empty = [d for d in cols if not run_on[d]]
            if empty:
                st = {note_states.get(d) for d in empty}
                parts.append("<p class='meta'>%s：%s</p>" % (
                    "、".join(_md(d) for d in empty),
                    "无直达车次（采集时点实况）" if st == {"unavailable"} else _esc("/".join(sorted(st)))))
            continue
        head = ("<div class='tblwrap'><table class='mx-table'><thead><tr><th>车次</th><th>时刻</th><th>历时</th>"
                "<th>始发</th>")
        for d in cols:
            head += "<th class='mx-h %s'>%s<br><span class='meta'>%s</span></th>" % ("ref" if d in ref else "win", _md(d), _wd(d))
        head += "<th>席别·票价<small>（最近参考日）</small></th></tr></thead><tbody>"
        trs = []
        for si in order:
            t = trains[si]
            alt = "".join("<small class='reno'>%s 起 → <b>%s</b></small>" % (_md(d), _esc(n)) for n, d in t["alt"])
            star = " <span class='key-ok' title='站内重点车次'>★</span>" if any(n in keys for n in slots[si]["nos"]) else ""
            chips = " ".join(_seat_chip({"seat_class": sc, "state": stt, "price_cny": "" if p is None else p})
                             for sc, stt, p in t["s"])
            trs.append("<tr><td><b>%s</b>%s%s</td><td>%s → %s</td><td>%s</td><td>%s</td>%s<td>%s</td></tr>" % (
                _esc(t["no"]), star, alt, _esc(t["dep"]), _esc(t["arr"]), _esc(t["dur"]),
                _esc(t["org"]),
                "".join(_mx_cell(by[(d, run_on[d][si])]) if si in run_on[d] else _mx_cell([]) for d in cols),
                chips))
        parts.append(head + "".join(trs) + "</tbody></table></div>")

    # —— 机票区（多源尽力语义）——
    for r in [x for x in routes if x["type"] == "air"]:
        rid = r["route_id"]
        parts.append("<h3>%s（机票·多源尽力）</h3>" % _esc(r.get("label", rid)))
        ref_recs = [rec for d in ref for rec in grouped.get((rid, d), [])]
        win = [(d, grouped.get((rid, d), [])) for d in dates if d not in ref]
        priced_ref = [x for x in ref_recs if x["state"] == "on_sale"]
        if priced_ref:
            parts.append("<p>参考周 %s～%s：%s</p>" % (
                _md(min(ref)), _md(max(ref)),
                " ｜ ".join("<b>%s</b>：%s/人起" % (_esc(x["source"]), _fmt_price(x["price_cny"])) for x in priced_ref)))
        else:
            srcs = {x["source"]: x for x in ref_recs}
            if srcs:
                parts.append("<div class='blocked'>参考周 %s～%s：<b>未采得</b>——%s。机票免费公开源受限，"
                             "价格以 OTA 实显为准（多源尽力采集口径）。</div>" % (
                                 _md(min(ref)), _md(max(ref)),
                                 "；".join("%s：%s" % (_esc(k), STATE_LABEL.get(v["state"], (v["state"],))[0]) for k, v in srcs.items())))
            else:
                parts.append("<p class='meta'>参考周：暂无快照</p>")
        for d, recs in win:
            if not recs:
                parts.append("<p class='meta'>%s：暂无快照</p>" % _md(d))
                continue
            pr = [x for x in recs if x["state"] == "on_sale"]
            if pr:
                parts.append("<p>%s：%s</p>" % (_md(d), " ｜ ".join(
                    "<b>%s</b>：%s/人起" % (_esc(x["source"]), _fmt_price(x["price_cny"])) for x in pr)))
            else:
                parts.append("<div class='blocked'>%s：<b>未采得</b>——%s。</div>" % (
                    _md(d), "；".join(sorted({x["source"] for x in recs}))))
    return "\n".join(parts)


def render_summary(sites_cfg, latest, all_time):
    dd = ensure_dates(sites_cfg)
    ref = dd["ref_dates"]
    rail_n = sum(1 for s in sites_cfg["sites"] for r in s["routes"] if r["type"] == "rail")
    air_n = sum(1 for s in sites_cfg["sites"] for r in s["routes"] if r["type"] == "air")
    head = ("<p class='meta'>覆盖 %d 站 · 铁路路线 %d 条 · 机票走廊 %d 条 · 数据截止 <b>%s</b>"
            " · 自动采集：每日 06:20 / 09:50 / 13:50 / 20:50（Windows 计划任务 siji-ticket-monitor，当日幂等）</p>"
            % (len(sites_cfg["sites"]), rail_n, air_n, _esc(all_time)))
    notice = ("<div class='notice'>"
              "<b>开售时间线</b>（15 天预售，§11.11）：02-02 去程车票 <b>2027-01-19 起售</b>、"
              "02-08（初三）返程 <b>2027-01-25 起售</b>——<span id='sale-count'></span>。　"
              "<b>参考价口径</b>：参考日 %s～%s（滚动一周·平日，每日自动前移）实采价的<b>并集</b>，"
              "用于横比选型；隔日/星期/调图后开行的车次会标「参考周 N/7 天开行」；春运实价以开售后 12306 实显为准（通常上浮），勿直接预算。"
              "<b>车次号「→」</b>：调图期间 12306 会整体替换车次号（同一车、同时刻同票价，号变了，如 G3724 显示为 T56）——"
              "「→」后为该车在参考周内后续日期的显示号，按时刻识别同一车；购票以 12306 实显为准。"
              "机票多源尽力采集、受阻源如实标注（裁定 TD-071）。<b>走廊语义</b>：12306 查询返回经停走廊全量车（含区间外始发的过途车），逐车已标注真实始发站；乘车点以 12306 实显为准。"
              "<b>用法</b>：①「最优口径」一键切 <b>最低价/最快/适老·白天到</b>（适老＝07:00 后出发、白天到达——4 大 3 老家庭口径）；"
              "②目的地行内直显去/返程最优车次，点行展开「路线×日期」，再点展开「车次×席别」；"
              "③顶部搜索框输车次/站名快速定位；④点表头排序；⑤行内直达各站票务页（车次 × 日期逐格矩阵）。</div>"
              % (_md(min(ref)), _md(max(ref))))
    data = build_summary_data(sites_cfg, latest)
    data["generated_at"] = all_time
    data["spring_depart"] = SPRING_DEPART
    data["spring_return"] = SPRING_RETURN
    json_text = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\u003c")
    stcount = len(sites_cfg["sites"])
    interactive = (
        "<h2 id="'"tm-sec"'">目的地选型视图</h2>"
        "<div class='fbar'>"
        "<span class='seg' id='f-mode' title='目的地行「最优」按哪一口径取：最低价＝参考周最低票价车次；最快＝历时最短；适老＝07:00 后出发且白天到达（老人小孩友好），无符合者退回最快'>"
        "<button type='button' class='fbtn active' data-mode='price'>最低价</button>"
        "<button type='button' class='fbtn' data-mode='fast'>最快</button>"
        "<button type='button' class='fbtn' data-mode='elder'>适老·白天到</button>"
        "</span>"
        "<input type='text' id='f-q' placeholder='车次/站名查找 如 G2942' title='按车次号或站名过滤目的地（子串匹配，命中车次在明细中高亮）'>"
        "<button type='button' class='fbtn' id='f-gz' title='只看出发或到达站含「广州」的线路（广州南/广州/广州东）'>广州往返</button>"
        "<button type='button' class='fbtn' id='f-direct' title='只看参考周有直达高铁车次的目的地'>只看有直达</button>"
        "<label>出发站 <select id='f-from'><option value='all'>全部</option></select></label>"
        "<label>目的站 <select id='f-to'><option value='all'>全部</option></select></label>"
        "<label>始发站 <select id='f-org'><option value='all'>全部</option></select></label>"
        "<label>去程价≤ <select id='f-price'><option value='0'>不限</option>"
        "<option value='300'>¥300</option><option value='600'>¥600</option>"
        "<option value='1000'>¥1000</option><option value='1500'>¥1500</option></select></label>"
        "<label>历时≤ <select id='f-dur'><option value='0'>不限</option>"
        "<option value='180'>3h</option><option value='300'>5h</option>"
        "<option value='420'>7h</option><option value='600'>10h</option></select></label>"
        "<button type='button' class='fbtn' id='f-reset'>重置</button>"
        "</div>"
        "<div class='fchips' id='tm-sites'></div>"
        "<p class='meta' id='tm-count'></p>"
        "<div class='fchips' id='tm-sites-hit'></div>"
        "<div class='tblwrap'><table class='tm-table dv-table'><thead><tr id='tm-head'>"
        "<th data-k='site'>目的地<span class='sind'></span></th>"
        "<th data-k='p_d'>去程最优<span class='sind'></span></th>"
        "<th data-k='p_r'>返程最优<span class='sind'></span></th>"
        "<th data-k='dur'>历时<span class='sind'></span></th>"
        "<th data-k='spring'>春运窗口<span class='sind'></span></th>"
        "<th data-k='air' class='hide-m'>机票<span class='sind'></span></th>"
        "</tr></thead><tbody id='tm-body'></tbody></table></div>"
        "<div id='tm-data' hidden>" + json_text + "</div>"
        "<script>" + _SUMMARY_JS + "</script>")
    return head + notice + interactive


def generate(sites_cfg, log=print):
    ensure_dates(sites_cfg)
    dates = sites_cfg["defaults"]["all_dates"]
    latest = load_latest(MONITOR_ROOT)
    brand = extract_brand()
    all_time = max((rec["collected_at"] for rec in latest.values()), default="（无快照）")
    ref = sites_cfg["defaults"]["ref_dates"]
    notice = ("<div class='notice'><b>开售时间线</b>（15 天预售，§11.11）：02-02 去程车票 <b>2027-01-19 起售</b>；"
              "02-08（初三）返程 <b>2027-01-25 起售</b>；01-29/01-31 更早——未开售日期本页记「未开售」，开售后每日快照自动捕捉价格与候补变化。<br>"
              "<b>参考日窗口</b>：%s～%s（滚动一周·平日参考价，每日自动前移一格）。矩阵逐格＝当日最低票价与票况；"
              "「·」＝当日不开行（隔日/星期车次）；★＝站内重点车次。"
              "车次号后的「<b>日期 起 → 新号</b>」＝该车后续日期的 12306 显示号（调图期间 12306 会整体替换车次号，同时刻同票价；"
              "本页按时刻识别同一车）——购票以 12306 实显为准。</div>" % (_md(min(ref)), _md(max(ref))))
    written = []
    for s in sites_cfg["sites"]:
        site = s["site"]
        scfg = {"routes": [dict(r) for r in s["routes"]], "dates": dates, "ref_dates": ref}
        grouped = _group_site(latest, site)
        body = render_site(site, scfg, grouped, all_time)
        toc = " ｜ ".join(
            "<a href=\"#top\">%s</a>" % _esc(r.get("label", r["route_id"])[:18])
            for r in s["routes"])
        page = PAGE_TMPL.format(
            title="%s·春运票务监测 | XBrain 四季景点" % site,
            css=_CSS, brand=brand, site=site,
            site_routes="铁路路线 %d 条＋机票走廊 %d 条" % (
                sum(1 for r in s["routes"] if r["type"] == "rail"),
                sum(1 for r in s["routes"] if r["type"] == "air")),
            data_time=all_time, notice=notice, toc=toc, body=body,
        )
        out = REPO_ROOT / "四季景点" / SITE_DIRS[site] / "tickets.html"
        out.write_text(page, encoding="utf-8")
        written.append(str(out))
        log("[report] 写出 %s" % out)
    # 全局汇总页（范围扩展 km 2026-12-18）：品牌链接相对层级修正为门户根
    brand_sum = brand.replace('href="../index.html"', 'href="index.html"', 1)
    sum_page = SUMMARY_TMPL.format(
        title="四季景点·春运票务汇总（%d 站） | XBrain" % len(sites_cfg["sites"]),
        stcount=len(sites_cfg["sites"]),
        css=_SUMMARY_CSS, brand=brand_sum, notice="",
        body=render_summary(sites_cfg, latest, all_time),
    )
    SUMMARY_OUT.write_text(sum_page, encoding="utf-8")
    written.append(str(SUMMARY_OUT))
    log("[report] 写出 %s（全局汇总）" % SUMMARY_OUT)
    return {"pages": len(written), "records": len(latest), "rail_routes": sum(
        1 for s in sites_cfg["sites"] for r in s["routes"] if r["type"] == "rail"), "data_time": all_time}


if __name__ == "__main__":
    cfg = json.loads((MONITOR_ROOT / "sites.json").read_text(encoding="utf-8"))
    print(json.dumps(generate(cfg), ensure_ascii=False))
