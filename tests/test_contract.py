"""Public, deterministic contract tests. None of the fixtures requires model weights."""

import csv
import gzip
import json
import shutil
from pathlib import Path

import common as c
import model_registry as registry
import encode_ntv3 as nt
import pipeline
import numpy as np
import predict_rf as rf
import pytest
import read_sequences as reader
import write_csv as out

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    "raw,reason",
    [
        (b"", "empty_file"),
        (b"ACT\n", "missing_initial_header"),
        (b"@x\nA\n", "missing_plus"),
        (b"@x\nA\n@b\n", "missing_plus"),
        (b"@x\nAAA\n+\n!!\n", "quality_length_mismatch"),
        (b"@x\nAAA\n+\n!!!!", "quality_length_mismatch"),
        (b"@x\nAAA\n+\n!!!\ntail\n", "quality_length_mismatch"),
        (gzip.compress(b">r\nACGT\n")[:-6], "gzip_corrupt"),
    ],
)
def test_damaged_input(tmp_path, raw, reason):
    f = tmp_path / "input"
    f.write_bytes(raw)
    with pytest.raises(c.Error, match=reason) as err:
        list(reader.iter_records(f))
    assert err.value.code == 10


@pytest.mark.parametrize("zipped", [True, False])
@pytest.mark.parametrize("fmt", ["fastq", "fasta"])
def test_q0_wrapped(tmp_path, zipped, fmt):
    raw = (ROOT / "examples" / ("Q0." + fmt)).read_bytes()
    f = tmp_path / "raw"
    f.write_bytes(gzip.compress(raw) if zipped else raw)
    info = {}
    records = list(reader.iter_records(f, info))
    assert info["sha256"] == c.sha(f) and info["gzip"] is zipped
    assert len(records) == 2 and records[0].header == "q one"
    assert [r.record_id for r in records] == ["q", "q"]
    assert [r.sequence for r in records] == [
        r.sequence for r in reader.iter_records(ROOT / "examples/Q0.fasta")
    ]


def test_input_independence_and_reason(tmp_path):
    f = tmp_path / "records"
    f.write_text(
        ">a  test\t2\n"
        + "a" * 200
        + "\n>a\n"
        + "A" * 200
        + "\n>b\n"
        + "a" * 200
        + "\n>b\n"
        + "g" * 200
        + "\n>\n>\nn\n>\n-\n>\n"
        + "acgt" * 60
        + "\n>NA\nNAC\n"
    )
    records = reader.iter_records(f)
    assert iter(records) is records
    rows = [next(pipeline.plan_rows(r, "direct"))[0] for r in records]
    assert rows[0][2] == "a  test\t2"
    assert rows[0][4] == rows[1][4] == rows[2][4] == c.digest(b"A" * 200)
    assert len({r[5] for r in rows[:4]}) == 4 and rows[3][4] != rows[2][4]
    assert [r[-1] for r in rows[4:]] == [
        "empty_sequence",
        "all_n_sequence",
        "invalid_character",
        "missing_header",
        "below_minimum_length",
    ]
    assert rows[4][3] == 0 and rows[7][-2] == "ready" and rows[8][1] == "NA"


@pytest.mark.parametrize(
    "size,lengths",
    [
        (200, [200]),
        (10000, [10000]),
        (10001, [5000, 5001]),
        (10199, [5000, 5199]),
        (10200, [10000, 200]),
        (20000, [10000, 10000]),
        (20001, [10000, 5000, 5001]),
        (20199, [10000, 5000, 5199]),
    ],
)
def test_partition(size, lengths):
    parts = list(pipeline.segments(size))
    assert [b - a + 1 for a, b in parts] == lengths
    assert parts[0][0] == 1 and parts[-1][1] == size


def test_reordered_windows():
    window = [
        (i, str(i), "A" * k, c.digest(b"A" * k))
        for i, k in enumerate((200, 10000, 10000, 200, 200))
    ]
    batches = list(nt.iter_batches(sorted(window, key=lambda x: len(x[2])), 4, 10112))
    assert [[r[0] for r in b] for b in batches] == [[0, 3, 4], [1], [2]]
    print("scattered 0,3,4 then 1,2")
    result = [(b, np.array([[unit[0]] * 1536 for unit in b], dtype="f4")) for b in batches]
    dest = np.zeros((5, 1536), "f4")
    import hashlib
    import io

    text = io.StringIO()

    def apply(batch):
        nt.scatter_window(window, batch, dest, csv.writer(text), 0, hashlib.sha256())

    apply(result)
    assert list(dest[:, 0]) == list(range(5))
    assert [int(s[0]) for s in text.getvalue().splitlines()] == list(range(5))
    for bad in (
        result[:1],
        result + result[:1],
        [(window, np.full((5, 1536), np.nan, dtype="f4"))],
    ):
        with pytest.raises(c.Error):
            apply(bad)
    assert all(len(b) == 1 for b in nt.iter_batches(window, 8, 10112, lambda: 1))


