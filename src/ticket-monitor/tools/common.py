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
    rec_bytes = json.dumps(records, ensure_ascii=False, indent=1).encode("utf-8")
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


class SelfCheckError(Exception):
    """条数自证失败——适配器内抛出，runner 清理半成品。"""


class NetworkAbort(Exception):
    """连续网络级失败熔断——中止本轮（AC9）。"""
