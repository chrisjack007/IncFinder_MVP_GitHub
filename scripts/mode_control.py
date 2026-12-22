"""Streaming record planning and aggregation, transactional runs and read-only checks."""

import csv
import os
import shlex
import hashlib
import shutil
import sys
import uuid
from collections import Counter
from contextlib import ExitStack, nullcontext
from functools import partial
from itertools import groupby, zip_longest
from pathlib import Path
from tempfile import TemporaryDirectory

import encode_ntv3
import numpy as np
import predict_rf
import read_sequences as reader
import write_csv as writer
from common import (
    CSV,
    F_META,
    FILES,
    FRAG,
    INDEX,
    INDEX_FIELDS,
    JSONL,
    MANAGED,
    MAP,
    MAP_FIELDS,
    P_META,
    STAGES,
    Error,
    asset_rows,
    compact,
    contract,
    digest,
    error_code,
    lock,
    path_for,
    read_json,
    require,
    rules,
    sha,
    signature,
    space,
    table,
    thresholds,
    utc,
    versions,
    write_json,
)

DONE = ("completed", "reused")
RECEIPT = "run.json"
RESOURCE_KEYS = ("device", "batch_size", "max_batch_bases", "threads", "rf_block")
OUTCOMES = ("predicted", "skipped", "unscoreable", "incomplete", "failed")


def segments(length):
    """One-based closed intervals. Rebalance the last full window before a short tail."""
    start = 1
    while length - start + 1 > 10000:
        width = 5000 if length - start + 1 < 10200 else 10000
        yield start, start + width - 1
        start += width
    yield start, length


def plan_rows(rec, mode):
    seq = rec.sequence
    if seq is None:
        yield (
            [rec.row_index, rec.record_id, rec.header, "", rec.sha256]
            + [""] * 6
            + ["skipped", "invalid_character"],
            None,
        )
        return
    size = len(seq)
    base = [rec.row_index, rec.record_id, rec.header, size, rec.sha256]
    status = "skipped"
    if not size:
        reason = "empty_sequence"
    elif set(seq) - set("ACGTN"):
        reason = "invalid_character"
    elif not seq.strip("N"):
        status, reason = "unscoreable", "all_n_sequence"
    elif size < 200:
        reason = "below_minimum_length"
    elif mode == "direct" and size > 10000:
        reason = "above_maximum_length"
    else:
        for k, (a, b) in enumerate(segments(size), 1):
            unit = f"R{rec.row_index:06d}_S{k:03d}"
            part = seq[a - 1 : b]
            weight = repr(len(part) / size) if mode == "weighted" else ""
            status, reason = ("ready", "" if rec.record_id else "missing_header")
            if not part.strip("N"):
                status, reason = "unscoreable", "all_n_fragment"
            yield base + [unit, k, a, b, weight, digest(part.encode()), status, reason], part
        return
    yield base + [""] * 6 + [status, reason], None


def prepare(path, out, run, monitor):
    monitor.begin("prepare", reader.source_info(path)["size"])
    facts = {}
    count = units = 0
    (out / MAP).parent.mkdir(parents=True, exist_ok=True)
    export = "fragments" in run["exports"]
    with (
        (out / MAP).open("x", encoding="utf8", newline="") as dst,
        (out / FRAG).open("x", encoding="utf8") if export else nullcontext() as fasta,
    ):
        rows = csv.writer(dst, delimiter="\t", lineterminator="\n")
        rows.writerow(MAP_FIELDS)
        for rec in reader.iter_records(path, facts, monitor):
            for row, seq in plan_rows(rec, run["length_mode"]):
                rows.writerow(row)
                count += 1
                units += int(row[-2] == "ready")
                if fasta and seq is not None:
                    fasta.write(f">{row[5]}\n{seq}\n")
            monitor.detail = f"records={rec.row_index + 1} map_rows={count}"
    if run.get("input_sha256"):
        require(run["input_sha256"] == facts["sha256"], "Input bytes changed")
    info = dict(
        schema_version="1",
        run_id=run["run_id"],
        length_mode=run["length_mode"],
        input_path=str(path),
        input_sha256=facts["sha256"],
        map_sha256=sha(out / MAP),
        prepare_rules_sha256=rules()["prepare"],
    )
    run.update(
        prepare=info,
        prepare_sha256=signature(info),
        input_info=facts,
        input_sha256=facts["sha256"],
        record_count=facts["records"],
        map_count=count,
        unit_count=units,
        actual_path=str(path),
        second_pass=None,
    )
    monitor.emit()


def locate(folder, run, override=None, force=False):
    path = Path(override or run.get("actual_path") or run["prepare"]["input_path"])
    if not override and not path.is_absolute():
        path = folder / path
    path = path.resolve()
    info = reader.source_info(path)
    before = run.get("input_info")
    if before:
        require(before["size"] == info["size"], "Input size changed")
        if override or force or before["mtime_ns"] != info["mtime_ns"]:
            require(sha(path) == run["input_sha256"], "Input SHA-256 mismatch")
    return path


def iter_units(path, folder, run):
    """The generator must reach EOF, including every skipped row, before committing."""
    expected = table(folder / MAP, MAP_FIELDS)
    facts = {}
    count = 0
    for rec in reader.iter_records(path, facts):
        for planned, seq in plan_rows(rec, run["length_mode"]):
            row = next(expected, None)
            require(
                row and list(row.values()) == list(map(str, planned)),
                f"Record or unit changed: row {rec.row_index}",
            )
            if row["plan_status"] == "ready":
                yield count, row["unit_id"], seq, row["unit_sha256"]
                count += 1
    require(
        next(expected, None) is None
        and count == run["unit_count"]
        and facts["records"] == run["record_count"]
        and facts["sha256"] == run["input_sha256"],
        "Second pass differs",
    )
    run.update(actual_path=str(path), second_pass=facts)


