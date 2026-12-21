# -*- coding: utf-8 -*-
"""SPEC-068 定时触发器：当日幂等 → 采集（12306＋机票多源）→ 快照落盘 → 索引重建 → 页面再生成。

形态仿 aa-model-survey / ai-bench-survey refresh.py（只读参照）：
- --daily 当日已有成功全量快照则空跑（多触发点保成功率，单触发点错过不断更）；
- --force 强制追采（同日多份快照＝只增不改，取数约定取最新）；
- 退出码 0=成功 ｜ 1=采集全败 ｜ 2=部分成功（rail 败但有机票源成功或反之）；
- 网络熔断（NetworkAbort）按失败收场，半成品不落盘。
用法：python refresh.py [--daily] [--force] [--rail-only] [--no-report] [--notify]
"""
import argparse
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

MONITOR_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(MONITOR_ROOT / "tools"))

import common  # noqa: E402
from common import NetworkAbort, SelfCheckError, now_iso, now_tag, write_snapshot  # noqa: E402
import index_db  # noqa: E402


def log(msg):
    print("[%s] %s" % (now_iso(), msg), flush=True)


def notify(title, text):
    """尽力而为桌面通知（退出码非 0 时）——照参考件 PowerShell 气泡通道。"""
    try:
        ps = ("Add-Type -AssemblyName System.Windows.Forms;"
              "[System.Windows.Forms.MessageBox]::Show('%s','%s')" % (text, title))
        subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                       timeout=30, capture_output=True)
    except Exception:
        pass


def today_key():
    return common.now8().strftime("%Y-%m-%d")


def last_success_today():
    p = MONITOR_ROOT / "data" / "INDEX-STAMP.json"
    if not p.is_file():
        return False
    try:
        stamp = json.loads(p.read_text(encoding="utf-8"))
        return stamp.get("last_ok_day") == today_key()
    except (json.JSONDecodeError, KeyError):
        return False


def mark_success(extra):
    p = MONITOR_ROOT / "data" / "INDEX-STAMP.json"
    stamp = {}
    if p.is_file():
        try:
            stamp = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            stamp = {}
    stamp.update({"last_ok_day": today_key(), "last_ok_at": now_iso()})
    stamp.update(extra)
    p.write_text(json.dumps(stamp, ensure_ascii=False, indent=1), encoding="utf-8")


def snap_dir(source, tag):
    d = MONITOR_ROOT / "snapshots" / source / tag
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--daily", action="store_true", help="当日已成功则空跑")
    ap.add_argument("--force", action="store_true", help="无视当日幂等强制追采")
    ap.add_argument("--rail-only", action="store_true", help="只跑 12306（机票源本轮跳过）")
    ap.add_argument("--no-report", action="store_true", help="只采库不重生成页面")
    ap.add_argument("--notify", action="store_true", help="失败时弹桌面通知")
    args = ap.parse_args()

    log("[开始] args=%s" % vars(args))
    if args.daily and not args.force and last_success_today():
        log("当日已存在成功快照，幂等空跑")
        log("[结束] rc=0（空跑）")
        return 0

    cfg = json.loads((MONITOR_ROOT / "sites.json").read_text(encoding="utf-8"))
    # 日期口径解析（扩展⑩）：参考日按 today+ref_offsets 滚动、春运窗口取基线——采集与页面同源
    common.apply_dates(cfg)
    tag = "%s-auto" % now_tag()
    rail_ok = flight_ok = rail_n = flight_n = 0
    failure = None

    # ① 12306
    try:
        import rail12306
        recs, meta = rail12306.collect_all(cfg, MONITOR_ROOT / "data", log=log)
        d = snap_dir("rail12306", tag)
        write_snapshot(d, recs, {"source": "rail12306", "tag": tag, **meta})
        rail_n = len(recs)
        rail_ok = 1
        log("[rail12306] %d 条记录 → %s" % (rail_n, d.name))
    except NetworkAbort as e:
        failure = "rail: %s" % e
        log("[rail12306] 熔断：不落半成品快照")
    except Exception as e:
        failure = "rail: %s: %s" % (type(e).__name__, e)
        log("[rail12306] 失败：%s" % failure)

    # ② 机票多源（源隔离）
    if not args.rail_only:
        try:
            import flights
            recs, per_src = flights.collect_all(cfg, log=log)
            by_src = {}
            for r in recs:
                by_src.setdefault(r["source"], []).append(r)
            for sid, srecs in by_src.items():
                d = snap_dir(sid, tag)
                m = dict(per_src.get(sid, {}))
                m.update({"source": sid, "tag": tag})
                write_snapshot(d, srecs, m)
                flight_n += len(srecs)
                log("[%s] %d 条记录 → %s" % (sid, len(srecs), d.name))
            flight_ok = 1 if by_src else 0
        except Exception as e:
            log("[flights] 编排层异常：%s: %s" % (type(e).__name__, e))

    # ③ 索引重建
    stamp = index_db.rebuild(MONITOR_ROOT)
    log("[index] %d 条记录、快照 %s、半成品跳过 %d（参考日历史行裁剪 %d，窗口日期全量保留）"
        % (stamp["records"], stamp["snapshots"], stamp["partial_skipped"],
           stamp.get("ref_rows_pruned", 0)))

    # ④ 页面再生成
    gen = None
    if not args.no_report:
        import report
        gen = report.generate(cfg, log=log)
        log("[report] %d 页（数据截止 %s）" % (gen["pages"], gen["data_time"]))

    rc = 0
    if rail_ok == 0 and flight_ok == 0:
        rc = 1
    elif rail_ok == 0 or flight_ok == 0:
        rc = 2
    # 幂等戳只记全量成功（rc=0）——部分成功不挡当日后续触发点重试
    if rc == 0:
        mark_success({"last_tag": tag, "rail_records": rail_n,
                      "flight_records": flight_n, "index": stamp,
                      "ref_dates": cfg["defaults"]["ref_dates"],
                      "window_dates": cfg["defaults"]["window_dates"]})
    log("[结束] rc=%d rail=%d条 flights=%d条 tag=%s" % (rc, rail_n, flight_n, tag))
    if rc != 0 and args.notify:
        notify("票务监测异常", "rc=%d\n%s" % (rc, failure or "部分源失败"))
    return rc


if __name__ == "__main__":
    sys.exit(main())
