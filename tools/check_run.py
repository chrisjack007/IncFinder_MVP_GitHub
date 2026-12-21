"""Summarize a formal delivery after independent verification. Never loads a model."""

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import common as c
import predict_rf


def coverage(folder, n, failed):
    if not n:
        return 0, 0
    meta = c.read_json(folder / c.P_META)
    arrays = predict_rf.load_arrays(folder / c.PROBS, n)
    passed = valid = 0
    for i in range(0, n, 4096):
        block = slice(i, i + 4096)
        passed += int(np.count_nonzero(arrays["gate"][block] == 1))
        valid += int(np.isfinite(arrays["stage2"][block]).all(axis=1).sum())
    lost = sum(item["stage"] == 2 for item in meta["failures"])
    c.require(len(meta["failures"]) == failed and passed == meta["gate_count"]
              and valid + lost == passed <= n, "Inconsistent prediction coverage")
    return passed, valid


def summarize(folder, source):
    start = time.monotonic()
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "cli.py"), "verify",
         "--source", str(folder), "--input", str(source)],
        stdout=subprocess.PIPE, check=True, text=True,
    )
    seconds = time.monotonic() - start
    checked = json.loads(result.stdout)
    run = c.read_json(folder / "run.json")
    c.require(checked["external_input"] and checked["verified"] == "all"
              and checked["run_id"] == run["run_id"] and run["run_type"] == "formal"
              and checked["flow_status"] == run["flow_status"] == "COMPLETE",
              "Expected a verified formal result")
    counts = checked["summary"]["records"]
    failed = checked["summary"]["failed_units"]
    c.require(sum(counts.values()) == run["record_count"], "Record count mismatch")
    n = run["unit_count"]
    passed, valid = coverage(folder, n, failed)
    metrics = run.get("metrics", {})
    return {
        "run_id": run["run_id"], "mode": run["length_mode"], "verified": True,
        "flow_status": run["flow_status"], "R": run["record_count"],
        "M": run["map_count"], "N": n, "G": passed, "V": valid,
        "records": counts, "failed_units": failed, "has_valid_stage2": valid > 0,
        "stages": checked["stage_states"], "device": run["plan"]["device"],
        "run_cumulative_s": run["elapsed_s"], "verify_process_s": round(seconds, 6),
        "sampled_peak": metrics.get("sampled_peak"),
        "sample_period_s": metrics.get("sample_period_s"),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="formal result directory")
    parser.add_argument("--input", type=Path, required=True, help="original input")
    args = parser.parse_args()
    try:
        print(json.dumps(summarize(args.source, args.input), allow_nan=False))
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)
    except c.Error as exc:
        sys.exit(str(exc))
