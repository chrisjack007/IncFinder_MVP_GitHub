# -*- coding: utf-8 -*-
"""provenance_fetch_fulltext.py — Z02-PROV 补抓两篇命中论文的 PMC 开放全文 XML。
从 epmc_article_*_core.json 读取 PMCID（脚本 provenance_fetch_paper.py 因字段
嵌套层级未触发全文抓取，本脚本补上）。台账规则同前。间隔 >= 1.5 秒。
"""
import hashlib
import json
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone, timedelta
from pathlib import Path

BASE = Path(r"<本地路径>")
RAW_DIR = BASE / "00_raw_original" / "Z02-PROV"
LEDGER = BASE / "01_metadata" / "transfer_provenance.jsonl"
EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest"
_last = [0.0]


def beijing_now_iso():
    return datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")


def fetch(name, url, endpoint, note=""):
    wait = 1.5 - (time.monotonic() - _last[0])
    if wait > 0:
        time.sleep(wait)
    begin = beijing_now_iso()
    req = urllib.request.Request(url, headers={"User-Agent": "IncFinder_Reliability_Z02-PROV/1.0"})
    status, code, data, errmsg = "fail", 0, b"", ""
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data, code, status = resp.read(), resp.getcode(), "ok"
    except urllib.error.HTTPError as e:
        code, errmsg = e.code, f"HTTP {e.code}: {e.reason}"
    except Exception as e:
        errmsg = f"{type(e).__name__}: {e}"
    _last[0] = time.monotonic()
    out = RAW_DIR / f"{name}.xml"
    if data:
        out.write_bytes(data)
    with open(LEDGER, "a", encoding="utf-8") as f:
        f.write(json.dumps({
            "dataset": "Z02-PROV", "name": name, "source": url, "endpoint": endpoint,
            "begin": begin, "status": status, "code": code, "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest() if data else "",
            "note": (errmsg + ("; " if errmsg and note else "") + note),
        }, ensure_ascii=False) + "\n")
    print(f"[{status} {code}] {name}  {len(data)}B  {note}")


def main():
    for pmid, pmcid, tag in [("41868360", "PMC12999957", "论文A污水空气"),
                             ("42412100", "PMC13341076", "论文B英国家畜")]:
        fetch(f"epmc_fulltext_{pmcid}",
              f"{EPMC}/{pmcid}/fullTextXML",
              "europepmc/rest/fullTextXML",
              note=f"{tag}开放全文XML（核对分型工具、数据可用性、补充表）")
    print("done.")


if __name__ == "__main__":
    main()
