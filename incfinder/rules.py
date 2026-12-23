"""Frozen decisions shared by planning, rendering and verification."""
from .reader import records

LIMIT = 10_000
MINIMUM = 200
CUTOFF = 0.5
THRESHOLDS = {
    "Inc18": .39, "IncC": .25, "IncFIA": .31, "IncFIB": .43, "IncFIC": .21,
    "IncFII": .33, "IncHI1": .24, "IncHI2": .27, "IncI": .21, "IncK": .20,
    "IncL": .17, "IncN": .21, "IncP": .22, "IncQ": .17, "IncR": .18,
    "IncU": .17, "IncX1": .15, "IncX3": .15, "IncX_other": .19,
    "IncY": .18, "Inc_other": .24,
}
STATES = ("predicted", "skipped", "unscoreable", "incomplete", "failed")


def intervals(size):
    """Return inclusive coordinates, splitting the penultimate block for a short tail."""
    blocks, tail = divmod(size, LIMIT)
    rebalance = 0 < tail < MINIMUM and blocks > 0
    stop = (blocks - int(rebalance)) * LIMIT
    for left in range(0, stop, LIMIT):
        yield left + 1, left + LIMIT
    if rebalance:
        yield stop + 1, stop + LIMIT // 2
        stop += LIMIT // 2
    if stop < size:
        yield stop + 1, size


def exclusion(seq, mode):
    if not seq:
        return "empty_sequence"
    if seq.translate(None, b"ACGTN"):
        return "invalid_character"
    if seq.count(b"N") == len(seq):
        return "all_n_sequence"
    if len(seq) < MINIMUM:
        return "below_minimum_length"
    if mode == "direct" and len(seq) > LIMIT:
        return "above_maximum_length"
    return ""


def planned(path, mode):
    feature = 0
    for number, (title, seq) in enumerate(records(path)):
        why = exclusion(seq, mode)
        length = len(seq)
        if why == "invalid_character" and not seq.isascii():
            # Keep the reference character count when readable. Bytes alone do not give a length.
            try:
                length = len(seq.decode("utf-8"))
            except UnicodeDecodeError:
                length = None
        parts = []
        if not why:
            for start, end in intervals(len(seq)):
                valid = seq.count(b"N", start - 1, end) != end - start + 1
                parts.append([start, end, feature if valid else None])
                feature += int(valid)
        row = dict(row_index=number, header=title, length_bp=length,
                   reason=why, parts=parts)
        yield row, seq
