"""探查：三类来源各有多少 2025 年后、带 Inc 分型线索的质粒记录。只做 esearch 计数，不取序列。
用法: python -I probe_counts.py <out.json>
"""
import json, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone

BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
COMMON = dict(tool="incfinder_reliability", email="research@localhost")
DATE = '("2025/01/01"[PDAT]:"3000"[PDAT])'
INC_TERMS = " OR ".join(f'"{t}"' for t in [
    "IncFII", "IncFIB", "IncFIA", "IncFIC", "IncX3", "IncX1", "IncN", "IncHI2", "IncHI1", "IncI",
    "IncP", "IncK", "IncQ", "IncL", "IncR", "IncU", "IncY", "IncC", "Inc18", "IncB/O", "IncF",
    "IncA/C", "IncT", "IncW", "IncFIC)", "MOB-SUITE", "MOB_SUITE", "PlasmidFinder",
    "incompatibility group", "Inc group", "replicon typing", "relaxase typing",
])
ENV_TERMS = " OR ".join(f"{t}[All Fields]" for t in [
    "soil", "wastewater", "sewage", "sludge", "sediment", "rhizosphere", "river", "lake", "marine",
    "estuary", "seawater", "groundwater", "freshwater", "manure", "compost", "farm", "aquaculture",
    "environmental sample", "activated sludge", "bioreactor", "landfill", "wetland", "phyllosphere",
    "root", "plant", "vegetable", "food", "animal feces", "chicken", "pig", "cattle", "diarrhea",
])
QUERIES = {
    # --- GenBank (nuccore) ---
    "nuccore.plasmid_title.2025+": f'plasmid[Title] AND {DATE}',
    "nuccore.plasmid_title.INC.2025+": f'plasmid[Title] AND ({INC_TERMS}) AND {DATE}',
    "nuccore.plasmid_title.INC.ENV.2025+": f'plasmid[Title] AND ({INC_TERMS}) AND ({ENV_TERMS}) AND {DATE}',
    "nuccore.complete_sequence.INC.ENV.2025+": f'"complete sequence"[Title] AND plasmid[Title] AND ({INC_TERMS}) AND ({ENV_TERMS}) AND {DATE}',
    "nuccore.complete_sequence.ENV.2025+": f'"complete sequence"[Title] AND plasmid[Title] AND ({ENV_TERMS}) AND {DATE}',
    "nuccore.complete_sequence.2025+": f'"complete sequence"[Title] AND plasmid[Title] AND {DATE}',
    "nuccore.all.INC.2025+": f'({INC_TERMS}) AND {DATE}',
    # --- 文献 (pubmed) ---
    "pubmed.plasmid_typing.env.2025+": f'(plasmid*[Title/Abstract]) AND (MOB-SUITE[Title/Abstract] OR PlasmidFinder[Title/Abstract] OR "incompatibility group"[Title/Abstract] OR "replicon typing"[Title/Abstract] OR "Inc typing"[Title/Abstract] OR "Inc group"[Title/Abstract]) AND (soil[Title/Abstract] OR wastewater[Title/Abstract] OR sewage[Title/Abstract] OR sludge[Title/Abstract] OR sediment[Title/Abstract] OR rhizosphere[Title/Abstract] OR river[Title/Abstract] OR lake[Title/Abstract] OR marine[Title/Abstract] OR estuary[Title/Abstract] OR groundwater[Title/Abstract] OR freshwater[Title/Abstract] OR manure[Title/Abstract] OR compost[Title/Abstract] OR farm*[Title/Abstract] OR aquaculture[Title/Abstract] OR environmental[Title/Abstract]) AND 2025:2026[dp]',
    "pubmed.plasmid_typing.wastewater.2025+": f'(plasmid*[Title/Abstract]) AND (MOB-SUITE[Title/Abstract] OR PlasmidFinder[Title/Abstract] OR "incompatibility group"[Title/Abstract] OR "replicon typing"[Title/Abstract]) AND (wastewater[Title/Abstract] OR sewage[Title/Abstract] OR sludge[Title/Abstract] OR "activated sludge"[Title/Abstract] OR hospital[Title/Abstract]) AND 2025:2026[dp]',
    "pubmed.plasmid_typing.soil_plant.2025+": f'(plasmid*[Title/Abstract]) AND (MOB-SUITE[Title/Abstract] OR PlasmidFinder[Title/Abstract] OR "incompatibility group"[Title/Abstract] OR "replicon typing"[Title/Abstract]) AND (soil[Title/Abstract] OR rhizosphere[Title/Abstract] OR "plantassociated"[Title/Abstract] OR phyllosphere[Title/Abstract] OR endophyte*[Title/Abstract] OR root[Title/Abstract]) AND 2025:2026[dp]',
    "pubmed.plasmid_typing.water.2025+": f'(plasmid*[Title/Abstract]) AND (MOB-SUITE[Title/Abstract] OR PlasmidFinder[Title/Abstract] OR "incompatibility group"[Title/Abstract] OR "replicon typing"[Title/Abstract]) AND (river[Title/Abstract] OR lake[Title/Abstract] OR freshwater[Title/Abstract] OR groundwater[Title/Abstract] OR estuar*[Title/Abstract] OR seawater[Title/Abstract] OR "drinking water"[Title/Abstract]) AND 2025:2026[dp]',
    "pubmed.plasmidome.multi_habitat.2025+": f'(plasmidome[Title/Abstract] OR plasmid*[Title/Abstract]) AND (MOB-SUITE[Title/Abstract] OR PlasmidFinder[Title/Abstract]) AND (habitat*[Title/Abstract] OR "multiplerealtime"[Title/Abstract] OR compar*[Title/Abstract]) AND (metagenom*[Title/Abstract] OR "whole genome sequencing"[Title/Abstract]) AND 2025:2026[dp]',
    # --- BioProject ---
    "bioproject.plasmid.env.2025+": f'plasmid AND (soil OR wastewater OR sewage OR sludge OR sediment OR rhizosphere OR river OR lake OR marine OR estuary OR groundwater OR freshwater OR manure OR compost OR farm OR aquaculture OR environmental) AND ("2025/01/01"[PDAT]:"3000"[PDAT])',
}


def esearch(db, term, retmax=0):
    url = BASE + "esearch.fcgi?" + urllib.parse.urlencode(dict(db=db, term=term, retmax=retmax, retmode="json", **COMMON))
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=40) as r:
                d = json.loads(r.read().decode())
            res = d["esearchresult"]
            ids = res.get("idlist", []) if retmax else []
            return int(res["count"]), ids, res.get("querytranslation", "")[:300]
        except Exception as e:
            err = str(e)
            time.sleep(2 + attempt * 2)
    return None, [], err


out = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "queries": {}}
for key, term in QUERIES.items():
    db = key.split(".")[0]
    count, _, trans = esearch(db, term)
    out["queries"][key] = {"db": db, "term": term, "count": count, "translation_head": trans}
    print(f"{count!s:>8}  {key}", flush=True)
    time.sleep(0.4)
json.dump(out, open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
