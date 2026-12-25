"""A run writes into a private work directory until the complete result verifies."""
import csv
from contextlib import contextmanager
import gzip
import hashlib
import json
import os
import platform
import sys
import time
import uuid
import zlib
from collections import Counter
from itertools import zip_longest
from pathlib import Path

from .models import FEATURES, PROBS, IDENTITY, compute, inspect_arrays
from .rules import STATES, planned
from .table import COLUMNS, render

TABLE = "sequence_results.csv"
PLAN = "details/records.jsonl"


def digest(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def require(condition, problem):
    if not condition:
        raise ValueError(problem)


def code_id():
    package = Path(__file__).parent
    return {p.name: digest(p) for p in sorted(package.iterdir()) if p.suffix in {".py", ".tsv"}}


def plan(source, mode, folder):
    counts = dict(R=0, M=0, N=0, G=0, V=0, failed_units=0)
    with (folder / PLAN).open("x", encoding="utf-8") as stream:
        for row, _ in planned(source, mode):
            print(json.dumps(row, ensure_ascii=False), file=stream)
            counts["R"] += 1
            counts["M"] += max(1, len(row["parts"]))
            counts["N"] += sum(i is not None for _, _, i in row["parts"])
    return counts


def produce(folder, mode, scores):
    states = Counter(dict.fromkeys(STATES, 0))
    with (folder / PLAN).open(encoding="utf-8") as records, \
            (folder / TABLE).open("x", encoding="utf-8-sig", newline="") as table:
        writer = csv.DictWriter(table, COLUMNS, lineterminator="\n")
        writer.writeheader()
        for raw in records:
            values = render(json.loads(raw), mode, scores)
            writer.writerow(values)
            states[values["status"]] += 1
    return dict(states)


def verify(folder, source, receipt=None):
    require(folder.parent.name != ".work", "unpublished work directory")
    manifest = folder / "run.json"
    if receipt is not None:
        require(receipt.read_text().strip() == digest(manifest), "run.json differs from receipt")
    return check_contents(folder, source, manifest)


@contextmanager
def csv_rows(table):
    limit = csv.field_size_limit()
    try:
        yield csv.DictReader(table)
    finally:
        if csv.field_size_limit() != limit:
            csv.field_size_limit(limit)


def check_contents(folder, source, manifest):
    run = json.loads(manifest.read_text())
    require(run["state"] == "COMPLETE" and folder.name == run["run_id"], "run identity")
    require(run["input_sha256"] == digest(source), "input SHA-256 mismatch")
    require(run["code"] == code_id(), "code version mismatch")
    require(run["mode"] in ("direct", "weighted"), "invalid mode")
    files = {TABLE, PLAN}
    if not run["counts"]["N"]:
        require(run["model"] is None, "unexpected model info")
    if run["counts"]["N"]:
        files.update((FEATURES, PROBS))
        require(run["model"]["identity"] == IDENTITY, "wrong model identity")
    require(set(run["files"]) == files, "manifest file list")
    for name in files:
        path = folder / name
        require(path.is_file() and not path.is_symlink() and digest(path) == run["files"][name],
                f"missing or changed {name}")
    tally = dict(N=run["counts"]["N"], G=0, V=0, failed_units=0)
    scores = inspect_arrays(folder, tally) if tally["N"] else None
    states = Counter(dict.fromkeys(STATES, 0))
    mapped = units = 0
    with (folder / PLAN).open(encoding="utf-8") as plans, \
            (folder / TABLE).open(encoding="utf-8-sig", newline="") as table, csv_rows(table) as rows:
        require(rows.fieldnames == COLUMNS, "CSV columns")
        expected = planned(source, run["mode"])
        for item, raw in zip_longest(expected, plans):
            # A legitimate input header can exceed the default CSV field limit.
            if item and len(item[0]["header"]) > csv.field_size_limit():
                csv.field_size_limit(len(item[0]["header"]))
            actual = next(rows, None)
            require(item and raw and actual, "record count mismatch")
            row, _ = item
            require(json.loads(raw) == row, f"invalid mapping at {row['row_index']}")
            require(actual == render(row, run["mode"], scores), f"CSV row {row['row_index']}")
            states[actual["status"]] += 1
            mapped += max(1, len(row["parts"]))
            units += sum(i is not None for _, _, i in row["parts"])
        require(next(rows, None) is None, "record count mismatch")
    require(dict(states) == run["records"], "record status totals")
    require(units == tally["N"], "feature count mismatch")
    counts = dict(R=sum(states.values()), M=mapped, **tally)
    require(counts == run["counts"], "coverage totals")
    require(digest(source) == run["input_sha256"], "input changed during verification")
    return dict(verified=True, run_id=folder.name, counts=counts, records=dict(states))


def named_id(source, mode):
    stem = source.name
    if stem.lower().endswith(".gz"):
        stem = stem[:-3]
    if Path(stem).suffix.lower() in {".fa", ".fasta", ".fna", ".fq", ".fastq"}:
        stem = Path(stem).stem
    safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in stem)
    prefix = safe.encode("utf-8")[:120].decode("utf-8", "ignore").strip("-_.")
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    return f"{prefix or 'input'}_{mode}_{stamp}-{mode[0].upper()}-{uuid.uuid4()}"