def groups(folder, run, indexed):
    """Check the ordered join without loading either TSV in full."""
    index = iter(table(folder / INDEX, INDEX_FIELDS)) if indexed else None
    records = units = total = 0
    mapping = table(folder / MAP, MAP_FIELDS)
    for key, group in groupby(mapping, lambda r: r["row_index"]):
        rows = list(group)
        first = rows[0]
        require(key == str(records) and len(first["sequence_sha256"]) == 64, "Record identity")
        length = int(first["length_bp"]) if first["length_bp"] else None
        positions = []
        last = 0
        for k, row in enumerate(rows, 1):
            total += 1
            status = row["plan_status"]
            require(
                status in ("skipped", "unscoreable", "ready")
                and all(row[f] == first[f] for f in MAP_FIELDS[:5]),
                "Mixed record",
            )
            if not row["unit_id"]:
                require(
                    len(rows) == 1
                    and status != "ready"
                    and (length is not None or status == "skipped"),
                    "Missing unit",
                )
                continue
            a, b = int(row["start_bp"]), int(row["stop_bp"])
            require(
                row["unit_id"] == f"R{records:06d}_S{k:03d}"
                and row["segment_index"] == str(k)
                and a == last + 1
                and a <= b <= length
                and len(row["unit_sha256"]) == 64
                and status != "skipped",
                "Unit coordinates",
            )
            last = b
            if run["length_mode"] == "direct":
                require(
                    not row["weight"]
                    and row["sequence_sha256"] == row["unit_sha256"]
                    and len(rows) == 1,
                    "Direct record",
                )
            else:
                require(float(row["weight"]) == (b - a + 1) / length, "Weight")
            if status == "ready":
                if index is not None:
                    idx = next(index, None)
                    require(
                        idx
                        and list(idx.values())
                        == [str(units), row["unit_id"], str(b - a + 1), row["unit_sha256"]],
                        "Feature join",
                    )
                positions.append((units, row))
                units += 1
        require(not last or last == length, "Incomplete coverage")
        records += 1
        yield rows, positions
    require(
        (records, total, units) == (run["record_count"], run["map_count"], run["unit_count"])
        and (index is None or next(index, None) is None),
        "Record/map/feature counts",
    )


def label_names(mask):
    return [name for name, yes in zip(writer.LABELS, mask, strict=True) if yes]


def summarize(rows, positions, arrays, mode, cuts):
    row = rows[0]
    weighted = mode == "weighted"
    result = dict.fromkeys(writer.FIELDS)
    result.update(
        row_index=int(row["row_index"]),
        record_id=row["record_id"],
        header=row["header"],
        length_mode=mode,
        length_bp=int(row["length_bp"]) if row["length_bp"] else None,
        status=row["plan_status"],
        reason=row["reason"],
        failed_unit_ids=[],
    )
    if weighted:
        result.update(
            fragment_count=sum(bool(r["unit_id"]) for r in rows), fragment_support_reason=""
        )
    if not positions:
        return result
    valid = []
    for idx, part in positions:
        if arrays["internal_status"][idx] == "failed":
            result["failed_unit_ids"].append(part["unit_id"])
        else:
            valid.append(idx)
    if len(valid) < len(rows):
        result.update(
            status="incomplete" if valid else "failed",
            reason="calculation_failed" if result["failed_unit_ids"] else "all_n_fragment",
        )
        if valid:
            result.update(
                incomplete_fragment_labels=label_names(arrays["labels"][valid].any(axis=0)),
                fragment_support_reason="full_length_incomplete",
            )
        return result
    if weighted:
        weights = np.array([float(r["weight"]) for r in rows], dtype=np.float64)
        first = float(np.dot(weights, arrays["stage1"][valid]))
        passed = arrays["gate"][valid] == 1
        gate = int(first >= 0.5)
        result.update(stage1_weighted=first, scored_length_ratio=float(weights[passed].sum()))
        hits = []
        if gate:
            local = np.where(passed[:, None], arrays["stage2"][valid], 0.0)
            scores = (local * weights[:, None]).sum(axis=0)
            hits = label_names(scores >= cuts)
            result["weighted_scores"] = scores.tolist()
        candidates = [
            name for name in label_names(arrays["labels"][valid].any(axis=0)) if name not in hits
        ]
        result.update(candidate_labels=candidates, incomplete_fragment_labels=[])
        if candidates:
            result["fragment_support_reason"] = (
                "below_full_length_label_threshold" if gate else "full_length_gate_rejected"
            )
    else:
        gate = int(arrays["gate"][valid[0]])
        hits = label_names(arrays["labels"][valid[0]])
    result.update(
        status="predicted",
        gate_pass=gate,
        predicted_label_count=len(hits),
        result=";".join(hits) if hits else "Inc Unclassified",
    )
    return result


def aggregate(folder, run):
    n = run["unit_count"]
    arrays = predict_rf.check_prediction(folder, n) if n else {}
    cuts = np.array(thresholds())
    for rows, positions in groups(folder, run, bool(n)):
        yield summarize(rows, positions, arrays, run["length_mode"], cuts)


def record_stream(folder, run, monitor=None, export=None):
    hasher = hashlib.sha256()
    stats = Counter(dict.fromkeys(OUTCOMES, 0))
    failures = 0
    for i, obj in enumerate(aggregate(folder, run)):
        writer.validate_record(obj, i, run["length_mode"])
        line = (compact(obj) + "\n").encode()
        hasher.update(line)
        stats[obj["status"]] += 1
        failures += len(obj["failed_unit_ids"])
        if export:
            export.write(line)
        if monitor:
            monitor.tick(i + 1)
        yield obj
    result = dict(
        records=dict(stats),
        failed_units=failures,
        successful_units=run["unit_count"] - failures,
        records_sha256=hasher.hexdigest(),
    )
    if run.get("summary") is not None:
        require(result == run["summary"], "Aggregate evidence mismatch")
    else:
        run["summary"] = result


