"""Z02 文献全文：Europe PMC fullTextXML（仅开放 PMC）。逐篇记账。再用 DOI 查 Zagui 2026 的 PubMed 记录。
用法: python -I fetch_pmc.py <Z02_batch_dir>
"""
import hashlib, json, re, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

B = Path(sys.argv[1]); META = B / "01_metadata"; RAW = B / "00_raw_original" / "Z02-LIT" / "PMC"; RAW.mkdir(parents=True, exist_ok=True)
BJ = timezone(timedelta(hours=8))
now = lambda: datetime.now(BJ).isoformat(timespec="seconds")
PMC = {
    "FragaPampin2025_Vibrionaceae_replicon": "PMC7498323",
    "Winkler2026_Kp_OneHealth_plasmids": "PMC6764390",
    "Cummins2026_Ecoli_F_plasmidome": "PMC10703447",
    "He2026_European_urban_water_plasmids": "PMC5031140",
    "Mao2026_particle_attached_plasmid_diversity": "PMC4302049",
    "Debroas2025_global_metaplasmidome": "PMC2803857",
    "Zagui2026_related_CPE_wastewater_Brazil_PMC6986851": "PMC6986851",
    "Hwang2026_longread_ww_resistome": "PMC12853721",
}
TOOLS = re.compile(r"MOB-?SUITE|PlasmidFinder|COPLA|plasmidVerify|mlplasmids|MOB-?recon|PlasmidDRA|geNomad|PlasFlow|SCAPP|PlasME|PlasmidSPAdes|metaPLASMID|Recall|Centrifuge|PlaScope|PPR-Meta|DeepPlasmid", re.I)
DATA = re.compile(r"(PRJ[NED][A-Z]\d+|PRJDB\d+|SRP\d+|ERP\d+|DRP\d+|SAMN\d+|SRR\d+|ERR\d+| zenodo\.\d+|10\.5281/zenodo\.\d+|figshare|GenBank accession|BioProject)", re.I)
rows = []
for tag, pmc in PMC.items():
    url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmc}/fullTextXML"
    t0 = now(); e = dict(dataset="Z02-LIT", name=f"{pmc}_{tag}.xml", source=url, endpoint="EuropePMC fullTextXML", begin=t0, status="failed", bytes=0)
    try:
        with urllib.request.urlopen(url, timeout=120) as r:
            x = r.read(); e.update(code=r.status)
        (RAW / e["name"]).write_bytes(x)
        txt = x.decode("utf-8", "replace")
        body = re.sub(r"<[^>]+>", " ", txt)
        tools = sorted(set(m.group(0) for m in TOOLS.finditer(body)))
        dataids = sorted(set(DATA.findall(body)))
        incs = sorted(set(re.findall(r"\bInc[A-Z]{1,3}\d{0,2}\b", body)))
        supp = len(re.findall(r"<supplementary-material|<table-wrap|Table S\d", txt))
        e.update(status="saved", bytes=len(x), sha256=hashlib.sha256(x).hexdigest(), finished=now(), note=f"tools={'|'.join(tools)[:200]} dataids={len(dataids)} incs={len(incs)} supp={supp}")
        rows.append(dict(tag=tag, pmc=pmc, bytes=len(x), tools=tools, dataids=dataids[:12], inc_terms=incs[:25], n_inc_terms=len(incs), supp_mentions=supp,
                         doi=(re.search(r'<article-id pub-id-type="doi">([^<]+)', txt) or [None, ""])[1] if re.search(r'<article-id pub-id-type="doi">', txt) else "",
                         title=" ".join((re.search(r"<article-title>(.*?)</article-title>", txt, re.S) or [None, ""])[1].split())[:160] if re.search(r"<article-title>", txt, re.S) else "",
                         license=(re.search(r'<license-p>(.*?)</license-p>', txt, re.S).group(1)[:120] if re.search(r"<license-p>", txt, re.S) else "")))
        print(f"{pmc} {len(x):>9,d} B  tools={tools}  dataids={len(dataids)}  incs={len(incs)}  | {tag}", flush=True)
    except Exception as ex:
        e.update(error=f"{type(ex).__name__}: {ex}"[:200], finished=now()); print(f"{pmc} FAILED {e['error']} | {tag}", flush=True)
    with open(META / "transfer.jsonl", "a", encoding="utf-8") as f: f.write(json.dumps(e, ensure_ascii=False) + "\n")
    with open(META / "attempts.csv", "a", encoding="utf-8") as f: f.write(",".join(json.dumps(str(e.get(k, "")), ensure_ascii=False) for k in ("dataset", "name", "begin", "endpoint", "status", "bytes", "note")) + "\n")
    time.sleep(0.3)
json.dump(rows, open(B / "02_tables" / "pmc_fulltext_scan.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

# Zagui 2026 by DOI
C = dict(tool="incfinder_reliability", email="research@localhost")
url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?" + urllib.parse.urlencode(dict(db="pubmed", term="10.1016/j.ijantimicag.2026.107914[doi]", retmode="json", **C))
import xml.etree.ElementTree as ET
d = json.loads(urllib.request.urlopen(url, timeout=60).read())["esearchresult"]
print("\nZagui 2026 by DOI -> pmids", d["idlist"])
if d["idlist"]:
    url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?" + urllib.parse.urlencode(dict(db="pubmed", id=d["idlist"][0], rettype="abstract", retmode="xml", **C))
    x = urllib.request.urlopen(url, timeout=60).read(); (RAW / "pubmed_zagui2026.xml").write_bytes(x)
    art = next(ET.fromstring(x).iter("PubmedArticle")); a = art.find("MedlineCitation/Article")
    ids = {i.get("IdType"): i.text for i in art.iter("ArticleId")}
    print("PMID", art.findtext("MedlineCitation/PMID"), "| PMC", ids.get("pmc", "-"), "| DOI", ids.get("doi"))
    print(" ".join("".join(a.find("ArticleTitle").itertext()).split()))
    print(" ".join(" ".join("".join(ab.itertext()) for ab in a.iter("AbstractText")).split())[:1500])
    json.dump(dict(pmid=art.findtext("MedlineCitation/PMID"), pmcid=ids.get("pmc", ""), doi=ids.get("doi", ""), title=" ".join("".join(a.find("ArticleTitle").itertext()).split()),
                   abstract=" ".join(" ".join("".join(ab.itertext()) for ab in a.iter("AbstractText")).split())), open(B / "02_tables" / "zagui2026_pubmed.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
