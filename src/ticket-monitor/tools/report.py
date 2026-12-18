# -*- coding: utf-8 -*-
"""SPEC-068 票务页生成器：监测数据库现值 → 12 张 四季景点/<站>/tickets.html。

单文件自包含（内联 CSS、零外链字体/JS——TD-034 教训、零图片）；
品牌四件套从山西站 index.html 原文提取注入（单一事实源，S3.1 断言兼容）；
诚实语义：未采得/受阻/未开售一律显式呈现（AC6），不虚构价格。
"""
import html
import json
import re
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import now_iso  # noqa: E402
from index_db import load_latest  # noqa: E402

MONITOR_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = MONITOR_ROOT.parent.parent          # 仓库根
BRAND_SRC = REPO_ROOT / "四季景点" / "山西春节家庭游" / "index.html"
SITE_DIRS = {
    "山西": "山西春节家庭游", "青岛": "青岛春节家庭游", "宁波": "宁波春节家庭游",
    "甘肃": "甘肃春节家庭游", "潮汕": "潮州汕头春节家庭游", "三峡": "长江三峡家庭游",
    "滇线": "滇线春节家庭游", "贵州": "贵州春节家庭游", "湖南": "湖南春节家庭游",
    "厦门": "厦门春节家庭游", "广西": "广西春节家庭游", "延吉": "延吉春节六日游",
}
STATE_LABEL = {
    "on_sale": ("在售", "#0a7d43"), "standby": ("候补", "#b96a00"),
    "not_yet": ("未开售", "#6b7280"), "unavailable": ("无票/无直达", "#9d2f2f"),
    "source_blocked": ("源受阻", "#6b7280"),
}
STATE_BG = {
    "on_sale": "#e8f6ee", "standby": "#fff3e0", "not_yet": "#f1f2f4",
    "unavailable": "#fdeeee", "source_blocked": "#f1f2f4",
}

_CSS = """
:root{--ink:#1c2330;--muted:#667085;--line:#e4e7ec;--bg:#f7f8fa;--card:#ffffff;--accent:#1a5fb4}
*{box-sizing:border-box}html{word-break:break-word}
body{margin:0;padding:0 12px 40px;background:var(--bg);color:var(--ink);
 font:16px/1.65 "PingFang SC","Microsoft YaHei","Noto Sans CJK SC",sans-serif;max-width:980px}
a{color:var(--accent)}
.xbrain-brand{display:inline-flex;align-items:center;gap:10px;padding:8px 14px;border:1px solid var(--line);
 border-radius:12px;background:var(--card);text-decoration:none;color:var(--ink);margin-bottom:4px}
.xbrain-brand svg{width:30px;height:30px}
.xbrain-text{font-weight:700;letter-spacing:1px}
h1{font-size:22px;margin:18px 0 6px}h2{font-size:19px;margin:28px 0 10px;border-left:4px solid var(--accent);padding-left:10px}
h3{font-size:16px;margin:20px 0 8px;color:#333a48}
.meta{color:var(--muted);font-size:13.5px}
.notice{background:#fff9ec;border:1px solid #ecd9a0;border-radius:10px;padding:10px 14px;font-size:14px;margin:14px 0}
.blocked{background:#f1f2f4;border:1px dashed #c4c9d4;border-radius:10px;padding:10px 14px;font-size:14px;margin:10px 0}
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
<nav class="nav"><a href="index.html">← 返回本站首页</a>｜<a href="../春节家庭游/index.html">春节家庭游线路池</a></nav>
<h1>{site}·春运票务监测</h1>
<p class="meta">监测范围：{site_routes}｜数据截止：<b>{data_time}</b>｜采集程序：src/ticket-monitor（SPEC-068）
｜本页由监测数据库每轮自动再生成，改这里没用——改 sites.json。</p>
{notice}
<nav class="toc"><b>本页目录：</b>{toc}</nav>
{body}
<footer>
票价与余票为采集时点快照，<b>春运实时价与时刻以 12306、航司与购票平台实显为准</b>；机票为多源尽力采集，
未采得与源受阻显式标注、不虚构。取数约定：同键（站×路线×日期×车次×席别）取采集时点最新一条。
数据文件：src/ticket-monitor/data/records-all.jsonl（gitignore 本地面）。<br>
related: <a href="index.html">{site}子站</a> ｜ <a href="../index.html">四季景点门户</a> ｜
<a href="../春节家庭游/index.html">春节·家庭游线路池</a> ｜ 参考: SPEC-068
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


# ============ 全局票务汇总页（SPEC-068 范围扩展，km 2026-12-18 指令） ============
SUMMARY_OUT = REPO_ROOT / "四季景点" / "票务汇总.html"
CANARY_DATE = "2026-12-25"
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
<h1>四季景点·春运票务汇总（12 站）</h1>
<p class="meta">全局决策视图：12 个春节子站高铁/机票票务监测一屏横比｜采集程序：src/ticket-monitor（SPEC-068）
｜本页由监测数据库每轮自动再生成；逐站明细点各站「票务页」。</p>
{notice}
{body}
<footer>
票价与余票为采集时点快照，<b>春运实时价与时刻以 12306、航司与购票平台实显为准</b>；机票为多源尽力采集，
未采得与源受阻显式标注、不虚构。取数约定：同键（站×路线×日期×车次×席别）取采集时点最新一条。
数据文件：src/ticket-monitor/data/records-all.jsonl（gitignore 本地面）。<br>
related: <a href="index.html">四季景点门户</a> ｜ <a href="春节家庭游/index.html">春节·家庭游线路池</a> ｜ 参考: SPEC-068
</footer>
</body>
</html>
"""