def trusted_records(folder, run, detail):
    """Replay the sealed summary. Validate attribution without running aggregation."""
    summary = run.get("summary") or {}
    digest_value = summary.get("records_sha256")
    require(digest_value and "records" in summary, "Missing summary evidence", 21)
    regular(detail)
    require(sha(detail) == digest_value, "JSONL digest")
    failures = set()
    if run["unit_count"]:
        meta = read_json(folder / P_META)
        failures = {f["feature_index"] for f in meta["failures"]}
    counts = Counter(dict.fromkeys(OUTCOMES, 0))
    hasher = hashlib.sha256()
    rows = groups(folder, run, bool(run["unit_count"]))
    records = writer.records_from_json(detail)
    for index, (record, group) in enumerate(zip_longest(records, rows)):
        require(isinstance(record, dict) and group is not None, "JSONL row count")
        writer.validate_record(record, index, run["length_mode"])
        parts, positions = group
        first = parts[0]
        length = int(first["length_bp"]) if first["length_bp"] else None
        require(
            record["length_bp"] == length
            and record["record_id"] == first["record_id"]
            and record["header"] == first["header"],
            "JSONL record identity",
        )
        if run["length_mode"] == "weighted":
            require(
                record["fragment_count"] == sum(bool(row["unit_id"]) for row in parts),
                "JSONL fragment count",
            )
        failed = [row["unit_id"] for i, row in positions if i in failures]
        require(record["failed_unit_ids"] == failed, "JSONL failure attribution")
        valid = len(positions) - len(failed)
        status, reason = first["plan_status"], first["reason"]
        if positions:
            if valid == len(parts):
                status = "predicted"
            else:
                status = "incomplete" if valid else "failed"
                reason = "calculation_failed" if failed else "all_n_fragment"
        require(record["status"] == status and record["reason"] == reason, "JSONL state")
        counts[status] += 1
        hasher.update((compact(record) + "\n").encode())
        yield record
    require(
        summary
        == dict(
            records=dict(counts),
            failed_units=len(failures),
            successful_units=run["unit_count"] - len(failures),
            records_sha256=hasher.hexdigest(),
        ),
        "JSONL summary mismatch",
    )


def dependencies(run, stage):
    n = run.get("unit_count")
    names = {
        "prepare": [],
        "encode": [MAP],
        "predict": [F_META],
        "aggregate": [MAP] + ([INDEX, P_META] if n else []),
        "write": [],
    }[stage]
    deps = {name: run["files"][name]["sha256"] for name in names}
    if stage == "write":
        deps["records"] = run["summary"]["records_sha256"]
    if stage != "prepare":
        deps["prepare"] = run["prepare_sha256"]
    deps["input"] = run["input_sha256"]
    return deps


def descriptor(path):
    return dict(status="present", size=path.stat().st_size, sha256=sha(path))


class RunState(dict):
    """Bind a working copy to the receipt read under the directory lock."""

    receipt = None


def regular(path):
    require(
        not path.is_symlink()
        and not any(p.is_symlink() for p in path.parents)
        and path.resolve() == path,
        f"Unsafe path: {path.name}",
    )
    require(path.is_file() and path.lstat().st_nlink == 1, f"Expected a private file: {path.name}")


def registered(folder, name, info):
    path = folder / name
    require(info.get("sha256") and "size" in info, "Missing evidence: " + name, 21)
    regular(path)
    require(info == descriptor(path), f"Missing or changed: {name}")


def load_run(folder):
    path = folder / RECEIPT
    require(not path.is_symlink(), "Unexpected receipt link")
    require(path.exists(), "Missing run receipt", 21)
    regular(path)
    marker = folder / ".committing"
    require(
        not marker.exists() and not marker.is_symlink(), "Interrupted commit, isolate directory"
    )
    receipt = descriptor(path)
    run = read_json(path)
    registered(folder, RECEIPT, receipt)
    require(
        isinstance(run, dict)
        and all(
            k in run
            for k in (
                "run_id",
                "run_type",
                "operation",
                "length_mode",
                "stages",
                "files",
                "definitions",
                "revision",
                "history",
                "plan",
                "envelope_sha256",
            )
        ),
        "Missing run evidence",
        21,
    )
    # Reject corrupt containers before looking up fields or applying a saved plan.
    require(
        all(isinstance(run[key], dict) for key in ("stages", "files", "plan", "definitions"))
        and isinstance(run["history"], list)
        and type(run["revision"]) is int
        and all(
            run.get(key) is None or isinstance(run[key], dict)
            for key in ("summary", "write_input", "input_info", "prepare")
        ),
        "Invalid receipt structure",
    )
    require(
        set(run["stages"]) == set(STAGES) and set(run["files"]) == set(MANAGED),
        "Incomplete registration",
        21,
    )
    for entry in (*run["stages"].values(), *run["files"].values()):
        require(isinstance(entry, dict) and entry.get("status"), "Missing registration state", 21)
    if run["stages"]["prepare"].get("status") in DONE:
        require(
            all(
                k in run
                for k in (
                    "prepare",
                    "prepare_sha256",
                    "input_sha256",
                    "input_info",
                    "unit_count",
                    "map_count",
                    "record_count",
                )
            ),
            "Missing preparation evidence",
            21,
        )
    for name, entry in run["files"].items():
        if entry.get("status") == "present":
            require(entry.get("sha256") and "size" in entry, f"Missing digest: {name}", 21)
    expected = run.pop("envelope_sha256")
    require(expected == signature(run), "Receipt inconsistent")
    require(
        run["run_type"] in ("formal", "review")
        and run["length_mode"] in ("direct", "weighted")
        and len(run["history"]) == max(0, run["revision"] - 1),
        "Receipt identity",
    )
    bound = RunState(run)
    bound.receipt = receipt
    return bound