def run(source, mode, out_dir, config=None, *, named=False):
    started = time.monotonic()
    if named:
        from .installation import Error
        out_dir = out_dir.resolve()
        if any((p / "run.json").exists() or p.name == ".work" for p in (out_dir, *out_dir.parents)):
            raise Error(12, "Output root cannot be within an existing run")
        if any((out_dir / name).is_symlink() for name in (".work", "receipts")):
            raise Error(12, "Working and receipt directories cannot be links")
        if out_dir.exists() and not out_dir.is_dir():
            raise Error(12, "Output root must be a directory")
    run_id = named_id(source, mode) if named else uuid.uuid4().hex
    folder = out_dir / ".work" / run_id
    result = (out_dir if named else out_dir / "results") / run_id
    require(not result.exists(), "result already exists")
    folder.mkdir(parents=True)
    (folder / "details").mkdir()
    initial = digest(source)
    print("Reading input", file=sys.stderr)
    try:
        counts = plan(source, mode, folder)
    except (ValueError, EOFError, gzip.BadGzipFile, zlib.error) as error:
        if named:
            raise Error(10, str(error) or "Invalid compressed input") from error
        raise
    prepared = time.monotonic()
    scores = None
    model = None
    if counts["N"]:
        model = compute(config, source, mode, folder, counts["N"])
        scores = inspect_arrays(folder, counts)
    computed = time.monotonic()
    states = produce(folder, mode, scores)
    published = time.monotonic()
    names = [PLAN, TABLE] + ([FEATURES, PROBS] if model else [])
    info = dict(run_id=run_id, state="COMPLETE", mode=mode, counts=counts, records=states,
                code=code_id(), input_sha256=initial, python=platform.python_version(), model=model,
                seconds=dict(prepare=prepared-started, compute=computed-prepared,
                             write=published-computed), files={p: digest(folder / p) for p in names})
    if named:
        info["settings"] = {k: config[k] for k in (
            "device", "batch_size", "max_batch_bases", "threads", "rf_block")}
        info["settings"]["config_sha256"] = config["config_source"]["sha256"]
    manifest = folder / "pending.json"
    manifest.write_text(json.dumps(info, indent=2) + "\n")
    check_contents(folder, source, manifest)
    result.parent.mkdir(exist_ok=True)
    receipt = out_dir / "receipts" / (run_id + ".sha256")
    receipt.parent.mkdir(exist_ok=True)
    require(not result.exists(), "result already exists")
    with receipt.open("x") as stream:
        print(digest(manifest), file=stream)
    os.rename(manifest, folder / "run.json")
    os.rename(folder, result)
    return dict(directory=str(result.resolve()), receipt=str(receipt.resolve()),
                run_id=run_id, counts=counts, records=states)
