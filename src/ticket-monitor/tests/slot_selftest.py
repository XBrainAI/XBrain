# -*- coding: utf-8 -*-
"""车次身份并轨（common.train_slots）离线自测——零网络、零数据依赖。

用法：python -I -B src/ticket-monitor/tests/slot_selftest.py   （全部通过退出码 0）
背景：12306 在调图前后整体替换车次号（2026-12-28 起实测 G3724→T56、G696→G1586），车次号不是跨日稳定键。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass

from common import slot_primary, train_slots  # noqa: E402

HS = frozenset({"商务座", "一等座", "二等座"})
SL = frozenset({"硬座", "硬卧", "软卧"})
D = ["2026-12-26", "2026-12-27", "2026-12-28", "2026-12-29"]
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("PASS" if cond else "FAIL") + " | " + name + (" | " + detail if detail else ""))
    if not cond:
        fails += 1


def run(days):
    return train_slots(D, days)


# ① 调图换号：同车 12-28 起换临时号（前缀 G→T、数字亦变）→ 并为一个槽位、全周在图
slots, idx = run({
    "2026-12-26": {"G3724": (510, 864, "广州南", HS)}, "2026-12-27": {"G3724": (510, 864, "广州南", HS)},
    "2026-12-28": {"T56": (510, 864, "广州南", HS)}, "2026-12-29": {"T56": (510, 864, "广州南", HS)},
})
check("换号同车并轨为一个槽位", len(slots) == 1 and slots[0]["nos"] == ["G3724", "T56"], str(slots))
check("主号取 G/D/C 前缀号", slot_primary(slots[0], True) == "G3724" and slot_primary(slots[0], False) == "G3724")

# ② 时刻微调：发到点同步 −6 分 / 到点 +8 分 / 发车 −6 分 到点不变 → 仍并轨
for name, sig in [("同步 −6 分", (504, 858)), ("到点 +8 分", (510, 872)), ("发车 −6 分·到点不变", (504, 864))]:
    slots, _ = run({"2026-12-26": {"G1": (510, 864, "广州南", HS)}, "2026-12-27": {},
                    "2026-12-28": {"T9": sig + ("广州南", HS)}, "2026-12-29": {}})
    check("微调并轨：" + name, len(slots) == 1 and len(slots[0]["nos"]) == 2, str(slots))

# ③ 真不同的车不并轨：同日两车 / 始发站不同 / 席别集合无交集 / 时刻相距远
slots, _ = run({"2026-12-26": {"G1": (510, 864, "广州南", HS), "G2": (510, 864, "广州南", HS)}})
check("同日同时刻两车各自成槽", len(slots) == 2)
slots, _ = run({"2026-12-26": {"G1": (510, 864, "广州南", HS)}, "2026-12-28": {"T9": (510, 864, "福田", HS)}})
check("始发站不同不并轨", len(slots) == 2)
slots, _ = run({"2026-12-26": {"G1": (510, 864, "广州南", HS)}, "2026-12-28": {"K9": (510, 864, "广州南", SL)}})
check("席别集合无交集不并轨", len(slots) == 2)
slots, _ = run({"2026-12-26": {"G1": (510, 864, "广州南", HS)}, "2026-12-28": {"T9": (600, 900, "广州南", HS)}})
check("时刻相距远不并轨", len(slots) == 2)

# ④ 号延续优先：同号即使改点仍归原槽位；当日已有车的槽位不再接收新号
slots, _ = run({"2026-12-26": {"G1": (510, 864, "A", HS), "G2": (300, 400, "A", HS)},
                "2026-12-28": {"G1": (520, 880, "A", HS), "T7": (512, 870, "A", HS)}})
g1 = next((s for s in slots if "G1" in s["nos"]), None)
check("同号延续归原槽位（即便改点 10 分）", g1 is not None and g1["by_date"].get("2026-12-28") == "G1", str(slots))
check("已有当日车的槽位不被新号抢占 → 新号另成槽位", any(s["nos"] == ["T7"] for s in slots))

# ⑤ 隔日车：号延续跨空缺日仍并轨
slots, _ = run({"2026-12-26": {"K1": (60, 120, "A", SL)}, "2026-12-27": {}, "2026-12-28": {"K1": (60, 120, "A", SL)}, "2026-12-29": {}})
check("隔日车同号并轨、位图 2/4", len(slots) == 1 and sorted(slots[0]["by_date"]) == ["2026-12-26", "2026-12-28"])

print("%s：槽位并轨自测 %s" % ("PASS" if not fails else "FAIL", "全过" if not fails else "%d 项失败" % fails))
sys.exit(1 if fails else 0)