def completed(run, stage):
    return run["stages"][stage]["status"] in DONE


def check(folder, run, through, monitor, explicit=False, source_json=None):
    """Validate only the requested prefix. Never invoke a model or modify the source."""
    end = STAGES.index(through)
    if explicit:
        require(completed(run, through), f"{through}: " + run["stages"][through]["status"], 12)
    definitions = rules()
    names = [f for s in STAGES[: end + 1] for f in FILES[s]]
    monitor.begin("verify." + through, len(names))
    checked = 0
    try:
        for stage in STAGES[: end + 1]:
            state = run["stages"][stage]
            active = completed(run, stage)
            if (
                stage in ("encode", "predict")
                and run["unit_count"] == 0
                and completed(run, "prepare")
            ):
                require(state["status"] == "not_applicable", "Unexpected model stage")
            else:
                require(active, f"{stage} required", 12)
            if active:
                require(
                    definitions[stage] == state["rules_sha256"]
                    and state["inputs"] == dependencies(run, stage),
                    f"Stale {stage} dependency",
                )
            for name in FILES[stage]:
                info = run["files"][name]
                if info["status"] == "present":
                    registered(folder, name, info)
                else:
                    require(
                        not active or name in (FRAG, JSONL), f"Missing registration: {name}", 21
                    )
                    require(not (folder / name).exists(), "Unexpected artifact: " + name)
                checked += 1
                monitor.tick(checked, name)
            if not active:
                continue
            n = run["unit_count"]
            if stage == "prepare":
                p = run["prepare"]
                require(
                    run["prepare_sha256"] == signature(p)
                    and p["map_sha256"] == run["files"][MAP]["sha256"]
                    and p["length_mode"] == run["length_mode"]
                    and p["input_sha256"] == run["input_sha256"]
                    and p["prepare_rules_sha256"] == definitions["prepare"],
                    "Preparation evidence",
                )
                for _ in groups(folder, run, False):
                    pass
            if stage in ("encode", "predict") and "plan" in state:
                receipt = read_json(folder / (F_META if stage == "encode" else P_META))
                require(
                    receipt["plan"] == state["plan"]
                    and receipt["config_source"] == state["config_source"],
                    "Stage resource plan",
                )
            if stage == "encode":
                meta = read_json(folder / F_META)
                require(
                    meta["inputs"] == state["inputs"]
                    and meta["rules_sha256"] == definitions[stage]
                    and meta["run_id"] == state["producer_id"]
                    and run["second_pass"]["sha256"] == run["input_sha256"],
                    "Encoding origin",
                )
                predict_rf.validate_features(folder, n)
                for _ in groups(folder, run, True):
                    pass
            if stage == "predict":
                meta = read_json(folder / P_META)
                require(
                    meta["inputs"] == state["inputs"]
                    and meta["rules_sha256"] == definitions[stage]
                    and meta["run_id"] == state["producer_id"]
                    and meta["features_receipt_sha256"] == sha(folder / F_META),
                    "Prediction origin",
                )
                predict_rf.check_prediction(folder, n)
            if stage == "aggregate":
                require(run.get("summary"), "No aggregate evidence", 21)
                item = run["files"][JSONL]
                if item["status"] == "present":
                    require_detail(run)
                detail = source_json or (folder / JSONL if item["status"] == "present" else None)
                if run["run_type"] == "review":
                    require_detail(run)
                if detail is not None:
                    replay = partial(trusted_records, folder, run, detail)
                else:
                    replay = partial(record_stream, folder, run)
                if through == "aggregate":
                    for _ in replay():
                        pass
            if stage == "write":
                require(
                    run["write_input"]["sha256"] == run["summary"]["records_sha256"],
                    "Wrong write input",
                )
                writer.validate_rows(
                    folder / CSV,
                    replay(),
                    run["record_count"],
                    run["length_mode"],
                )
    except KeyError as exc:
        raise Error(21, f"Missing evidence {exc}") from exc
    except (ValueError, TypeError, IndexError, csv.Error) as exc:
        raise Error(20, f"Invalid evidence: {exc}") from exc
    monitor.emit()


def verify(folder, run, options, monitor):
    if options.input:
        locate(folder, run, options.input)
    if options.scope != "all":
        check(folder, run, options.scope, monitor, True)
    else:
        require(completed(run, "prepare"), "No committed preparation", 12)
        last = next(s for s in reversed(STAGES) if completed(run, s))
        check(folder, run, last, monitor)
        for name, item in run["files"].items():
            if item["status"] != "present" and (folder / name).exists():
                raise Error(20, "Isolate stale file: " + name)
        if run["run_type"] == "formal":
            require(last == "write", "Unfinished formal run", 12)
    return report(
        folder,
        run,
        stage_states={s: v["status"] for s, v in run["stages"].items()},
        verified=options.scope,
        external_input=bool(options.input),
        jsonl=run["files"][JSONL]["status"],
    )


def _empty_slot(path):
    require(
        not path.is_symlink()
        and not any(p.is_symlink() for p in path.parents)
        and path.resolve() == path,
        "Unsafe target: " + path.name,
    )
    require(not path.exists(), "Unmanaged file: " + path.name, 12)


