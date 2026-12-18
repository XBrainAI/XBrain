# -*- coding: utf-8 -*-
"""SPEC-068 机票多源适配器包：registry 注册、源隔离、部分成功语义。

契约（仿 ai-bench-survey tools/sites/__init__.py，只读参照）：
  每源模块提供 SOURCE_ID 与 collect(routes, dates) -> (records, meta_extra, raw_texts)
  适配器抛异常 → runner 捕获记该源本轮失败，不影响他源（AC4 站点隔离）。
红线：零密钥；不规避反爬——被拦截即记 source_blocked 留痕，不轮换 UA、不破解签名、不代理。
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import NetworkAbort, SelfCheckError, make_record, now_iso  # noqa: E402

REGISTRY = {}


def _register(mod):
    REGISTRY[mod.SOURCE_ID] = mod


from . import ctrip_lowest as _ctrip  # noqa: E402
from . import qunar_touch as _qunar  # noqa: E402
from . import csair_h5 as _csair  # noqa: E402

_register(_ctrip)
_register(_qunar)
_register(_csair)


def collect_all(sites_cfg, log=print):
    """遍历启用源的 air 路线。单源失败只损该源（隔离），全源网络异常不熔断整轮。

    返回 (records, per_source_meta)。
    """
    air_routes = []
    for site in sites_cfg["sites"]:
        if not site.get("enabled", True):
            continue
        for r in site.get("routes", []):
            if r.get("type") == "air":
                air_routes.append((site["site"], r))
    records = []
    per_source_meta = {}
    for sid, mod in REGISTRY.items():
        try:
            recs, meta, raws = mod.collect(air_routes, sites_cfg["defaults"]["all_dates"])
            records.extend(recs)
            per_source_meta[sid] = meta
        except (NetworkAbort, SelfCheckError) as e:
            raise
        except Exception as e:
            log("[flights] 源 %s 本轮失败: %s: %s" % (sid, type(e).__name__, e))
            per_source_meta[sid] = {"error": "%s: %s" % (type(e).__name__, e)}
    return records, per_source_meta
