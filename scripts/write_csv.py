"""One record per row. Validate against the original objects, never against edited text."""

import csv
import math

from common import CSV, contract, require, strict_json

NA = "NA"
HEADER = contract()["write"]["columns"]
LABELS = HEADER[12:33]
FIELDS = HEADER[:12] + ["weighted_scores"] + HEADER[33:]


def number(value):
    if value is None:
        return NA
    x = float(value)
    require(math.isfinite(x), "Expected a finite value or null")
    if x == 0:
        return "0"
    return repr(x).removesuffix(".0")


def _list(values, labels=True):
    if values is None:
        return NA
    require(isinstance(values, list) and len(set(values)) == len(values), "Invalid list")
    if labels:
        require([x for x in LABELS if x in values] == values, "Invalid label order")
    return ";".join(values)


def validate_record(r, index, mode):
    require(
        set(r) == set(FIELDS) and r["row_index"] == index and r["length_mode"] == mode,
        "Record fields, order or mode",
    )
    status = r["status"]
    require(status in ("predicted", "skipped", "unscoreable", "incomplete", "failed"), "Bad status")
    length = r["length_bp"]
    require(
        (length is None and status == "skipped") or (type(length) is int and length >= 0),
        "Bad length",
    )
    require(isinstance(r["record_id"], str) and isinstance(r["header"], str), "Original text")
    require(isinstance(r["reason"], str) and ";" not in r["reason"], "Expected one reason")
    require(isinstance(r["failed_unit_ids"], list), "Failure list")
    fields = (r["gate_pass"], r["result"], r["predicted_label_count"])
    if status == "predicted":
        gate, result, count = fields
        require(gate in (0, 1) and type(count) is int and type(result) is str, "Invalid decision")
        hits = [] if result == "Inc Unclassified" else result.split(";")
        require(count == len(hits) and (not hits or gate == 1), "Formal label count")
        _list(hits)
    else:
        require(fields == (None, None, None), "No final decision expected")
    scores = r["weighted_scores"]
    if mode == "weighted" and status == "predicted" and r["gate_pass"]:
        require(
            isinstance(scores, list)
            and len(scores) == 21
            and all(isinstance(v, (int, float)) and 0 <= v <= 1 + 1e-12 for v in scores),
            "Weighted score width/range",
        )
    else:
        require(scores is None, "Unexpected scores")
    cand, partial, support = (r[k] for k in HEADER[-3:])
    if mode == "direct":
        require(all(r[k] is None for k in HEADER[6:9] + HEADER[-3:]), "Direct has weighted values")
    else:
        require(type(r["fragment_count"]) is int and r["fragment_count"] >= 0, "Fragment count")
        if status == "predicted":
            require(isinstance(cand, list) and partial == [], "Complete evidence")
            reason = (
                (
                    "below_full_length_label_threshold"
                    if r["gate_pass"]
                    else "full_length_gate_rejected"
                )
                if cand
                else ""
            )
            require(support == reason and not set(cand).intersection(hits), "Candidate evidence")
            require(
                all(type(r[k]) in (int, float) and 0 <= r[k] <= 1 + 1e-12 for k in HEADER[7:9]),
                "Weighted summaries",
            )
        elif status == "incomplete":
            require(cand is None and support == "full_length_incomplete", "Partial evidence")
        else:
            require(
                cand is None and partial is None and support == "", "Unexpected fragment support"
            )


def format_row(row):
    first = []
    for name in HEADER[:12]:
        value = row[name]
        if name in HEADER[7:9]:
            first.append(number(value))
        else:
            first.append(NA if value is None else str(value))
    scores = row["weighted_scores"] if row["weighted_scores"] is not None else [None] * 21
    reason = row["fragment_support_reason"]
    return (
        first
        + [number(v) for v in scores]
        + [
            row["reason"],
            _list(row["failed_unit_ids"], False),
            _list(row["candidate_labels"]),
            _list(row["incomplete_fragment_labels"]),
            NA if reason is None else reason,
        ]
    )


def records_from_json(path):
    with path.open(encoding="utf8") as fh:
        for line in fh:
            try:
                yield strict_json(line)
            except ValueError as exc:
                from common import Error

                raise Error(20, "Invalid JSONL") from exc


def validate_rows(path, expected, count, mode):
    """Reparse all rows, checking both canonical spelling and decoded binary64 values."""
    with path.open("rb") as raw:
        require(raw.read(3) == b"\xef\xbb\xbf", "BOM missing")
    with path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh, strict=True)
        require(next(reader, None) == HEADER and len(HEADER) == 38, "CSV header")
        i = 0
        for obj in expected:
            validate_record(obj, i, mode)
            cells = next(reader, None)
            require(cells == format_row(obj), f"CSV round trip row {i}")
            nums = [obj["scored_length_ratio"], obj["stage1_weighted"]] + (
                obj["weighted_scores"] or [None] * 21
            )
            for token, value in zip(cells[7:9] + cells[12:33], nums, strict=True):
                require(
                    token == NA if value is None else float(token) == value,
                    "Numeric precision loss",
                )
            i += 1
        require(i == count and next(reader, None) is None, "Row count")


def publish_csv(out, records, replay, count, mode, monitor):
    monitor.begin("write", count)
    written = 0
    with (out / CSV).open("x", encoding="utf-8-sig", newline="") as dst:
        writer = csv.writer(dst, lineterminator="\n")
        writer.writerow(HEADER)
        for obj in records:
            validate_record(obj, written, mode)
            writer.writerow(format_row(obj))
            written += 1
            monitor.tick(written)
    require(written == count, "Incomplete record stream")
    validate_rows(out / CSV, replay(), count, mode)
    monitor.emit()
