# -*- coding: utf-8 -*-
"""provenance_fetch_bp.py — Z02-PROV 补抓 (a) 组候选 BioProject UID 1177250 详情。
esummary 显示 "Escherichia coli CV601 transconjugant plasmids"，需 efetch 确认
注册机构与描述是否为中山大学公共卫生学院污水/空气质粒捕获研究。台账规则同前。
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
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"


def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    time.sleep(1.5)
    begin = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")
    url = f"{EUTILS}efetch.fcgi?db=bioproject&id=1177250&rettype=xml&tool=IncFinder_Z02-PROV"
    req = urllib.request.Request(url, headers={"User-Agent": "IncFinder_Reliability_Z02-PROV/1.0"})
    status, code, data, errmsg = "fail", 0, b"", ""
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            data, code, status = resp.read(), resp.getcode(), "ok"
    except urllib.error.HTTPError as e:
        code, errmsg = e.code, f"HTTP {e.code}: {e.reason}"
    except Exception as e:
        errmsg = f"{type(e).__name__}: {e}"
    (RAW_DIR / "efetch_bioproject_UID1177250.xml").write_bytes(data)
    with open(LEDGER, "a", encoding="utf-8") as f:
        f.write(json.dumps({
            "dataset": "Z02-PROV", "name": "efetch_bioproject_UID1177250",
            "source": url, "endpoint": "eutils/efetch.fcgi (db=bioproject, rettype=xml)",
            "begin": begin, "status": status, "code": code, "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest() if data else "",
            "note": (errmsg + "; " if errmsg else "") + "(a)组候选BioProject详情：核对注册机构与描述",
        }, ensure_ascii=False) + "\n")
    print(f"[{status} {code}] efetch_bioproject_UID1177250  {len(data)}B")


if __name__ == "__main__":
    main()