def _clear_backup(backup, moved, previous):
    """Only unlink the old files we moved. Unexpected contents remain isolated."""
    dirs = {backup}
    for name in moved:
        file = backup / name
        if file.exists() or file.is_symlink():
            registered(backup, name, previous[name])
            file.unlink()
        dirs.update(p for p in file.parents if backup in p.parents)
    for directory in sorted(dirs, key=lambda p: len(p.parts), reverse=True):
        directory.rmdir()


def commit(folder, out, run, old):
    """Preflight the entire replacement set before moving any file under the write lock."""
    previous = {k: v for k, v in old.items() if v["status"] == "present"}
    if run.receipt is not None:
        previous[RECEIPT] = run.receipt
    changed = [
        name
        for name in MANAGED
        if (out / name).is_file()
        or (name in previous and run["files"][name]["status"] != "present")
    ]
    # Invalidated names may since have been reused by the user. They are not ours.
    for name in MANAGED:
        if name not in previous and name not in changed:
            _empty_slot(folder / name)
    sealed = dict(run, envelope_sha256=signature(run))
    write_json(out / RECEIPT, sealed)
    require(read_json(out / RECEIPT) == sealed, "Receipt write")
    changed.append(RECEIPT)
    incoming = {**run["files"], RECEIPT: descriptor(out / RECEIPT)}
    for name in changed:
        if name in previous:
            registered(folder, name, previous[name])
        else:
            _empty_slot(folder / name)
        if incoming[name]["status"] == "present":
            registered(out, name, incoming[name])
    marker = folder / ".committing"
    backup = folder / (".previous-" + uuid.uuid4().hex)
    backup.mkdir()
    write_json(marker, {"backup": backup.name, "names": changed})
    journal = descriptor(marker)
    moved, placed = [], []
    try:
        for name in changed:
            target = folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if name in previous:
                dest = backup / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                _empty_slot(dest)
                target.rename(dest)
                moved.append(name)
                registered(backup, name, previous[name])
            _empty_slot(target)
            if incoming[name]["status"] == "present":
                (out / name).rename(target)
                placed.append(name)
                registered(folder, name, incoming[name])
        registered(folder, marker.name, journal)
    except BaseException:
        # If rollback itself cannot be completed safely the journal must remain.
        for name in reversed(placed):
            registered(folder, name, incoming[name])
            _empty_slot(out / name)
            (folder / name).rename(out / name)
        for name in reversed(moved):
            _empty_slot(folder / name)
            (backup / name).rename(folder / name)
        _clear_backup(backup, moved, previous)
        registered(folder, marker.name, journal)
        marker.unlink()
        raise
    # Do not signal a stable checkpoint before retiring its previous receipt.
    try:
        _clear_backup(backup, moved, previous)
    except (Error, OSError) as err:
        print(f"{utc()} WARNING retained backup {backup}: {err}", file=sys.stderr)
    registered(folder, marker.name, journal)
    marker.unlink()
    run.receipt = incoming[RECEIPT]


def advance(folder, run, stage, cfg, monitor, override=None, source_json=None):
    review = run["run_type"] == "review"
    prior = run["files"].copy()
    pos = STAGES.index(stage)
    if review:
        if run["revision"]:
            run["history"].append(sha(folder / RECEIPT))
        run["revision"] += 1
    if pos <= 3:
        run["summary"] = None
    if pos <= 1:
        run["second_pass"] = None
    definitions = rules()
    if review:
        run["definitions"] = definitions
    with TemporaryDirectory(dir=folder if review else folder.parent, prefix=".pending-") as name:
        out = Path(name)
        if stage == "prepare":
            prepare(locate(folder, run, override), out, run, monitor)
        ctx = dict(
            run_id=run["run_id"],
            length_mode=run["length_mode"],
            schema_version="1",
            rules_sha256=definitions[stage],
            inputs=dependencies(run, stage),
            version=contract()[stage]["version"],
            environment=versions(),
            plan={k: cfg[k] for k in RESOURCE_KEYS},
            config_source=cfg["config_source"],
        )
        n, count = run["unit_count"], run["record_count"]
        if stage in ("encode", "predict"):
            require(n > 0, "Model stage not applicable", 12)
            ctx["assets"] = [
                a for a in asset_rows() if ("ntv3/" in a["path"]) == (stage == "encode")
            ]
        if stage == "encode":
            path = locate(folder, run, override)
            ctx.update(
                actual_path=str(path),
                input_sha256=run["input_sha256"],
                prepare_sha256=run["prepare_sha256"],
                map_sha256=run["prepare"]["map_sha256"],
            )
            encode_ntv3.save_features(out, iter_units(path, folder, run), n, cfg, ctx, monitor)
            require(run["second_pass"], "Encoder stopped before EOF")
            predict_rf.validate_features(out, n)
        elif stage == "predict":
            predict_rf.save_prediction(folder, out, n, cfg, ctx, monitor)
            # Validation uses the live upstream index, never an extra delivered copy.
            idx = out / INDEX
            idx.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(folder / INDEX, idx)
            predict_rf.check_prediction(out, n)
            idx.unlink()
        elif stage == "aggregate":
            monitor.begin("aggregate", count)
            export = review or "record-results" in run["exports"]
            with (out / JSONL).open("xb") if export else nullcontext() as dst:
                for _ in record_stream(folder, run, monitor, dst):
                    pass
            monitor.emit()
        elif stage == "write":
            detail = source_json or folder / JSONL
            if review or source_json or run["files"][JSONL]["status"] == "present":
                replay = partial(trusted_records, folder, run, detail)
                kind = "jsonl"
            else:
                replay = partial(record_stream, folder, run)
                kind = "stream"
            run["write_input"] = {"type": kind, "sha256": run["summary"]["records_sha256"]}
            writer.publish_csv(out, replay(), replay, count, run["length_mode"], monitor)
        for later in STAGES[pos + 1 :]:
            old = run["stages"][later]["status"]
            status = "invalidated" if old in DONE + ("invalidated",) else "pending"
            if n == 0 and later in ("encode", "predict"):
                status = "not_applicable"
            run["stages"][later] = {"status": status}
            for item in FILES[later]:
                run["files"][item] = {"status": status}
        if stage != "write":
            run.pop("write_input", None)
        for item in FILES[stage]:
            if (out / item).exists():
                run["files"][item] = descriptor(out / item)
            else:
                require(item in (FRAG, JSONL), f"Stage did not write {item}")
                status = (
                    "not_applicable"
                    if item == FRAG and run["length_mode"] == "direct"
                    else "not_requested"
                )
                run["files"][item] = {"status": status}
        run["stages"][stage] = dict(
            status="completed",
            producer_id=run["run_id"],
            version=ctx["version"],
            implementation="p0.2",
            plan=ctx["plan"],
            config_source=ctx["config_source"],
            rules_sha256=definitions[stage],
            inputs=ctx["inputs"],
            completed_at=utc(),
            metrics=monitor.metrics(),
        )
        run["flow_status"] = "COMPLETE" if stage == "write" else "INCOMPLETE"
        run["metrics"] = monitor.metrics()
        run["elapsed_s"] = run["prior_elapsed_s"] + run["metrics"]["elapsed_s"]
        commit(folder, out, run, prior)


