# -*- coding: utf-8 -*-
"""SPEC-068 监测数据库整合层：快照全量重建 data/records-all.jsonl（仿 ai-bench bench_index）。

每行 = 17 字段记录 + snapshot 溯源字段；只统计完整快照（fetch_meta.json 在）。
半成品目录跳过并计数（失败不落库）。"""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import SNAPSHOT_LINE_FIELDS, is_complete_snapshot, now_iso  # noqa: E402


def rebuild(monitor_root: Path):
    """扫 snapshots/<source>/<ts>/ 全部完整快照 → 覆写重建 records-all.jsonl。"""
    snap_root = monitor_root / "snapshots"
    out_path = monitor_root / "data" / "records-all.jsonl"
    lines = []
    partial = 0
    per_source = {}
    if snap_root.is_dir():
        for src_dir in sorted(snap_root.iterdir()):
            if not src_dir.is_dir():
                continue
            for ts_dir in sorted(src_dir.iterdir()):
                if not ts_dir.is_dir():
                    continue
                if not is_complete_snapshot(ts_dir):
                    partial += 1
                    continue
                rec_file = ts_dir / "records.json"
                if not rec_file.is_file():
                    partial += 1
                    continue
                try:
                    recs = json.loads(rec_file.read_text(encoding="utf-8"))
                except (json.JSONDecodeError, UnicodeDecodeError):
                    partial += 1
                    continue
                snap_rel = "%s/%s" % (src_dir.name, ts_dir.name)
                per_source.setdefault(src_dir.name, []).append(snap_rel)
                for rec in recs:
                    line = {k: rec.get(k, "") for k in SNAPSHOT_LINE_FIELDS}
                    line["snapshot"] = snap_rel
                    lines.append(line)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".jsonl.tmp")
    tmp.write_text("".join(json.dumps(l, ensure_ascii=False) + "\n" for l in lines),
                   encoding="utf-8")
    tmp.replace(out_path)
    stamp_path = monitor_root / "data" / "INDEX-STAMP.json"
    stamp = {"rebuilt_at": now_iso(), "records": len(lines),
             "snapshots": {k: len(v) for k, v in per_source.items()},
             "partial_skipped": partial}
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
    rail 记录 source 恒为 rail12306，行为不变。"""
    out_path = monitor_root / "data" / "records-all.jsonl"
    latest = {}
    if not out_path.is_file():
        return latest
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
    return latest


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    print(json.dumps(rebuild(root), ensure_ascii=False))
