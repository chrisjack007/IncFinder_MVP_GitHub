# -*- coding: utf-8 -*-
"""provenance_fetch.py — Z02-PROV 追源：抓取 (a) 中山大学 18 条闭合质粒 与
(b) 英国 APHA PRJNA1289657 5 条 WGS contig 的 NCBI/Europe PMC 元数据。

每次网络请求：
  1) 向 B\\01_metadata\\transfer_provenance.jsonl 追加一行台账
     (dataset="Z02-PROV", name, source=完整URL, endpoint, begin=北京时间ISO,
      status, code, bytes, sha256, note)
  2) 响应原文保存到 B\\00_raw_original\\Z02-PROV\\
请求间隔 >= 1.5 秒（另有一个代理也在查 NCBI）。
仅用标准库，便于 python -I 直跑。
"""
import json
import hashlib
import time
import urllib.request
import urllib.parse
import urllib.error
from datetime import datetime, timezone, timedelta
from pathlib import Path

BASE = Path(r"<本地路径>")
RAW_DIR = BASE / "00_raw_original" / "Z02-PROV"
LEDGER = BASE / "01_metadata" / "transfer_provenance.jsonl"

MIN_INTERVAL = 1.5  # 秒
_last_ts = [0.0]

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"


def beijing_now_iso():
    return datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")


def fetch(name, url, endpoint, note="", ext=None):
    """GET url，存原文 + 追加台账。返回 (ok, data_bytes)。"""
    wait = MIN_INTERVAL - (time.monotonic() - _last_ts[0])
    if wait > 0:
        time.sleep(wait)
    begin = beijing_now_iso()
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "IncFinder_Reliability_Z02-PROV/1.0 (provenance tracing)"},
    )
    status, code, data, errmsg = "fail", 0, b"", ""
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            data = resp.read()
            code = resp.getcode()
            status = "ok"
    except urllib.error.HTTPError as e:
        code = e.code
        errmsg = f"HTTP {e.code}: {e.reason}"
        try:
            data = e.read()
        except Exception:
            pass
    except Exception as e:
        errmsg = f"{type(e).__name__}: {e}"
    _last_ts[0] = time.monotonic()

    if ext is None:
        ext = ".json" if "format=json" in url or "retmode=json" in url else (
            ".xml" if "rettype=xml" in url or "retmode=xml" in url or "esearch" in endpoint else ".txt")
    out = RAW_DIR / f"{name}{ext}"
    if status == "ok" or data:
        out.write_bytes(data)
    digest = hashlib.sha256(data).hexdigest() if data else ""
    rec = {
        "dataset": "Z02-PROV",
        "name": name,
        "source": url,
        "endpoint": endpoint,
        "begin": begin,
        "status": status,
        "code": code,
        "bytes": len(data),
        "sha256": digest,
        "note": (errmsg + ("; " if errmsg and note else "") + note),
    }
    with open(LEDGER, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"[{status} {code}] {name}  {len(data)}B  {note}")
    return status == "ok", data


# ---------------------------------------------------------------- 组 (a) 18 条
GROUP_A = ["PX560794", "PX560795", "PX560796", "PX560797", "PX560799",
           "PX560801", "PX560803", "PX560863", "PX560865", "PX560866",
           "PX560917", "PX560922", "PX560924", "PX560925", "PX560927",
           "PX560932", "PX651469", "PX651722"]

# ---------------------------------------------------------------- 组 (b)
GROUP_B_BIOSAMPLE = ["SAMN49890915", "SAMN49890919", "SAMN49890920"]
GROUP_B_CONTIGS = ["JBREGC010000004", "JBREGD010000005", "JBREGH010000004",
                   "JBREGH010000005", "JBREGH010000008"]
BP_B = "PRJNA1289657"


