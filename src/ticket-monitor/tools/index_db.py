# -*- coding: utf-8 -*-
"""SPEC-068 监测数据库整合层：快照全量重建 data/records-all.jsonl（仿 ai-bench bench_index）。

每行 = 17 字段记录 + snapshot 溯源字段；只统计完整快照（fetch_meta.json 在）。
半成品目录跳过并计数（失败不落库）。"""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import SNAPSHOT_LINE_FIELDS, is_complete_snapshot, now_iso  # noqa: E402


KEEP_RECENT_ROUNDS = 3  # 非窗口日期（参考日）在整合索引里保留的最近轮数


def _window_dates(monitor_root: Path):
    """春运监测窗口日期集合（sites.json defaults.window_dates）——这些日期的时序全量保留。"""
    try:
        cfg = json.loads((monitor_root / "sites.json").read_text(encoding="utf-8"))
        return set(cfg["defaults"].get("window_dates", []))
    except (OSError, KeyError, ValueError):
        return set()


def rebuild(monitor_root: Path):
    """扫 snapshots/<source>/<ts>/ 全部完整快照 → 覆写重建 records-all.jsonl。

    保留策略（扩展⑩）：春运窗口日期的记录全量保留（未开售→在售→候补→售罄的时序是本库的主价值）；
    其余日期（滚动参考日）只保留每源最近 KEEP_RECENT_ROUNDS 轮——参考日由 1 日扩为一周后单轮记录量
    数倍增长，全量入索引会让每次页面再生成都解析百万行。快照目录本身仍只增不改，历史随时可重建。
    """
    snap_root = monitor_root / "snapshots"
    out_path = monitor_root / "data" / "records-all.jsonl"
    window = _window_dates(monitor_root)
    n_lines = 0
    pruned = 0
    partial = 0
    per_source = {}
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".jsonl.tmp")
    with tmp.open("w", encoding="utf-8") as out:
        if snap_root.is_dir():
            for src_dir in sorted(snap_root.iterdir()):
                if not src_dir.is_dir():
                    continue
                complete = []
                for ts_dir in sorted(src_dir.iterdir()):
                    if ts_dir.is_dir() and is_complete_snapshot(ts_dir) and (ts_dir / "records.json").is_file():
                        complete.append(ts_dir)
                    elif ts_dir.is_dir():
                        partial += 1
                recent = set(complete[-KEEP_RECENT_ROUNDS:])
                for ts_dir in complete:
                    try:
                        recs = json.loads((ts_dir / "records.json").read_text(encoding="utf-8"))
                    except (json.JSONDecodeError, UnicodeDecodeError):
                        partial += 1
                        continue
                    snap_rel = "%s/%s" % (src_dir.name, ts_dir.name)
                    per_source.setdefault(src_dir.name, []).append(snap_rel)
                    full = ts_dir in recent
                    for rec in recs:
                        if not full and rec.get("travel_date") not in window:
                            pruned += 1
                            continue
                        line = {k: rec.get(k, "") for k in SNAPSHOT_LINE_FIELDS}
                        line["snapshot"] = snap_rel
                        out.write(json.dumps(line, ensure_ascii=False) + "\n")
                        n_lines += 1
    tmp.replace(out_path)
    stamp_path = monitor_root / "data" / "INDEX-STAMP.json"
    stamp = {"rebuilt_at": now_iso(), "records": n_lines,
             "snapshots": {k: len(v) for k, v in per_source.items()},
             "partial_skipped": partial,
             "ref_rows_pruned": pruned, "ref_retention_rounds": KEEP_RECENT_ROUNDS}
    # 2026-12-19 扩展⑧：rebuild 此前整文件覆写 INDEX-STAMP，会抹掉 refresh.py 的
    # last_ok_day 幂等戳（手动 rebuild 后下一 --daily 触发点会多余地全量重采）——改为合并保留未知键
    if stamp_path.is_file():
        try:
            old = json.loads(stamp_path.read_text(encoding="utf-8"))
            for k, v in old.items():
                if k not in stamp:
                    stamp[k] = v
        except (json.JSONDecodeError, OSError):
            pass
    stamp_path.write_text(json.dumps(stamp, ensure_ascii=False, indent=1),
                          encoding="utf-8")
    return stamp


def load_latest(monitor_root: Path):
    """读 jsonl → 现值映射：同键取 collected_at 最大者（README 取数约定）。

    2026-12-19 扩展⑧：键加入 source 维度——机票多源同键（blocked 记录 service_no 为空）
    此前互斥覆盖，现值层只余最后采集源，「按源呈现」失真；加源后各源独立取现值。
    rail 记录 source 恒为 rail12306，行为不变。

    解析器 v1→v2 过渡（扩展⑩）：旧快照里同一车次的席别行名不同（v1「硬座/无座」 vs v2「无座」），
    键不同会并存成重复席别行——同一 (站×路线×日期×源×车次) 只要有 v2 行（extra_json 含 yp_shape）
    就丢弃该组的 v1 行。旧快照轮次滚出保留窗口后本段自然失效。"""
    out_path = monitor_root / "data" / "records-all.jsonl"
    latest = {}
    if not out_path.is_file():
        return latest
    v2_groups = set()
    with out_path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            key = (rec["site"], rec["route_id"], rec["travel_date"],
                   rec.get("source", ""), rec["service_no"], rec["seat_class"])
            old = latest.get(key)
            if old is None or rec["collected_at"] >= old["collected_at"]:
                latest[key] = rec
            if rec.get("source") == "rail12306" and rec.get("service_no") and '"yp_shape"' in (rec.get("extra_json") or ""):
                v2_groups.add(key[:5])
    if v2_groups:
        for key in list(latest):
            if key[:5] in v2_groups and '"yp_shape"' not in (latest[key].get("extra_json") or ""):
                del latest[key]
    return latest


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    print(json.dumps(rebuild(root), ensure_ascii=False))