def _fnum(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _spring_chip(site, ids, date, latest):
    if not ids:
        return "<span class='meta'>—</span>"
    recs = [rec for k, rec in latest.items()
            if k[0] == site and k[1] in ids and k[2] == date]
    if not recs:
        return "<span class='meta'>无快照</span>"
    sts = {r["state"] for r in recs}
    if sts <= {"not_yet"}:
        return _chip("not_yet")
    if "on_sale" in sts:
        return _chip("on_sale")
    if "standby" in sts:
        return _chip("standby")
    return _chip("unavailable")


def _dur_min(d):
    try:
        h, m = str(d).split(":")
        return int(h) * 60 + int(m)
    except (ValueError, AttributeError):
        return None


def build_summary_data(sites_cfg, latest):
    """汇总页数据面：rows = 路线×日期 聚合行（含校验日车次级席别明细），供前端筛选。"""
    all_dates = sites_cfg["defaults"]["all_dates"]
    grouped = {}
    for key, rec in latest.items():
        grouped.setdefault((key[0], key[1], key[2]), []).append((key[3], rec))
    rows = []
    stations = []
    for s in sites_cfg["sites"]:
        site = s["site"]
        stations.append({"site": site, "dir": SITE_DIRS[site]})
        for r in s["routes"]:
            rid, rtype = r["route_id"], r["type"]
            label, direction = r.get("label", rid), r.get("direction", "")
            for date in all_dates:
                recs = grouped.get((site, rid, date), [])
                base = {"site": site, "dir": SITE_DIRS[site], "rid": rid,
                        "label": label, "direction": direction, "type": rtype,
                        "date": date,
                        "from": r.get("from") or r.get("from_city", ""),
                        "to": r.get("to") or r.get("to_city", "")}
                if rtype == "air":
                    st = recs[0][1]["state"] if recs else "no_data"
                    base.update({"state": st, "ntrains": 0, "min_price": None,
                                 "min_price_seat": "", "min_price_no": "",
                                 "min_dur": None, "trains": [], "note": ""})
                    rows.append(base)
                    continue
                trains = {}
                not_yet = False
                for svc, rec in recs:
                    if not svc:
                        if rec["state"] == "not_yet":
                            not_yet = True
                        continue
                    t = trains.setdefault(svc, {"no": svc, "dep": rec["dept_time"],
                                                "arr": rec["arr_time"],
                                                "dur": rec["duration"], "s": []})
                    if rec["seat_class"]:
                        p = rec["price_cny"]
                        p = float(p) if p not in ("", None) else None
                        t["s"].append([rec["seat_class"], rec["state"], p])
                if not trains:
                    st = "not_yet" if not_yet else "unavailable"
                    note = ("未开售（开售后自动出实价）" if not_yet
                            else "无直达车次（采集时点）")
                    base.update({"state": st, "ntrains": 0, "min_price": None,
                                 "min_price_seat": "", "min_price_no": "",
                                 "min_dur": None, "trains": [], "note": note})
                    rows.append(base)
                    continue
                tlist = sorted(trains.values(),
                               key=lambda t: (_dur_min(t["dur"]) if _dur_min(t["dur"]) is not None else 9999))
                seat_states = set()
                best = None  # (price, seat, no)
                for t in tlist:
                    for seat, stt, p in t["s"]:
                        seat_states.add(stt)
                        if p is not None and (best is None or p < best[0]):
                            best = (p, seat, t["no"])
                st = ("on_sale" if "on_sale" in seat_states
                      else "standby" if "standby" in seat_states else "unavailable")
                d0 = _dur_min(tlist[0]["dur"])
                base.update({"state": st, "ntrains": len(tlist),
                             "min_price": best[0] if best else None,
                             "min_price_seat": best[1] if best else "",
                             "min_price_no": best[2] if best else "",
                             "min_dur": d0, "trains": tlist, "note": ""})
                rows.append(base)
    return {"generated_at": "", "canary": CANARY_DATE,
            "stations": stations, "rows": rows}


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
"""

_SUMMARY_JS = r"""(function () {
  'use strict';
  function el(id) { return document.getElementById(id); }
  var DATA = JSON.parse(el('tm-data').textContent);
  var ROWS = DATA.rows;
  var ST = { sites: {}, dir: 'all', date: 'all', st: 'all', price: 0, dur: 0, type: 'all', from: 'all', to: 'all', gz: false };
  var SORT = { key: null, dir: 1 };
  var STRANK = { on_sale: 0, standby: 1, unavailable: 2, not_yet: 3, source_blocked: 4, no_data: 5 };
  var SLabel = { on_sale: '在售', standby: '候补', not_yet: '未开售', unavailable: '无票/无直达', source_blocked: '源受阻', no_data: '无快照' };
  var SColor = { on_sale: '#0a7d43', standby: '#b96a00', not_yet: '#6b7280', unavailable: '#9d2f2f', source_blocked: '#6b7280', no_data: '#6b7280' };
  var SBg = { on_sale: '#e8f6ee', standby: '#fff3e0', not_yet: '#f1f2f4', unavailable: '#fdeeee', source_blocked: '#f1f2f4', no_data: '#f1f2f4' };

  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  function chip(st, extra) {
    var c = SColor[st] || '#6b7280';
    var b = SBg[st] || '#f1f2f4';
    return '<span class="chip" style="color:' + c + ';background:' + b + ';border-color:' + c + '44">'
      + (SLabel[st] || esc(st)) + (extra ? '·' + extra : '') + '</span>';
  }
  function fmtDur(m) {
    if (m == null) return '—';
    var h = Math.floor(m / 60);
    var r = m % 60;
    return h + 'h' + (r ? r + 'm' : '');
  }
  function shortDate(d) { return String(d).slice(5); }
  function dirName(d) { return d === 'depart' ? '去程' : d === 'return' ? '返程' : d === 'local' ? '境内段' : '—'; }
  function sitesChosen() { for (var k in ST.sites) { return true; } return false; }
  function matchRow(r) {
    if (sitesChosen() && !ST.sites[r.site]) return false;
    if (ST.dir !== 'all' && r.direction !== ST.dir) return false;
    if (ST.date !== 'all' && r.date !== ST.date) return false;
    if (ST.type !== 'all' && r.type !== ST.type) return false;
    if (ST.st !== 'all' && r.state !== ST.st) return false;
    if (ST.price > 0 && !(r.min_price != null && r.min_price <= ST.price)) return false;
    if (ST.dur > 0 && !(r.min_dur != null && r.min_dur <= ST.dur)) return false;
    if (ST.from !== 'all' && r.from !== ST.from) return false;
    if (ST.to !== 'all' && r.to !== ST.to) return false;
    if (ST.gz && String(r.from).indexOf('广州') < 0 && String(r.to).indexOf('广州') < 0) return false;
    return true;
  }
  function sortVal(r, k) {
    if (k === 'site') return r.site;
    if (k === 'from') return r.from;
    if (k === 'to') return r.to;
    if (k === 'date') return r.date;
    if (k === 'st') return STRANK[r.state] != null ? STRANK[r.state] : null;
    if (k === 'n') return r.ntrains ? r.ntrains : null;
    if (k === 'price') return r.min_price;
    if (k === 'dur') return r.min_dur;
    return null;
  }
  function updateSortInd() {
    var ths = el('tm-head').children;
    for (var i = 0; i < ths.length; i++) {
      var k = ths[i].getAttribute('data-k');
      ths[i].className = (SORT.key && k === SORT.key) ? (SORT.dir > 0 ? 'sorted-asc' : 'sorted-desc') : '';
    }
  }
  function detailHtml(r) {
    if (r.type === 'air') {
      return '<p class="meta">机票走廊——' + chip(r.state)
        + ' 免费公开源受限（多源尽力口径，源裁定见 TD-071），价格以 OTA 实显为准。</p>';
    }
    if (!r.trains || !r.trains.length) {
      return '<p class="meta">' + esc(r.note || '无车次明细') + '</p>';
    }
    var h = '<div class="tblwrap"><table><thead><tr><th>车次</th><th>时刻</th><th>历时</th>'
      + '<th>席别·状态·票价</th></tr></thead><tbody>';
    for (var i = 0; i < r.trains.length; i++) {
      var t = r.trains[i];
      h += '<tr><td><b>' + esc(t.no) + '</b></td><td>' + esc(t.dep) + ' → ' + esc(t.arr)
        + '</td><td>' + esc(t.dur) + '</td><td>';
      for (var j = 0; j < t.s.length; j++) {
        h += chip(t.s[j][1], t.s[j][2] != null ? '¥' + t.s[j][2] : '') + ' ';
      }
      h += '</td></tr>';
    }
    return h + '</tbody></table></div>';
  }
  function rowHtml(r, i) {
    var price = r.min_price != null
      ? '<b>¥' + r.min_price + '</b><span class="meta">（' + esc(r.min_price_no) + '·' + esc(r.min_price_seat) + '）</span>'
      : '<span class="empty">—</span>';
    return '<tr class="rrow" data-i="' + i + '">'
      + '<td><a href="' + esc(r.dir) + '/tickets.html">' + esc(r.site) + '</a></td>'
      + '<td>' + esc(r.label) + '<span class="meta">[' + dirName(r.direction)
      + '·' + (r.type === 'air' ? '机票' : '高铁') + ']</span></td>'
      + '<td>' + esc(r.from || '—') + '</td>'
      + '<td>' + esc(r.to || '—') + '</td>'
      + '<td>' + shortDate(r.date) + '</td>'
      + '<td>' + chip(r.state) + '</td>'
      + '<td>' + (r.ntrains || '—') + '</td>'
      + '<td>' + price + '</td>'
      + '<td>' + fmtDur(r.min_dur) + '</td></tr>'
      + '<tr class="rdet"><td colspan="9"><div class="rdet-box" id="rdet-' + i + '"></div></td></tr>';
  }
  function render() {
    var list = [];
    for (var i = 0; i < ROWS.length; i++) { if (matchRow(ROWS[i])) list.push(i); }
    if (SORT.key) {
      list.sort(function (a, b) {
        var va = sortVal(ROWS[a], SORT.key);
        var vb = sortVal(ROWS[b], SORT.key);
        if (va == null && vb == null) return 0;
        if (va == null) return 1;
        if (vb == null) return -1;
        var c = (typeof va === 'number') ? va - vb : (va < vb ? -1 : va > vb ? 1 : 0);
        return c * SORT.dir;
      });
    }
    updateSortInd();
    var html = '';
    var hit = {};
    for (var k = 0; k < list.length; k++) {
      html += rowHtml(ROWS[list[k]], list[k]);
      hit[ROWS[list[k]].site] = (hit[ROWS[list[k]].site] || 0) + 1;
    }
    if (!list.length) {
      html = '<tr><td colspan="9"><span class="empty">无匹配行——放宽筛选条件试试。</span></td></tr>';
    }
    el('tm-body').innerHTML = html;
    var n = 0;
    var p;
    var hits = '';
    for (p in hit) {
      n++;
      var d = '';
      for (var q = 0; q < DATA.stations.length; q++) {
        if (DATA.stations[q].site === p) d = DATA.stations[q].dir;
      }
      hits += '<a class="fchip active" href="' + esc(d) + '/tickets.html">' + esc(p) + ' ' + hit[p] + '</a> ';
    }
    el('tm-count').innerHTML = '匹配 <b>' + list.length + '</b> 行 · 覆盖 <b>' + n + '</b> 站';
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
  function bindSelect(id, key, cast) {
    el(id).addEventListener('change', function (e) {
      ST[key] = cast ? cast(e.target.value) : e.target.value;
      render();
    });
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
  function reset() {
    ST.sites = {}; ST.dir = 'all'; ST.date = 'all'; ST.st = 'all';
    ST.price = 0; ST.dur = 0; ST.type = 'all';
    ST.from = 'all'; ST.to = 'all'; ST.gz = false;
    SORT.key = null; SORT.dir = 1;
    var ids = ['f-dir', 'f-date', 'f-st', 'f-type', 'f-from', 'f-to'];
    for (var i = 0; i < ids.length; i++) el(ids[i]).value = 'all';
    el('f-price').value = '0';
    el('f-dur').value = '0';
    el('f-gz').className = 'fbtn';
    var chips = el('tm-sites').children;
    for (var j = 0; j < chips.length; j++) chips[j].className = 'fchip';
    render();
  }
  function bindExpand() {
    el('tm-body').addEventListener('click', function (e) {
      var t = e.target;
      while (t && !(t.getAttribute && t.getAttribute('data-i') != null
        && String(t.className).indexOf('rrow') >= 0)) {
        t = t.parentElement;
      }
      if (!t) return;
      var i = t.getAttribute('data-i');
      var box = el('rdet-' + i);
      if (!box.getAttribute('data-done')) {
        box.innerHTML = detailHtml(ROWS[Number(i)]);
        box.setAttribute('data-done', '1');
      }
      var open = box.style.display !== 'block';
      box.style.display = open ? 'block' : 'none';
      var tr = t.nextElementSibling;
      if (tr) tr.style.display = open ? '' : 'none';
    });
  }
  buildSiteChips();
  fillStationSelect('f-from', 'from');
  fillStationSelect('f-to', 'to');
  bindSelect('f-dir', 'dir');
  bindSelect('f-date', 'date');
  bindSelect('f-st', 'st');
  bindSelect('f-price', 'price', Number);
  bindSelect('f-dur', 'dur', Number);
  bindSelect('f-type', 'type');
  bindSelect('f-from', 'from');
  bindSelect('f-to', 'to');
  el('f-gz').addEventListener('click', function () {
    ST.gz = !ST.gz;
    el('f-gz').className = ST.gz ? 'fbtn active' : 'fbtn';
    render();
  });
  el('f-reset').addEventListener('click', reset);
  bindThSort();
  bindExpand();
  render();
  window.__tm = { ROWS: ROWS, ST: ST, SORT: SORT, matchRow: matchRow, render: render };
})();
"""


def render_summary(sites_cfg, latest, all_time):
    rail_n = sum(1 for s in sites_cfg["sites"] for r in s["routes"] if r["type"] == "rail")
    air_n = sum(1 for s in sites_cfg["sites"] for r in s["routes"] if r["type"] == "air")
    head = ("<p class='meta'>覆盖 %d 站 · 干线高铁路线 %d 条 · 机票走廊 %d 条 · 数据截止 <b>%s</b>"
            " · 自动采集：每日 06:20 / 09:50 / 13:50 / 20:50（Windows 计划任务 siji-ticket-monitor，当日幂等）</p>"
            % (len(sites_cfg["sites"]), rail_n, air_n, _esc(all_time)))
    notice = ("<div class='notice'><b>开售时间线</b>（15 天预售，§11.11）：02-02 去程车票 <b>2027-01-19 起售</b>、"
              "02-08（初三）返程 <b>2027-01-25 起售</b>——当前全部春运日期未开售，开售后本页每日快照自动刷新实价与候补状态。</div>"
              "<div class='notice'><b>参考价口径</b>：表中票价为校验日 %s（平日、真实可购）实采价，用于跨站横向比选与解析链路验证；"
              "<b>春运实际票价以开售后 12306 实显为准</b>（春运价通常较平日上浮，勿以本列直接预算）。</div>" % CANARY_DATE)
    trs = []
    for s in sites_cfg["sites"]:
        site = s["site"]
        dir_ = SITE_DIRS[site]
        rail = [r for r in s["routes"] if r["type"] == "rail"]
        air = [r for r in s["routes"] if r["type"] == "air"]
        dep_ids = {r["route_id"]: r for r in rail if r.get("direction") == "depart"}
        ret_ids = {r["route_id"] for r in rail if r.get("direction") == "return"}
        # 校验日去程最低价（二等优先语义＝直接取全席别最低并标注席别）
        best = None
        for k, rec in latest.items():
            if k[0] == site and k[1] in dep_ids and k[2] == CANARY_DATE and k[3]:
                p = _fnum(rec["price_cny"])
                if p is not None and (best is None or p < best[0]):
                    best = (p, rec["seat_class"], k[3])
        if best:
            price_html = ("<b>¥%g</b> 起<span class='meta'>（%s·%s）</span>"
                          % (best[0], _esc(best[2]), _esc(best[1])))
        else:
            has_train = any(k[0] == site and k[1] in dep_ids and k[2] == CANARY_DATE and k[3]
                            for k in latest)
            price_html = "<span class='empty'>%s</span>" % (
                "有车次（价格未解析）" if has_train else "无直达车次/未采得")
        # 春运窗口状态（02-02 去 / 02-08 返）
        st_d = _spring_chip(site, set(dep_ids), SPRING_DEPART, latest)
        st_r = _spring_chip(site, ret_ids, SPRING_RETURN, latest) if ret_ids else "<span class='meta'>—</span>"
        # 机票（多源尽力语义）
        air_ids = {r["route_id"] for r in air}
        if not air_ids:
            air_html = "<span class='meta'>—（纯高铁口径）</span>"
        else:
            ab = None
            blocked = 0
            for k, rec in latest.items():
                if k[0] == site and k[1] in air_ids:
                    if rec["state"] == "on_sale":
                        p = _fnum(rec["price_cny"])
                        if p is not None and (ab is None or p < ab[0]):
                            ab = (p, rec["source"])
                    elif rec["state"] == "source_blocked":
                        blocked += 1
            if ab:
                air_html = "<b>¥%g</b> 起<span class='meta'>（%s）</span>" % (ab[0], _esc(ab[1]))
            else:
                air_html = ("<span class='empty'>未采得</span><span class='meta'>·源受阻 %d 查询（原因见各站票务页）</span>"
                            % blocked)
        trs.append(
            "<tr><td><b>%s</b></td><td>%s</td><td>%s %s</td><td>%s</td>"
            "<td><a href='%s/tickets.html'>票务页</a> · <a href='%s/index.html'>子站</a></td></tr>"
            % (_esc(site), price_html, st_d, st_r, air_html, _esc(dir_), _esc(dir_)))
    body = (head + notice +
            "<h2>总览矩阵（12 站静态横比）</h2>"
            "<div class='tblwrap'><table><thead><tr><th>站</th>"
            "<th>高铁参考价（校验日 %s · 去程最低席别）</th>"
            "<th>春运窗口（02-02 去｜02-08 返）</th><th>机票（多源尽力）</th><th>入口</th>"
            "</tr></thead><tbody>%s</tbody></table></div>"
            "<h2>跨站速读</h2>"
            "<div class='notice'>① 直达高铁覆盖：除长江三峡（站内口径「中转双轨」）外的 11 站均有干线直达/动卧口径；"
            "② 机票三源（携程/去哪儿/南航 H5）首轮全部受阻（432 whaleguard / 404），全部走廊显式「未采得」——"
            "源扩展裁定在 TD-071 待 km 提供渠道；③ 高铁席别余票与票价明细、境内段（平遥/敦煌/建水等）逐站见各票务页。</div>")
    body = body % (CANARY_DATE, "".join(trs))
    # —— 全维度明细（交互筛选，范围扩展② km 2026-12-18） ——
    date_opts = "".join(
        "<option value='%s'>%s%s</option>" % (d, d[5:], ("（校验日）" if d == CANARY_DATE else ""))
        for d in sites_cfg["defaults"]["all_dates"])
    data = build_summary_data(sites_cfg, latest)
    data["generated_at"] = all_time
    json_text = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    interactive = (
        "<h2 id="'"tm-sec"'">全维度明细（点表头排序·多维筛选选站·点行展开车次级席别明细）</h2>"
        "<div class='fbar'>"
        "<label>方向 <select id='f-dir'><option value='all'>全部</option>"
        "<option value='depart'>去程</option><option value='return'>返程</option>"
        "<option value='local'>境内段</option></select></label>"
        "<label>日期 <select id='f-date'><option value='all'>全部</option>" + date_opts + "</select></label>"
        "<label>票况 <select id='f-st'><option value='all'>全部</option>"
        "<option value='on_sale'>有票</option><option value='standby'>候补</option>"
        "<option value='unavailable'>无票·无直达</option><option value='not_yet'>未开售</option></select></label>"
        "<label>出发站 <select id='f-from'><option value='all'>全部</option></select></label>"
        "<label>目的站 <select id='f-to'><option value='all'>全部</option></select></label>"
        "<label>价格≤ <select id='f-price'><option value='0'>不限</option><option value='300'>¥300</option>"
        "<option value='600'>¥600</option><option value='1000'>¥1000</option>"
        "<option value='1500'>¥1500</option></select></label>"
        "<label>历时≤ <select id='f-dur'><option value='0'>不限</option><option value='180'>3h</option>"
        "<option value='360'>6h</option><option value='600'>10h</option></select></label>"
        "<label>类型 <select id='f-type'><option value='all'>全部</option>"
        "<option value='rail'>高铁</option><option value='air'>机票</option></select></label>"
        "<button type='button' class='fbtn' id='f-gz' title='只看出发或到达站含「广州」的行（广州南/广州/广州东等）'>广州往返</button>"
        "<button type='button' class='fbtn' id='f-reset'>重置</button>"
        "</div>"
        "<div class='fchips' id='tm-sites'></div>"
        "<p class='meta' id='tm-count'></p>"
        "<div class='fchips' id='tm-sites-hit'></div>"
        "<div class='tblwrap'><table class='tm-table'><thead><tr id='tm-head'>"
        "<th data-k='site'>站<span class='sind'></span></th><th>路线</th>"
        "<th data-k='from'>出发站<span class='sind'></span></th>"
        "<th data-k='to'>目的站<span class='sind'></span></th>"
        "<th data-k='date'>日期<span class='sind'></span></th>"
        "<th data-k='st'>票况<span class='sind'></span></th>"
        "<th data-k='n'>车次<span class='sind'></span></th>"
        "<th data-k='price'>最低价<span class='sind'></span></th>"
        "<th data-k='dur'>最快历时<span class='sind'></span></th></tr></thead>"
        "<tbody id='tm-body'></tbody></table></div>"
        "<div id='tm-data' hidden>" + json_text + "</div>"
        "<script>" + _SUMMARY_JS + "</script>")
    return body + interactive


def _esc(v):
    return html.escape(str(v), quote=True)


def _chip(state, extra=""):
    label, color = STATE_LABEL.get(state, (state, "#6b7280"))
    bg = STATE_BG.get(state, "#f1f2f4")
    return ('<span class="chip" style="color:%s;background:%s;border-color:%s44">%s%s</span>'
            % (color, bg, color, _esc(label), ("·" + extra) if extra else ""))


def _fmt_price(v):
    if v in ("", None):
        return ""
    try:
        return "¥%g" % float(v)
    except (TypeError, ValueError):
        return _esc(v)


def render_site(site, cfg, latest, all_time):
    routes = cfg["routes"]
    rail = [r for r in routes if r["type"] == "rail"]
    air = [r for r in routes if r["type"] == "air"]
    parts = []

    # —— 高铁区（按 方向/日期/车次 三层组织）——
    for r in rail:
        rid = r["route_id"]
        parts.append("<h3>%s%s</h3>" % (_esc(r.get("label", rid)),
                                        ' <span class="meta">[%s]</span>' % _esc(r.get("direction", ""))))
        any_row = False
        for date in cfg["dates"]:
            rows = {}
            for key, rec in latest.items():
                if key[0] == site and key[1] == rid and key[2] == date and key[3]:
                    rows.setdefault(key[3], []).append(rec)
            if not rows:
                empty_rec = next((rec for k, rec in latest.items()
                                  if k[0] == site and k[1] == rid and k[2] == date), None)
                if empty_rec:
                    st = empty_rec["state"]
                    parts.append("<p class='meta'>%s：%s（%s）</p>" % (
                        date, "未开售" if st == "not_yet" else "无直达车次（采集时点实况）",
                        _esc(empty_rec.get("extra_json", ""))[:80]))
                else:
                    parts.append("<p class='meta'>%s：暂无快照</p>" % date)
                continue
            any_row = True
            trs = []
            for svc, recs in sorted(rows.items(), key=lambda kv: kv[1][0]["dept_time"]):
                r0 = recs[0]
                chips = []
                for rec in sorted(recs, key=lambda x: x["seat_class"]):
                    chips.append(_chip(rec["state"], _fmt_price(rec["price_cny"])))
                trs.append("<tr><td><b>%s</b></td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
                    _esc(svc),
                    _esc(r0["dept_time"]) + " → " + _esc(r0["arr_time"]),
                    _esc(r0["duration"]),
                    _esc(r0["dept_station"]) + " → " + _esc(r0["arr_station"]),
                    " ".join(chips) or '<span class="empty">—</span>'))
            parts.append("<div class='tblwrap'><table><thead><tr><th>日期 <b>%s</b></th><th>时刻</th>"
                         "<th>历时</th><th>区间</th><th>席别·状态·票价</th></tr></thead><tbody>%s</tbody></table></div>"
                         % (date, "".join(trs)))
        if not any_row:
            parts.append("<p class='meta'>该路线暂无车次级快照。</p>")

    # —— 机票区（多源尽力语义）——
    for r in air:
        rid = r["route_id"]
        parts.append("<h3>%s（机票·多源尽力）</h3>" % _esc(r.get("label", rid)))
        for date in cfg["dates"]:
            recs = [rec for k, rec in latest.items()
                    if k[0] == site and k[1] == rid and k[2] == date]
            if not recs:
                parts.append("<p class='meta'>%s：暂无快照</p>" % date)
                continue
            priced = [x for x in recs if x["state"] == "on_sale"]
            if priced:
                items = " ｜ ".join(
                    "<b>%s</b>：%s%s" % (_esc(x["source"]), _fmt_price(x["price_cny"]),
                                        ("/人起" if x["source"] else ""))
                    for x in priced)
                parts.append("<p>%s：<span class='chip' style='color:#0a7d43;background:#e8f6ee'>%s</span></p>"
                             % (date, items))
            else:
                reasons = "；".join(
                    "%s：%s(HTTP %s)" % (x["source"],
                                        STATE_LABEL.get(x["state"], (x["state"],))[0],
                                        _esc(x.get("extra_json", "")[:70]))
                    for x in recs)
                parts.append("<div class='blocked'>%s：<b>未采得</b>——%s。机票免费公开源受限，"
                             "价格以 OTA 实显为准（多源尽力采集口径，km 2026-12-18 实答）。</div>" % (date, reasons))

    return "\n".join(parts)


def generate(sites_cfg, log=print):
    latest = load_latest(MONITOR_ROOT)
    brand = extract_brand()
    all_time = max((rec["collected_at"] for rec in latest.values()), default="（无快照）")
    rail_routes = sum(1 for s in sites_cfg["sites"] for r in s["routes"] if r["type"] == "rail")
    air_routes = sum(1 for s in sites_cfg["sites"] for r in s["routes"] if r["type"] == "air")
    notice = ("<div class='notice'><b>开售时间线</b>（15 天预售，§11.11）：02-02 去程车票 "
              "<b>2027-01-19 起售</b>；02-08（初三）返程 <b>2027-01-25 起售</b>；01-29/01-31 更早——"
              "未开售日期本页记「未开售」，开售后每日快照自动捕捉价格与候补变化。</div>")
    written = []
    for s in sites_cfg["sites"]:
        site = s["site"]
        s_routes = [dict(r, dates=sites_cfg["defaults"]["all_dates"]) for r in s["routes"]]
        scfg = {"routes": s_routes, "dates": sites_cfg["defaults"]["all_dates"]}
        body = render_site(site, scfg, latest, all_time)
        toc = " ｜ ".join(
            "<a href=\"#top\">%s</a>" % _esc(r.get("label", r["route_id"])[:18])
            for r in s_routes)
        page = PAGE_TMPL.format(
            title="%s·春运票务监测 | XBrain 四季景点" % site,
            css=_CSS, brand=brand, site=site,
            site_routes="高铁路线 %d 条＋机票走廊 %d 条" % (
                sum(1 for r in s_routes if r["type"] == "rail"),
                sum(1 for r in s_routes if r["type"] == "air")),
            data_time=all_time, notice=notice, toc=toc, body=body,
        )
        out = REPO_ROOT / "四季景点" / SITE_DIRS[site] / "tickets.html"
        out.write_text(page, encoding="utf-8")
        written.append(str(out))
        log("[report] 写出 %s" % out)
    # 全局汇总页（范围扩展 km 2026-12-18）：品牌链接相对层级修正为门户根
    brand_sum = brand.replace('href="../index.html"', 'href="index.html"', 1)
    sum_page = SUMMARY_TMPL.format(
        title="四季景点·春运票务汇总（12 站） | XBrain",
        css=_SUMMARY_CSS, brand=brand_sum, notice="",
        body=render_summary(sites_cfg, latest, all_time),
    )
    SUMMARY_OUT.write_text(sum_page, encoding="utf-8")
    written.append(str(SUMMARY_OUT))
    log("[report] 写出 %s（全局汇总）" % SUMMARY_OUT)
    return {"pages": len(written), "records": len(latest), "rail_routes": rail_routes,
            "air_routes": air_routes, "data_time": all_time}


if __name__ == "__main__":
    cfg = json.loads((MONITOR_ROOT / "sites.json").read_text(encoding="utf-8"))
    print(json.dumps(generate(cfg), ensure_ascii=False))