def test_asset_guard(tmp_path, monkeypatch):
    assert len(c.asset_rows()) == 14
    with pytest.raises(c.Error) as setup:
        nt.verify_encoder({"nt_dir": str(tmp_path), "vendor_dir": str(tmp_path)})
    assert setup.value.code == 11
    with pytest.raises(c.Error):
        registry.verified_assets({"rf_dir": str(tmp_path)}, "predict")
    shutil.copytree(c.CFG, tmp_path / "config")
    monkeypatch.setattr(c, "CFG", tmp_path / "config")
    p = c.CFG / "thresholds.tsv"
    p.write_bytes(p.read_bytes()[:-1] + b"!")
    with pytest.raises(c.Error):
        c.thresholds()
    cfg = c.contract()
    cols = cfg["predict"]["labels"]
    cols[1], cols[0] = cols[0], cols[1]
    (c.CFG / "contract.json").write_text(json.dumps(cfg))
    with pytest.raises(c.Error):
        c.contract()
    (c.CFG / "assets.json").write_bytes(b"{}")
    with pytest.raises(c.Error):
        c.asset_rows()


def observations(passes, positive=(), failures=()):
    size = len(passes)
    first = np.array(passes, dtype="f4")
    second = np.zeros((size, 21), dtype="f4")
    second[first < 0.5] = np.nan
    for idx, k in positive:
        second[idx, k] = 1
    mask = np.zeros(size, bool)
    mask[list(failures)] = True
    second[mask] = np.nan
    return rf.decide(first, second, c.thresholds(), mask)


def test_decisions_and_missing():
    a = observations([0.25, 0.5, 0.75, np.nan, 0.875], [(4, 0)], (2, 3))
    assert a["internal_status"].tolist() == [
        "Unclassified",
        "Inc_no_call",
        "failed",
        "failed",
        "Inc_called",
    ]
    assert a["gate"][:3].tolist() == [0, 1, 1] and np.isnan(a["gate"][3])
    assert np.isnan(a["labels"][2:4]).all() and not a["labels"][:2].any()
    assert list(a) == list(rf.ARRAYS)
    for k, arr in a.items():
        assert (arr.shape, arr.dtype) == rf.shape_type(k, 5)
    for bad in (np.inf, -1, 2, np.nan):
        with pytest.raises(c.Error):
            observations([bad])
    second = np.full((1, 21), np.nan)
    with pytest.raises(c.Error):
        rf.decide(np.array([0.6]), second, c.thresholds(), np.zeros(1, bool))
    with pytest.raises(c.Error):
        rf.decide(np.array([0.4]), np.zeros_like(second), c.thresholds(), np.zeros(1, bool))


def test_local_and_shared_model_errors():
    class Local:
        classes_ = [0, 1]

        def predict_proba(self, x):
            if 1 in x:
                raise ValueError("isolated")
            return np.repeat([[0.75, 0.25]], len(x), axis=0)

    matrix = np.arange(3)[:, None]
    dest = np.full(3, np.nan)
    bad = {}
    rf._predict(Local(), matrix, np.arange(3), dest, 1, bad)
    assert bad[1]["stage"] == 1 and np.isnan(dest[1]) and dest[0] == dest[2] == 0.25

    class Global(Local):
        def predict_proba(self, x):
            raise RuntimeError("resource")

    with pytest.raises(RuntimeError):
        rf._predict(Global(), matrix, np.arange(3), dest, 1, bad)


def fixture(sequence, mode="weighted", position=0):
    r = reader.Record(position, "NA", "NA", sequence)
    rows = [dict(zip(c.MAP_FIELDS, map(str, row))) for row, seq in pipeline.plan_rows(r, mode)]
    ready = [row for row in rows if row["plan_status"] == "ready"]
    return rows, list(enumerate(ready))


def test_partial_and_candidates():
    cuts = np.full(21, 0.8)
    rows, ids = fixture("A" * 20000)
    assert [r["unit_id"] for r in rows] == ["R000000_S001", "R000000_S002"]
    for values, reason in [
        ([0.6, 0.1], "full_length_gate_rejected"),
        ([0.6, 0.8], "below_full_length_label_threshold"),
    ]:
        r = pipeline.summarize(rows, ids, observations(values, [(0, 0)]), "weighted", cuts)
        out.validate_record(r, 0, "weighted")
        assert r["candidate_labels"] == ["Inc18"] and r["fragment_support_reason"] == reason
        assert r["result"] == "Inc Unclassified" and r["predicted_label_count"] == 0
        assert out.format_row(r)[35:37] == ["Inc18", ""]
    data = observations([0.9, 0.9], [(0, 0), (1, 0), (0, 1), (1, 1)])
    r = pipeline.summarize(rows, ids, data, "weighted", cuts)
    assert r["predicted_label_count"] == 2 and r["result"] == "Inc18;IncC"
    assert out.format_row(r)[35:] == ["", "", ""]
    rows, ids = fixture("A" * 10000 + "N" * 10000 + "C" * 10000)
    for positive, expected in [([(0, 0)], "Inc18"), ([], "")]:
        r = pipeline.summarize(rows, ids, observations([0.8, 0.75], positive, (1,)), "weighted", cuts)
        assert r["reason"] == "calculation_failed" and r["status"] == "incomplete"
        assert r["failed_unit_ids"] == ["R000000_S003"]
        assert out.format_row(r)[35:] == ["NA", expected, "full_length_incomplete"]
        r["incomplete_fragment_labels"] = None
        assert out.format_row(r)[36] == "NA"
    r = pipeline.summarize(rows, ids, data, "weighted", cuts)
    assert r["reason"] == "all_n_fragment" and not r["failed_unit_ids"]


