"""One canonical representation for export and independent re-reading."""
from fractions import Fraction
from math import isfinite

from .rules import CUTOFF, THRESHOLDS

# The frozen thresholds denote decimal values. Stored scores denote binary values.
_EXACT_THRESHOLDS = {key: Fraction(str(t)) for key, t in THRESHOLDS.items()}

COLUMNS = (
    "row_index record_id length_mode header length_bp status fragment_count "
    "scored_length_ratio stage1_weighted gate_pass result predicted_label_count"
).split() + list(THRESHOLDS) + (
    "reason failed_unit_ids candidate_labels incomplete_fragment_labels fragment_support_reason"
).split()


def render(row, mode, scores):
    fields = dict.fromkeys(COLUMNS, "NA")
    title = row["header"]
    tokens = title.split(maxsplit=1)
    length = row["length_bp"]
    fields.update(row_index=row["row_index"], record_id=tokens[0] if tokens else "",
                  header=title, length_mode=mode, length_bp="NA" if length is None else length,
                  reason=row["reason"], failed_unit_ids="")
    if mode == "weighted":
        fields.update(fragment_count=len(row["parts"]), fragment_support_reason="")
    if row["reason"]:
        fields["status"] = "unscoreable" if row["reason"] == "all_n_sequence" else "skipped"
    else:
        classify(fields, row, scores)
    return {k: str(v) for k, v in fields.items()}


def labels(values, *, exact=False):
    thresholds = _EXACT_THRESHOLDS if exact else THRESHOLDS
    scores = values if exact else map(float, values)
    return [name for (name, threshold), value in zip(thresholds.items(), scores, strict=True)
            if value >= threshold]


def decision(fields, passed, calls):
    fields.update(status="predicted", gate_pass=int(passed),
                  predicted_label_count=len(calls), result=";".join(calls) or "Inc Unclassified")


def number(x):
    return str(int(x)) if x in (0, 1) else repr(float(x))


def classify(fields, row, scores):
    weighted = fields["length_mode"] == "weighted"
    exact = weighted and len(row["parts"]) > 1
    scalar = Fraction if exact else float
    totals = dict.fromkeys(THRESHOLDS, scalar(0))
    failed = []
    missing = False
    support = set()
    primary = scalar(0)
    measured = good = 0
    length = row["length_bp"]
    for seqno, (left, right, index) in enumerate(row["parts"], 1):
        if index is None:
            missing = True
            continue
        first, *second = map(float, scores[index])
        gated = first >= CUTOFF
        if not isfinite(first) or (gated and not all(map(isfinite, second))):
            failed.append(f"R{row['row_index']:06d}_S{seqno:03d}")
            continue
        good += 1
        width = right - left + 1
        # Keep the exact ratio and binary score through the full-record comparisons.
        weight = scalar(width) / length
        primary += scalar(first) * weight
        if gated:
            measured += width
            support.update(labels(second))
            for key, value in zip(THRESHOLDS, second, strict=True):
                totals[key] += scalar(value) * weight

    if failed or missing:
        fields.update(status="incomplete" if good else "failed",
                      reason="calculation_failed" if failed else "all_n_fragment",
                      failed_unit_ids=";".join(failed))
        if weighted and good:
            fields.update(fragment_support_reason="full_length_incomplete",
                          incomplete_fragment_labels=";".join(k for k in totals if k in support))
        return

    passed = primary >= CUTOFF
    calls = labels(totals.values(), exact=exact) if passed else []
    decision(fields, passed, calls)
    if not fields["record_id"]:
        fields["reason"] = "missing_header"
    if weighted:
        fields.update(stage1_weighted=number(primary), scored_length_ratio=number(measured/length),
                      incomplete_fragment_labels="", candidate_labels="")
        if passed:
            fields.update({key: number(score) for key, score in totals.items()})
        candidates = [k for k in totals if k in support and k not in calls]
        if candidates:
            fields.update(candidate_labels=";".join(candidates),
                          fragment_support_reason="below_full_length_label_threshold" if passed
                          else "full_length_gate_rejected")
