# -*- coding: utf-8 -*-
"""SPEC-068 票务监测共享层：统一记录 schema、快照落盘、fetch_meta 自证、缺页门。

形态蓝本：ai-bench-survey 的 tools/sites/common.py（只读参照，零改动）。
红线：只读公开页 GET；零密钥；数据全程本地；失败不落半成品。
"""
import hashlib
import json
import random
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

# 统一东八区（照参考件时间戳约定）
TZ8 = timezone(timedelta(hours=8))

# 统一 17 字段记录 schema（长表）——AC5 的机器校验对象
RECORD_FIELDS = [
    "source", "site", "route_id", "travel_date", "service_no", "service_name",
    "dept_station", "arr_station", "dept_time", "arr_time", "duration",
    "seat_class", "price_cny", "state", "collected_at", "source_url", "extra_json",
]
# JSONL 行 = 记录字段 + snapshot 溯源字段（回溯快照目录）
SNAPSHOT_LINE_FIELDS = RECORD_FIELDS + ["snapshot"]


def now8():
    return datetime.now(TZ8)


def now_tag():
    """快照目录时点戳：YYMMDD-HHMMSS"""
    return now8().strftime("%y%m%d-%H%M%S")


def now_iso():
    return now8().isoformat(timespec="seconds")


def apply_dates(cfg, ref_dates=None):
    """把 sites.json defaults 的日期口径解析进 cfg（幂等；采集与页面统一从这里取日期）。

    ref_dates（滚动参考日）＝ today + defaults.ref_offsets，全部落在预售窗内、每天前移一天：
    一周连续样本可捕获隔日/星期开行车次（扩展⑩——固定单日采样会漏隔日车，且到期后查询会失效）；
    window_dates（春运监测窗口）＝ §11.11 基线日期，未开售记 not_yet、开售后自动出实价；
    all_dates ＝ ref ＋ window。
    传入 ref_dates（取自 INDEX-STAMP 的上一成功轮）时按传入值解析——保证页面与已采数据同口径。
    """
    d = cfg["defaults"]
    if ref_dates is None:
        today = now8().date()
        ref_dates = [(today + timedelta(days=o)).isoformat() for o in d.get("ref_offsets", [3])]
    d["ref_dates"] = list(ref_dates)
    d["window_dates"] = list(d.get("window_dates", []))
    d["all_dates"] = d["ref_dates"] + d["window_dates"]
    return d["all_dates"]