def named_id(source, mode, suffix):
    stem = Path(source).name
    if stem.lower().endswith(".gz"):
        stem = stem[:-3]
    if Path(stem).suffix.lower() in {".fa", ".fasta", ".fna", ".fq", ".fastq"}:
        stem = Path(stem).stem
    safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in stem)
    prefix = safe.encode("utf-8")[:120].decode("utf-8", "ignore").strip("-_.")
    return f"{prefix or 'input'}_{mode}_{suffix}"


def allocate(root, mode, review, source=None):
    root = root.resolve()
    require(
        not any((p / RECEIPT).exists() for p in (root, *root.parents)),
        "Output root cannot be within an existing run",
        12,
    )
    parent = root / ("review" if review else ".work")
    require(not parent.is_symlink(), "Working directory cannot be a link", 12)
    parent.mkdir(parents=True, exist_ok=True)
    tag = ("S" if review else "") + mode[0].upper()
    for _ in range(3):
        name = utc("%Y%m%dT%H%M%SZ") + f"-{tag}-{uuid.uuid4()}"
        if source is not None:
            name = named_id(source, mode, name)
        target = root / name if source is not None else root / "results" / name
        if os.path.lexists(target):
            continue
        try:
            (parent / name).mkdir()
            return parent / name
        except FileExistsError:
            continue
    raise Error(12, "Run identifier collision")


def new_run(folder, opts, cfg, mode, review):
    return RunState(
        schema_version="1",
        run_id=folder.name,
        length_mode=mode,
        revision=0 if review else 1,
        operation="step" if review else ("recompute" if opts.source else "run"),
        source_run_id=None,
        run_type="review" if review else "formal",
        history=[],
        actual_path=str(Path(opts.input).resolve()) if opts.input else None,
        exports=opts.export,
        definitions=rules(),
        plan={k: cfg[k] for k in RESOURCE_KEYS},
        environment=versions(),
        flow_status="INCOMPLETE",
        created_at=utc(),
        prior_elapsed_s=0,
        elapsed_s=0,
        files={k: {"status": "pending"} for k in MANAGED},
        summary=None,
        stages={k: {"status": "pending"} for k in STAGES},
        unit_count=None,
    )


def checkpoint(folder, run):
    with TemporaryDirectory(dir=folder) as tmp:
        commit(folder, Path(tmp), run, run["files"])


def report(folder, run, **extra):
    if run.get("summary"):
        counts = run["summary"]["records"]
        if counts["failed"] or counts["incomplete"] or run["unit_count"] == 0:
            print(
                f"{utc()} WARNING units={run['unit_count']} records={compact(counts)}",
                file=sys.stderr,
            )
    return dict(
        directory=str(folder),
        run_id=run["run_id"],
        revision=run["revision"],
        record_count=run["record_count"],
        unit_count=run["unit_count"],
        map_count=run["map_count"],
        flow_status=run["flow_status"],
        mode=run["length_mode"],
        summary=run.get("summary"),
        files=1 + sum(f["status"] == "present" for f in run["files"].values()),
        **extra,
    )


def resume_plan(run, cfg):
    require(run["definitions"] == rules(), "Definitions changed, recompute", 12)
    require(all(k in run["plan"] for k in RESOURCE_KEYS), "Missing resource plan", 21)
    require(all(run["plan"][k] == cfg[k] for k in RESOURCE_KEYS), "Plan conflict", 12)
    require("environment" in run and "elapsed_s" in run, "Missing restart evidence", 21)
    require(
        isinstance(run["elapsed_s"], (int, float)) and run["elapsed_s"] >= 0, "Invalid elapsed time"
    )
    require(run["environment"] == versions(), "Runtime changed, recompute", 12)


def require_detail(run):
    item = run["files"][JSONL]
    require(item.get("status"), "Missing JSONL registration", 21)
    if completed(run, "aggregate") and run["run_type"] == "review":
        require(item["status"] == "present", "Missing practice JSONL registration", 21)
    require(item["status"] == "present", "No exported detail, start at aggregate", 12)
    summary = run.get("summary") or {}
    require(
        item.get("sha256")
        and summary.get("records_sha256")
        and all(k in summary for k in ("records", "failed_units", "successful_units")),
        "Missing JSONL evidence",
        21,
    )
    require(item["sha256"] == run["summary"]["records_sha256"], "Untrusted detail")


