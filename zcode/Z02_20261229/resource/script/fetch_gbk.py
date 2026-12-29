"""Z02-GBK-IE 取件：esearch 取 ID 列表，efetch 取 GenBank flat file 与 FASTA。逐请求写 transfer.jsonl / attempts.csv。
用法: python -I fetch_gbk.py <batch_dir>
"""
import hashlib, json, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

B = Path(sys.argv[1])
RAW = B / "00_raw_original" / "Z02-GBK-IE" / "NCBI"
META = B / "01_metadata"
RAW.mkdir(parents=True, exist_ok=True); META.mkdir(parents=True, exist_ok=True)
BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
COMMON = dict(tool="incfinder_reliability", email="research@localhost")
DATE = '("2025/01/01"[PDAT]:"3000"[PDAT])'
INC_TERMS = " OR ".join(f'"{t}"' for t in [
    "IncFII", "IncFIB", "IncFIA", "IncFIC", "IncX3", "IncX1", "IncN", "IncHI2", "IncHI1", "IncI",
    "IncP", "IncK", "IncQ", "IncL", "IncR", "IncU", "IncY", "IncC", "Inc18", "IncB/O", "IncF",
    "IncA/C", "IncT", "IncW", "MOB-SUITE", "MOB_SUITE", "PlasmidFinder",
    "incompatibility group", "Inc group", "replicon typing", "relaxase typing",
])
ENV_TERMS = " OR ".join(f"{t}[All Fields]" for t in [
    "soil", "wastewater", "sewage", "sludge", "sediment", "rhizosphere", "river", "lake", "marine",
    "estuary", "seawater", "groundwater", "freshwater", "manure", "compost", "farm", "aquaculture",
    "environmental sample", "activated sludge", "bioreactor", "landfill", "wetland", "phyllosphere",
    "root", "plant", "vegetable", "food", "animal feces", "chicken", "pig", "cattle", "diarrhea",
])
QUERIES = {
    "Q1_plasmid_INC_ENV": f"plasmid[Title] AND ({INC_TERMS}) AND ({ENV_TERMS}) AND {DATE}",
    "Q2_complete_INC_ENV": '"complete sequence"[Title] AND plasmid[Title] AND (' + INC_TERMS + ") AND (" + ENV_TERMS + ") AND " + DATE,
}
BJ = timezone(timedelta(hours=8))


def now():
    return datetime.now(BJ).isoformat(timespec="seconds")


def log(entry):
    with (META / "transfer.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    with (META / "attempts.csv").open("a", encoding="utf-8") as f:
        f.write(",".join(json.dumps(str(entry.get(k, "")), ensure_ascii=False) for k in
                        ("dataset", "name", "begin", "endpoint", "status", "code", "bytes", "note")) + "\n")


def request(name, endpoint, params, post=False, data=None, limit=50_000_000, note=""):
    url = BASE + endpoint + ".fcgi"
    full = url + "?" + urllib.parse.urlencode({**params, **COMMON}) if not post else url
    begin = now(); t0 = time.monotonic()
    entry = dict(dataset="Z02-GBK-IE", name=name, source=full if not post else url, endpoint=endpoint,
                 begin=begin, status="failed", code=None, bytes=0, sha256=None, note=note)
    for attempt in range(3):
        try:
            body = (urllib.parse.urlencode({**params, **COMMON}).encode() if post else None)
            req = urllib.request.Request(full, data=body)
            with urllib.request.urlopen(req, timeout=180) as r:
                code = r.status
                chunks, total = [], 0
                while True:
                    c = r.read(1 << 20)
                    if not c:
                        break
                    total += len(c)
                    if total > limit:
                        raise RuntimeError("per-request limit exceeded")
                    chunks.append(c)
            payload = b"".join(chunks)
            path = RAW / name
            with path.open("xb") as f:
                f.write(payload)
            entry.update(status="saved", code=code, bytes=total,
                         sha256=hashlib.sha256(payload).hexdigest(), saved_path=str(path.relative_to(B)).replace("\\", "/"),
                         content_type=r.headers.get("Content-Type"), finished=now(), seconds=round(time.monotonic() - t0, 3))
            if attempt:
                entry["retries"] = attempt
            log(entry)
            print(f"  {name:28s} {code} {total:>10,d} B  {entry['seconds']:>7.2f}s", flush=True)
            time.sleep(0.5)
            return payload
        except Exception as e:
            entry.update(status="failed", error=f"{type(e).__name__}: {e}"[:300], finished=now())
            if Path(RAW / name).exists():
                (RAW / name).unlink()
            if attempt == 2:
                log(entry); print(f"  {name:28s} FAILED {entry['error']}", flush=True); return None
            time.sleep(3 * (attempt + 1))


ids = {}
for key, term in QUERIES.items():
    payload = request(f"esearch_{key}.xml", "esearch", dict(db="nuccore", term=term, retmax=100000, retmode="xml"), note=term)
    if payload is None:
        sys.exit(f"esearch {key} failed")
    import xml.etree.ElementTree as ET
    root = ET.fromstring(payload)
    cnt = root.findtext("Count")
    got = [e.text for e in root.iter("Id")]
    ids[key] = dict(count=int(cnt), ids=got, term=term)
    print(f"{key}: count={cnt} ids={len(got)}", flush=True)
    (RAW / f"esearch_{key}_ids.txt").write_text("\n".join(got) + "\n", encoding="utf-8")

union = sorted({i for v in ids.values() for i in v["ids"]}, key=int)
(RAW / "union_ids.txt").write_text("\n".join(union) + "\n", encoding="utf-8")
json.dump({k: dict(count=v["count"], n_ids=len(v["ids"]), term=v["term"]) for k, v in ids.items()} |
          {"union": len(union)}, open(META / "esearch_summary.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"union ids: {len(union)}", flush=True)

CH = 100
for rettype, ext in (("gb", "gb"), ("fasta", "fasta")):
    for i in range(0, len(union), CH):
        part = union[i:i + CH]
        request(f"{ext}_chunk{i // CH + 1:02d}.{ext}", "efetch",
                dict(db="nuccore", id=",".join(part), rettype=rettype, retmode="text"), post=True,
                note=f"records {i + 1}-{i + len(part)} of {len(union)}")
        time.sleep(0.4)
print("done", now())
