# -*- coding: utf-8 -*-
"""provenance_fetch_paper.py — Z02-PROV 补充抓取：
两组已命中论文（PMID 41868360 / 42412100）的摘要与 PMC 全文、
(a) 组候选 BioProject 的 esummary、以及逐登录号/逐菌株的 Europe PMC 定位检索。
台账与原始文件规则同 provenance_fetch.py。请求间隔 >= 1.5 秒。
"""
import json
import time
import urllib.request
import urllib.parse
import urllib.error
from datetime import datetime, timezone, timedelta
from pathlib import Path

BASE = Path(r"<本地路径>")
RAW_DIR = BASE / "00_raw_original" / "Z02-PROV"
LEDGER = BASE / "01_metadata" / "transfer_provenance.jsonl"
MIN_INTERVAL = 1.5
_last = [0.0]

EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest"
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"


def beijing_now_iso():
    return datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")


def fetch(name, url, endpoint, note="", ext=None):
    wait = MIN_INTERVAL - (time.monotonic() - _last[0])
    if wait > 0:
        time.sleep(wait)
    begin = beijing_now_iso()
    req = urllib.request.Request(url, headers={"User-Agent": "IncFinder_Reliability_Z02-PROV/1.0"})
    status, code, data, errmsg = "fail", 0, b"", ""
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            data, code, status = resp.read(), resp.getcode(), "ok"
    except urllib.error.HTTPError as e:
        code, errmsg = e.code, f"HTTP {e.code}: {e.reason}"
        data = e.read()
    except Exception as e:
        errmsg = f"{type(e).__name__}: {e}"
    _last[0] = time.monotonic()

    if ext is None:
        ext = ".xml" if url.endswith("fullTextXML") or "rettype=xml" in url else ".json"
    out = RAW_DIR / f"{name}{ext}"
    if data:
        out.write_bytes(data)
    import hashlib
    rec = {
        "dataset": "Z02-PROV", "name": name, "source": url, "endpoint": endpoint,
        "begin": begin, "status": status, "code": code, "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest() if data else "",
        "note": (errmsg + ("; " if errmsg and note else "") + note),
    }
    with open(LEDGER, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"[{status} {code}] {name}  {len(data)}B  {note}")
    return status == "ok", data


GROUP_A = ["PX560794", "PX560795", "PX560796", "PX560797", "PX560799",
           "PX560801", "PX560803", "PX560863", "PX560865", "PX560866",
           "PX560917", "PX560922", "PX560924", "PX560925", "PX560927",
           "PX560932", "PX651469", "PX651722"]
GROUP_B_STRAINS = ["LREC4557", "LREC5338", "2017ESBL-342"]


def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    # 两篇命中论文的 core 元数据（摘要、PMCID、作者、期刊）
    for pmid, tag in [("41868360", "A_wastewater_air"), ("42412100", "B_uk_livestock")]:
        ok, data = fetch(f"epmc_article_{pmid}_core",
                         f"{EPMC}/article/MED/{pmid}?format=json&resultType=core",
                         "europepmc/rest/article", note=f"论文{tag}摘要/PMCID/作者")
        if not ok:
            continue
        try:
            info = json.loads(data)
            pmcid = info.get("pmcid")
        except Exception:
            pmcid = None
        # PMC 开放全文
        if pmcid:
            fetch(f"epmc_fulltext_{pmcid}",
                  f"{EPMC}/{pmcid}/fullTextXML",
                  "europepmc/rest/fullTextXML", note=f"论文{tag}开放全文XML（查分型工具/数据可用性/补充表）",
                  ext=".xml")

    # (a) 组候选 BioProject（esearch 命中的 3 个 UID）esummary
    fetch("esummary_bioproject_cv601_candidates",
          f"{EUTILS}esummary.fcgi?db=bioproject&id=1177250,832160,299490&retmode=json&tool=IncFinder_Z02-PROV",
          "eutils/esummary.fcgi (db=bioproject)",
          note="(a)组候选BioProject甄别：确认是否为中山大学污水/空气研究")

    # (a) 组逐登录号定位：确认论文全文索引到哪些 accession
    for acc in GROUP_A:
        q = urllib.parse.quote(f'("{acc}")')
        fetch(f"epmc_acc_{acc}",
              f"{EPMC}/search?query={q}&format=json&pageSize=10",
              "europepmc/rest/search",
              note=f"(a)组逐登录号定位 {acc}")

    # (b) 组逐菌株定位
    for st in GROUP_B_STRAINS:
        q = urllib.parse.quote(f'("{st}")')
        fetch(f"epmc_strain_{st}",
              f"{EPMC}/search?query={q}&format=json&pageSize=10",
              "europepmc/rest/search",
              note=f"(b)组逐菌株定位 {st}")

    print("done.")


if __name__ == "__main__":
    main()
