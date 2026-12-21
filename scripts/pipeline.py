"""Stream records to units and back. Run state and publication live in mode_control."""

import csv
import hashlib
from collections import Counter
from contextlib import nullcontext
from itertools import groupby
from pathlib import Path

import numpy as np

import predict_rf
import read_sequences as reader
import write_csv as writer
from common import (
    FRAG, INDEX, INDEX_FIELDS, MAP, MAP_FIELDS, compact, digest, require,
    rules, sha, signature, table, thresholds,
)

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