def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    # 1) 组 (a)：efetch nucleotide 确认现行记录的 DBLINK（有无 BioSample/BioProject）
    ids = ",".join(GROUP_A)
    fetch("efetch_nucleotide_groupA_closed18",
          f"{EUTILS}efetch.fcgi?db=nucleotide&id={ids}&rettype=gb&retmode=text&tool=IncFinder_Z02-PROV",
          "eutils/efetch.fcgi (db=nucleotide, rettype=gb)",
          note="(a)组18条闭合质粒现行GenBank全文，核对DBLINK/BioSample/BioProject")

    # 2) 组 (b)：efetch biosample（3 个 BioSample 一次取）
    bs_ids = ",".join(GROUP_B_BIOSAMPLE)
    fetch("efetch_biosample_groupB_3",
          f"{EUTILS}efetch.fcgi?db=biosample&id={bs_ids}&rettype=xml&tool=IncFinder_Z02-PROV",
          "eutils/efetch.fcgi (db=biosample, rettype=xml)",
          note="(b)组3个BioSample属性：host/isolation source/date/geo/sample type/BioProject链接")

    # 3) 组 (b)：efetch bioproject PRJNA1289657
    fetch("efetch_bioproject_PRJNA1289657",
          f"{EUTILS}efetch.fcgi?db=bioproject&id={BP_B}&rettype=xml&tool=IncFinder_Z02-PROV",
          "eutils/efetch.fcgi (db=bioproject, rettype=xml)",
          note="(b)组BioProject标题/描述/注册日期/机构")

    # 4) 组 (a) 候选 BioProject：esearch bioproject 查 CV601 / 接合转移子
    q4 = urllib.parse.quote("CV601[All Fields]")
    fetch("esearch_bioproject_CV601",
          f"{EUTILS}esearch.fcgi?db=bioproject&term={q4}&retmode=json&retmax=25&tool=IncFinder_Z02-PROV",
          "eutils/esearch.fcgi (db=bioproject)",
          note="(a)组备选BioProject：CV601 接合捕获研究")

    # 5) 组 (b) 补充：esearch bioproject PRJNA1289657（交叉核对UID）
    q5 = urllib.parse.quote("PRJNA1289657[All Fields]")
    fetch("esearch_bioproject_PRJNA1289657",
          f"{EUTILS}esearch.fcgi?db=bioproject&term={q5}&retmode=json&tool=IncFinder_Z02-PROV",
          "eutils/esearch.fcgi (db=bioproject)",
          note="(b)组BioProject UID交叉核对")

    # 6) Europe PMC：中山大学主题检索（2025-2026）
    q6 = urllib.parse.quote(
        '("Sun Yat-sen" AND Escherichia coli AND (plasmid OR incompatibility OR Inc)) '
        'AND (PUB_YEAR:2025 OR PUB_YEAR:2026)')
    fetch("epmc_search_sunsat_ecoli_2025_2026",
          f"{EPMC}?query={q6}&format=json&pageSize=25",
          "europepmc/rest/search",
          note="(a)组主题检索：中山大学+大肠杆菌+质粒/Inc，2025-2026")

    # 7) Europe PMC：(a) 组登录号直查
    acc_query = " OR ".join(GROUP_A)
    q7 = urllib.parse.quote(f"({acc_query})")
    fetch("epmc_search_groupA_accessions",
          f"{EPMC}?query={q7}&format=json&pageSize=25",
          "europepmc/rest/search",
          note="(a)组18个登录号全文直查")

    # 8) Europe PMC：LREC + APHA
    q8 = urllib.parse.quote(
        '(LREC AND Escherichia coli AND (APHA OR "Animal and Plant Health Agency"))')
    fetch("epmc_search_LREC_APHA",
          f"{EPMC}?query={q8}&format=json&pageSize=25",
          "europepmc/rest/search",
          note="(b)组主题检索：LREC菌株+APHA")

    # 9) Europe PMC：PRJNA1289657 直查
    q9 = urllib.parse.quote('(PRJNA1289657)')
    fetch("epmc_search_PRJNA1289657",
          f"{EPMC}?query={q9}&format=json&pageSize=25",
          "europepmc/rest/search",
          note="(b)组BioProject直查")

    # 10) Europe PMC：(b) 组菌株名直查
    q10 = urllib.parse.quote('(LREC4557 OR LREC5338 OR "2017ESBL-342")')
    fetch("epmc_search_groupB_strains",
          f"{EPMC}?query={q10}&format=json&pageSize=25",
          "europepmc/rest/search",
          note="(b)组菌株名（LREC4557/LREC5338/2017ESBL-342）全文直查")

    # 11) Europe PMC：CV601 + plasmid（(a) 组方法学/原文）
    q11 = urllib.parse.quote('(CV601 AND plasmid)')
    fetch("epmc_search_CV601_plasmid",
          f"{EPMC}?query={q11}&format=json&pageSize=25",
          "europepmc/rest/search",
          note="(a)组方法学：CV601 受体菌外源质粒捕获文献")

    # 12) Europe PMC：(b) 组 contig 登录号直查
    q12 = urllib.parse.quote('(' + " OR ".join(GROUP_B_CONTIGS) + ')')
    fetch("epmc_search_groupB_contigs",
          f"{EPMC}?query={q12}&format=json&pageSize=25",
          "europepmc/rest/search",
          note="(b)组5个WGS contig登录号全文直查")

    print("done.")


if __name__ == "__main__":
    main()
