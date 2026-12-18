# -*- coding: utf-8 -*-
"""机票源共享 HTTP 探针助手：单次只读 GET＋结果分类（200/拦截/异常），不重试轰炸。"""
import urllib.request
import urllib.error

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")


def probe_get(url, referer=None, timeout=15):
    """返回 dict：{status, body, verdict}。verdict ∈ ok / blocked / unreachable / non_json。

    单次尝试——反爬拦截如实记录，不做重试轰炸、不做绕行（AC10）。
    """
    hdr = {"User-Agent": UA, "Accept": "*/*", "Accept-Language": "zh-CN,zh;q=0.9"}
    if referer:
        hdr["Referer"] = referer
    req = urllib.request.Request(url, headers=hdr)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read(200000)
            status = r.getcode()
    except urllib.error.HTTPError as e:
        return {"status": e.code, "body": b"", "verdict": "blocked"}
    except Exception:
        return {"status": 0, "body": b"", "verdict": "unreachable"}
    text = body.decode("utf-8-sig", errors="replace")
    if status == 429 or status in (403, 432, 418):
        return {"status": status, "body": text, "verdict": "blocked"}
    if "whaleguard" in text or "captcha" in text.lower() or "验证" in text:
        return {"status": status, "body": text, "verdict": "blocked"}
    return {"status": status, "body": text, "verdict": "ok"}