def reused_stage(parent, name):
    state = parent["stages"][name].copy()
    if state["status"] in DONE:
        state.update(status="reused", source_run_id=parent["run_id"])
    return state


def resume_detail(run, locks, monitor):
    """Bind a write-only restart to the original export before validating any prefix."""
    aggregate_state = run["stages"]["aggregate"]
    reused = aggregate_state["status"] == "reused"
    start = run.get("from_stage")
    # Older receipts have no explicit start. Only write reuses aggregate.
    write_kind = (run.get("write_input") or {}).get("type")
    external = write_kind == "jsonl" and run["files"][JSONL]["status"] != "present"
    if not (
        reused
        or start == "write"
        or "detail_origin" in run
        or "source_run_id" in aggregate_state
        or external
    ):
        return None
    require("exports" in run, "Missing export plan", 21)
    require(
        run["operation"] == "recompute"
        and start in (None, "write")
        and reused
        and run["files"][JSONL]["status"] == "not_requested"
        and run.get("exports") == [],
        "Conflicting write-only plan",
    )
    location = run.get("detail_origin")
    require(
        isinstance(location, str)
        and location
        and run.get("source_run_id")
        and run.get("source_receipt_sha256")
        and aggregate_state.get("source_run_id")
        and run.get("summary"),
        "Missing write-only source evidence",
        21,
    )
    origin = Path(location)
    require(
        "\x00" not in location and origin.is_absolute() and not origin.is_symlink(),
        "Invalid detail origin",
    )
    require(origin.exists(), "Missing original source directory", 21)
    require(origin.is_dir() and origin.resolve() == origin, "Invalid source directory")
    try:
        locks.enter_context(lock(origin, False))
    except FileNotFoundError as exc:
        raise Error(21, "Missing original source directory") from exc

    parent = load_run(origin)
    require(parent.get("flow_status"), "Missing source state", 21)
    require(
        parent["run_type"] == "formal"
        and parent["flow_status"] == "COMPLETE"
        and completed(parent, "write"),
        "Require completed formal source",
        12,
    )
    require_detail(parent)
    require(
        parent.receipt["sha256"] == run["source_receipt_sha256"]
        and parent["run_id"] == run["source_run_id"] != run["run_id"],
        "Write-only source changed",
    )
    for key in (
        "length_mode",
        "input_sha256",
        "prepare_sha256",
        "record_count",
        "map_count",
        "unit_count",
        "summary",
    ):
        require(key in parent and key in run, f"Missing source context: {key}", 21)
        require(parent[key] == run[key], f"Source context changed: {key}")
    for stage in STAGES[:-1]:
        require(run["stages"][stage] == reused_stage(parent, stage), f"Reused {stage} changed")
        for name in FILES[stage]:
            if name not in (FRAG, JSONL):
                require(run["files"][name] == parent["files"][name], f"Wrong copy: {name}")
    if completed(run, "write"):
        require(run.get("write_input"), "Missing write input", 21)
        require(run["write_input"].get("type") == "jsonl", "Unexpected write input")
    detail = origin / JSONL
    check(origin, parent, "aggregate", monitor, source_json=detail)
    return detail


def reuse(source, parent, folder, run, start, monitor, override):
    pos = STAGES.index(start)
    require(
        parent["flow_status"] == "COMPLETE" and parent["run_type"] == "formal",
        "Require completed formal source",
        12,
    )
    if start == "write":
        require_detail(parent)
    if pos:
        check(source, parent, STAGES[pos - 1], monitor)
    run.update(
        source_run_id=parent["run_id"],
        source_receipt_sha256=parent.receipt["sha256"],
        from_stage=start,
        input_sha256=parent["input_sha256"],
        input_info=parent["input_info"],
        actual_path=parent["actual_path"],
    )
    if pos < 2 or override:
        run["actual_path"] = str(locate(source, parent, override, True))
    if pos:
        for key in ("prepare", "prepare_sha256", "record_count", "map_count", "unit_count"):
            run[key] = parent[key]
    if pos > 1:
        run["second_pass"] = parent["second_pass"]
    if pos > 3:
        run["summary"] = parent["summary"]
    names = []
    for stage in STAGES[:pos]:
        run["stages"][stage] = reused_stage(parent, stage)
        for name in FILES[stage]:
            if name in (FRAG, JSONL):
                status = (
                    "not_applicable"
                    if name == FRAG and run["length_mode"] == "direct"
                    else "not_requested"
                )
                run["files"][name] = {"status": status}
            else:
                run["files"][name] = parent["files"][name]
                if run["files"][name]["status"] == "present":
                    names.append(name)
    size = sum(run["files"][name]["size"] for name in names)
    estimate = size + parent["unit_count"] * 16000 + parent["record_count"] * 8192 + 1048576
    space(folder, estimate)
    run.update(copy_bytes=size, estimated_bytes=estimate, reused_files=names)
    monitor.begin("copy", size)
    count = 0
    for name in names:
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / name, folder / name)
        registered(folder, name, run["files"][name])
        count += run["files"][name]["size"]
        monitor.tick(count, name)
    if start == "write":
        run["detail_origin"] = str(source)
        return source / JSONL
    return None


def record_failure(folder, exc, monitor):
    code = error_code(exc)
    print(f"{utc()} ERROR work={folder} code={code} {exc}", file=sys.stderr)
    try:
        with TemporaryDirectory(dir=folder) as tmp:
            path = Path(tmp) / "failure.json"
            write_json(
                path,
                dict(
                    timestamp=utc(),
                    stage=monitor.phase,
                    code=code,
                    status="failed",
                    cause=str(exc),
                    metrics=monitor.metrics(),
                ),
            )
            path.replace(folder / "failure.json")
    except Exception:
        print("WARNING cannot write failure report", file=sys.stderr)