def test_binary64_and_empty_length(tmp_path):
    assert [out.number(v) for v in (0, -0.0, 0.5, 0.625, 0.30000000000000004, None)] == [
        "0",
        "0",
        "0.5",
        "0.625",
        "0.30000000000000004",
        "NA",
    ]
    for v in (np.inf, np.nan):
        with pytest.raises(c.Error):
            out.number(v)
    rows, ids = fixture("")
    for raw, expected in [("", "NA"), ("0", "0")]:
        rows[0]["length_bp"] = raw
        obj = pipeline.summarize(rows, ids, {}, "weighted", None)
        out.validate_record(obj, 0, "weighted")
        assert out.format_row(obj)[4] == expected and out.format_row(obj)[1] == "NA"
        assert json.loads(c.compact(obj))["length_bp"] == (None if raw == "" else 0)
    rows, ids = fixture("A" * 1000)
    r = pipeline.summarize(rows, ids, observations([0.75]), "weighted", np.full(21, 0.6))
    r["stage1_weighted"] = 0.30000000000000004
    p = tmp_path / "round.csv"
    with p.open("w", encoding="utf-8-sig", newline="") as stream:
        csv.writer(stream).writerows([out.HEADER, out.format_row(r)])
    out.validate_rows(p, [r], 1, "weighted")
    p.write_bytes(p.read_bytes().replace(b"0.30000000000000004", b"0.3"))
    with pytest.raises(c.Error):
        out.validate_rows(p, [r], 1, "weighted")
    with pytest.raises(c.Error):
        out.validate_record(dict(r, length_bp=None), 0, "weighted")
    with pytest.raises(c.Error):
        out.validate_record(dict(r, weighted_scores=[0] * 20), 0, "weighted")


@pytest.mark.parametrize("mode", ["direct", "weighted"])
def test_t6x(mode, tmp_path):
    records = list(reader.iter_records(ROOT / "examples/T6.fasta"))
    weighted = mode == "weighted"
    data = (
        observations([0.1, 0.9, 0.8, 0.8, 0.8], [(1, 0), (4, 1)], (2, 3))
        if weighted
        else (observations([0.1, 0.8, 0.8], [(2, 1)], (1,)))
    )
    rows = []
    offset = 0
    for rec in records:
        items = [dict(zip(c.MAP_FIELDS, map(str, row))) for row, _ in pipeline.plan_rows(rec, mode)]
        positions = [
            (offset + i, row) for i, row in enumerate(items) if row["plan_status"] == "ready"
        ]
        offset += len(positions)
        rows.append(pipeline.summarize(items, positions, data, mode, c.thresholds()))
    with c.Progress() as monitor:
        out.publish_csv(tmp_path, iter(rows), lambda: iter(rows), 6, mode, monitor)
    with (tmp_path / c.CSV).open(encoding="utf-8-sig") as f:
        values = list(csv.reader(f))
    assert len(values) == 7 and all(len(row) == 38 for row in values)
    assert [row[5] for row in values[1:]] == [
        "predicted",
        "incomplete" if weighted else "skipped",
        "skipped",
        "unscoreable",
        "failed",
        "predicted",
    ]
    assert values[5][9:12] == ["NA"] * 3 and values[5][34] == "R000004_S001"
    assert values[6][9:12] == ["1", "IncC", "1"]
    if weighted:
        assert values[2][34:37] == ["R000001_S002", "NA", "Inc18"]
    for bad in (rows[:-1], rows[:2] + rows[1:]):
        with pytest.raises(c.Error):
            out.validate_rows(tmp_path / c.CSV, bad, 6, mode)


@pytest.mark.parametrize("mode", ["direct", "weighted"])
def test_just_below_minimum(tmp_path, mode):
    path = tmp_path / "short.fa"
    path.write_text(">short\n" + "A" * 199 + "\n")
    record, = reader.iter_records(path)
    (row, part), = pipeline.plan_rows(record, mode)
    assert row[-2:] == ["skipped", "below_minimum_length"]
    assert part is None