def make_record(source, site, route_id, travel_date, **kw):
    """构造一条记录：未知字段名直接抛错，防止 schema 漂移。"""
    rec = {k: "" for k in RECORD_FIELDS}
    rec.update(
        source=source, site=site, route_id=route_id,
        travel_date=travel_date, collected_at=now_iso(),
    )
    for k, v in kw.items():
        if k not in rec:
            raise KeyError("未知记录字段: %s" % k)
        rec[k] = v
    if isinstance(rec.get("extra_json"), dict):
        rec["extra_json"] = json.dumps(rec["extra_json"], ensure_ascii=False)
    return rec


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def write_snapshot(outdir: Path, records, meta_extra, raw_texts=None):
    """落一份快照：目录已存在即拒绝（只增不改）；fetch_meta.json 最后写＝完成判据。

    半成品判定：目录缺 fetch_meta.json 即半成品（照参考件失败清理契约）。
    """
    outdir = Path(outdir)
    if outdir.exists():
        raise RuntimeError("快照目录已存在，拒绝覆写（只增不改）: %s" % outdir)
    outdir.mkdir(parents=True)
    raw_texts = raw_texts or {}
    sha = {}
    # 紧凑写法（扩展⑩：参考日由 1 日扩为多日，单轮记录量数倍增长——去缩进省约 1/3 磁盘；内容语义不变）
    rec_bytes = json.dumps(records, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    (outdir / "records.json").write_bytes(rec_bytes)
    sha["records.json"] = sha256_bytes(rec_bytes)
    for name, text in raw_texts.items():
        b = text.encode("utf-8", errors="replace")
        (outdir / name).write_bytes(b)
        sha[name] = sha256_bytes(b)
    meta = {
        "collected_at": now_iso(),
        "record_count": len(records),
        "sha256": sha,
        "selfcheck": {"record_count": len(records), "fields": RECORD_FIELDS},
    }
    meta.update(meta_extra)
    (outdir / "fetch_meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    return outdir


def is_complete_snapshot(d: Path):
    return (d / "fetch_meta.json").is_file()


def net_gate(fail_pages, total_pages, ratio_max=0.05, fail_abs_min=2):
    """缺页门（照参考件）：失败页 >=2 且 >ratio_max 判本轮失败。"""
    if total_pages == 0:
        return True, "no_pages"
    ratio = fail_pages / total_pages
    ok = not (fail_pages >= fail_abs_min and ratio > ratio_max)
    return ok, "fail=%d/%d (%.1f%%)" % (fail_pages, total_pages, ratio * 100)


def polite_sleep(base=1.2, jitter=0.6):
    """限速：查询间隔 ≥base 秒（AC2/AC10 文明采集口径）。"""
    time.sleep(base + random.random() * jitter)


# 车次身份并轨（扩展⑩·2026-12-21 实证）：12306 在调图前后会整体替换车次号——12-28 起 G→T、D→K、C→D/K
# 且数字亦可变（G3724→T56），同时刻/同始发站/同席别同票价，普速 V/Z 车不变号。车次号不是跨日稳定键。
# 同一车的时刻也会微调（实测：发到点同步 −6 分、到点 +8 分、发车 −6 分/到点 0 分、到点 −17 分），故并轨按四档容差之一命中即可：
SLOT_TOLS = ((3, 6), (10, 3), (10, 10), (1, 30))  # (发车容差, 到点容差) 分钟
SLOT_LOOK = max(a for a, _b in SLOT_TOLS)  # 候选索引的发车分钟查找范围


def _same_slot(dep, arr, sig):
    return any(abs(sig[0] - dep) <= a and abs(sig[1] - arr) <= b for a, b in SLOT_TOLS)


def train_slots(dates, trains_by_date):
    """跨日期的车次身份并轨（运行槽位）——识别「同一车、号变了」。

    ① 号延续优先：同号一律并入该号已有槽位；② 其余新号按时刻就近并入「当日尚无车」的既有槽位
    （同始发站＋发车/到点在 SLOT_TOLS 任一档容差内＋席别集合有交集），无则新开槽位。

    dates：日期升序；trains_by_date：{date: {service_no: (dep_min, arr_min, 始发站, 席别集合)}}。
    返回 (slots, index)：slots[i] = {"nos": [号…按首次出现序], "by_date": {date: 当日号}}；
    index[(date, no)] = 槽位下标。
    """
    slots, by_no, index = [], {}, {}
    by_org = {}  # 始发站 → {发车分钟: [槽位下标…]}——就近匹配的候选索引（按各次观测的发车分钟登记）

    def attach(si, date, no, sig, is_new_no):
        s = slots[si]
        if is_new_no:
            s["nos"].append(no)
            by_org.setdefault(sig[2], {}).setdefault(sig[0], []).append(si)
            by_no[no] = si
        s["by_date"][date] = no
        s["sig"] = sig  # 以最近一次观测为后续日期的匹配基准
        index[(date, no)] = si

    for date in dates:
        td = trains_by_date.get(date) or {}
        for no, sig in td.items():
            if no in by_no:
                attach(by_no[no], date, no, sig, False)
        for no, sig in td.items():
            if no in by_no:
                continue
            dep, arr, org, seats = sig
            best, bd = None, None
            for m in range(dep - SLOT_LOOK, dep + SLOT_LOOK + 1):
                for si in by_org.get(org, {}).get(m, ()):
                    s = slots[si]
                    if date in s["by_date"]:
                        continue
                    sg = s["sig"]
                    if not (sg[3] & seats) or not _same_slot(dep, arr, sg):
                        continue
                    dist = abs(sg[0] - dep) + abs(sg[1] - arr)
                    if bd is None or dist < bd:
                        best, bd = si, dist
            if best is None:
                slots.append({"nos": [], "by_date": {}, "sig": sig})
                best = len(slots) - 1
            attach(best, date, no, sig, True)
    return slots, index


def slot_primary(slot, high_speed):
    """槽位主号：高铁/动车席别的车优先取 G/D/C 前缀号（调图临时号前缀与车种不符），其余取最早出现的号。"""
    nos = slot["nos"]
    if high_speed:
        for no in nos:
            if no[:1] in "GDC":
                return no
    return nos[0]


class SelfCheckError(Exception):
    """条数自证失败——适配器内抛出，runner 清理半成品。"""


class NetworkAbort(Exception):
    """连续网络级失败熔断——中止本轮（AC9）。"""