def finish(folder, run, cfg, monitor, override, detail):
    for stage in STAGES:
        if completed(run, stage) or run["stages"][stage]["status"] == "not_applicable":
            continue
        advance(folder, run, stage, cfg, monitor, override if stage == "encode" else None, detail)
    check(folder, run, "write", monitor, source_json=detail)
    require(
        not any(
            p.is_file() and str(p.relative_to(folder)) not in (*MANAGED, RECEIPT, "failure.json")
            for p in folder.rglob("*")
        ),
        "Unexpected working artifacts, isolate before publication",
    )
    root = folder.parent.parent
    parent = root if run.get("layout") == "named" else root / "results"
    target = parent / run["run_id"]
    target.parent.mkdir(parents=True, exist_ok=True)
    require(not os.path.lexists(target), "Formal result exists", 12)
    (folder / "failure.json").unlink(missing_ok=True)
    folder.rename(target)
    return report(target, run)


def handle_review(folder, run, opts, cfg, monitor):
    require(run["run_type"] == "review", "Only practice directories allow step", 12)
    stage = opts.step
    if stage in ("encode", "predict"):
        require(run.get("unit_count"), "No computable units for this stage", 12)
    require(
        completed(run, stage) == opts.replace,
        "Pass --replace only for an already committed stage",
        12,
    )
    if stage == "prepare":
        locate(folder, run, opts.input, True)
        run["exports"] = opts.export
    else:
        if stage == "write":
            require_detail(run)
        check(folder, run, STAGES[STAGES.index(stage) - 1], monitor)
    run["prior_elapsed_s"] = run["elapsed_s"]
    advance(folder, run, stage, cfg, monitor, opts.input)
    return report(folder, run)


def dispatch(opts, cfg, monitor):
    action = opts.action
    review = action == "step"
    if review and opts.step == "read":
        return reader.inspect_input(opts.input, opts.row_index, monitor)
    with ExitStack() as locks:
        source = None
        mode = opts.mode
        if opts.source:
            source = Path(opts.source).resolve()
            require(source.is_dir(), "Source not found", 21)
            locks.enter_context(lock(source, review or action == "resume"))
            old = load_run(source)
            mode = old["length_mode"]
        if "fragments" in opts.export:
            require(mode == "weighted", "Fragments require weighted", 2)
        if action == "verify":
            return verify(source, old, opts, monitor)
        if review and source:
            return handle_review(source, old, opts, cfg, monitor)
        if action == "resume":
            folder, run = source, old
            require(
                folder.parent.name == ".work"
                and run["run_type"] == "formal"
                and folder.name == run["run_id"],
                "Resume requires the original .work run",
                12,
            )
            if not opts.config:
                cfg.update(run["plan"])
                cfg["config_source"]["resources"] = "resume.plan"
            elif "device" not in cfg["config_source"].get("keys", []) and "device" in run["plan"]:
                cfg["device"] = run["plan"]["device"]
            resume_plan(run, cfg)
            monitor.prior = run["elapsed_s"]
            detail = resume_detail(run, locks, monitor)
            last = next((s for s in reversed(STAGES) if completed(run, s)), None)
            if last:
                check(folder, run, last, monitor, source_json=detail)
            if opts.input:
                reader.source_info(Path(opts.input))
            original = run.get("input_sha256")
            evidence = run.get("input_info") or {}
            require(
                isinstance(original, str)
                and len(original) == 64
                and "size" in evidence
                and "mtime_ns" in evidence
                and evidence.get("sha256"),
                "No trustworthy input identity. Start a new run.",
                21,
            )
            require(evidence["sha256"] == original, "Inconsistent input identity")
            if (
                opts.input
                or not completed(run, "encode")
                and (run["unit_count"] != 0 or not completed(run, "aggregate"))
            ):
                run["actual_path"] = str(locate(folder, run, opts.input, True))
            run["prior_elapsed_s"] = run["elapsed_s"]
            run["resumed_at"] = utc()
        else:
            if source:
                require(old["run_type"] == "formal", "Recompute requires a formal source", 12)
                if old["unit_count"] == 0:
                    require(
                        opts.from_stage not in ("encode", "predict"), "Stage not applicable", 12
                    )
            named = action == "predict"
            base = cfg["run_root"]
            if named and "run_root" not in cfg["config_source"].get("keys", ()):
                base = "outputs"
            root = Path(opts.out_dir) if opts.out_dir else path_for(base)
            folder = allocate(root, mode, review, opts.input if named else None)
            locks.enter_context(lock(folder, True))
            run = new_run(folder, opts, cfg, mode, review)
            if named:
                run["layout"] = "named"
            detail = None
            if review:
                try:
                    advance(folder, run, "prepare", cfg, monitor, opts.input)
                    return report(folder, run)
                except Exception as exc:
                    record_failure(folder, exc, monitor)
                    raise
            try:
                if source:
                    detail = reuse(source, old, folder, run, opts.from_stage, monitor, opts.input)
                checkpoint(folder, run)
            except Exception as exc:
                record_failure(folder, exc, monitor)
                raise
        try:
            return finish(
                folder, run, cfg, monitor, opts.input if action == "resume" else None, detail
            )
        except Exception as exc:
            record_failure(folder, exc, monitor)
            if action == "predict" and run.get("input_sha256") and not (folder / ".committing").exists():
                command = shlex.join(["python", "scripts/cli.py", "resume", "--source", str(folder)])
                print(f"排除故障并保留原计划后可尝试恢复：{command}", file=sys.stderr)
            raise
