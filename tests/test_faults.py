"""Negative controls for receipts, partial computations, CLI exit codes and record identity."""

import csv
import errno
import json
from pathlib import Path

import cli
import common as c
import model_registry as registry
import mode_control as mc
import numpy as np
import predict_rf as rf
import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_unknown_length_and_literal_na(tmp_path):
    raw = tmp_path / "damaged.fasta"
    raw.write_bytes(b">NA\nAA\xffG\n>\n>a\nnnn\n")
    with c.Progress() as monitor:
        opts = cli.parse(
            [
                "run",
                "--input",
                str(raw),
                "--mode",
                "weighted",
                "--out-dir",
                str(tmp_path),
                "--export",
                "record-results",
            ]
        )
        folder = Path(mc.dispatch(opts, c.config(opts), monitor)["directory"])
    mapping = list(c.table(folder / c.MAP, c.MAP_FIELDS))
    assert [r["length_bp"] for r in mapping] == ["", "0", "3"]
    assert [r["reason"] for r in mapping] == [
        "invalid_character",
        "empty_sequence",
        "all_n_sequence",
    ]
    objs = [json.loads(s) for s in (folder / c.JSONL).read_bytes().splitlines()]
    assert [r["length_bp"] for r in objs] == [None, 0, 3]
    with (folder / c.CSV).open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    assert [r["length_bp"] for r in rows] == ["NA", "0", "3"]
    assert [r["header"] for r in rows] == ["NA", "", "a"]


@pytest.mark.parametrize(
    "problem,code",
    [
        (RuntimeError("uncaught test"), 1),
        (MemoryError(), 31),
        (OSError(errno.EIO, "test"), 32),
        (c.Error(10, "test"), 10),
        (c.Error(11, "test"), 11),
        (c.Error(12, "test"), 12),
        (c.Error(20, "test"), 20),
        (c.Error(21, "test"), 21),
        (c.Error(30, "test"), 30),
        (c.Error(40, "test"), 40),
    ],
)
def test_entry_codes(problem, code, monkeypatch):
    def fail(*args):
        raise problem

    monkeypatch.setattr(mc, "dispatch", fail)
    assert cli.main(["verify", "--source", "test"]) == code


def test_all_model_failures_stop(monkeypatch):
    import joblib

    class Model:
        n_features_in_ = 1536
        n_outputs_ = 1
        estimators_ = [None] * 500

        def predict_proba(self, x):
            raise ValueError("individual invalid output")

    monkeypatch.setattr(joblib, "load", lambda *a, **k: Model())
    with c.Progress() as monitor, pytest.raises(c.Error) as err:
        rf._run_stage(
            {"stage1.joblib": "test"},
            {"stage1": np.full(2, np.nan)},
            np.zeros((2, 1536)),
            {"rf_block": 2},
            {},
            monitor,
            1,
            2,
        )
    assert err.value.code == 30


def test_corrupt_features_even_if_rehashed(tmp_path):
    f = tmp_path / c.FEATURES
    f.parent.mkdir(parents=True)
    idx = tmp_path / c.INDEX
    idx.write_text("\t".join(c.INDEX_FIELDS) + "\n0\tA\t200\t" + "a" * 64 + "\n")
    for matrix in [
        np.zeros((1, 1535), "f4"),
        np.zeros((1, 1536), "f8"),
        np.full((1, 1536), np.inf, dtype="f4"),
        np.zeros((1, 1536), "f4"),
    ]:
        np.save(f, matrix)
        if matrix.shape == (1, 1536) and matrix.dtype == np.float32 and np.isfinite(matrix).all():
            idx.write_text("\t".join(c.INDEX_FIELDS) + "\n")
        (tmp_path / c.F_META).write_text(
            json.dumps(
                dict(
                    features_sha256=c.sha(f),
                    index_sha256=c.sha(idx),
                    dtype="float32",
                    shape=[1, 1536],
                )
            )
        )
        with pytest.raises(c.Error):
            rf.validate_features(tmp_path, 1)


def test_collision_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(mc.uuid, "uuid4", lambda: "same")
    monkeypatch.setattr(mc, "utc", lambda *args: "fixed")
    one = mc.allocate(tmp_path, "direct", True)
    with pytest.raises(c.Error) as exc:
        mc.allocate(tmp_path, "direct", True)
    assert exc.value.code == 12 and not list(one.iterdir())


def test_mid_encoding_failure_never_predicts(tmp_path, monkeypatch):
    def fail(folder, *args):
        (folder / "partial").write_text("partial")
        raise c.Error(30, "encoding")

    def forbidden(*args):
        pytest.fail("no downstream evaluation allowed")

    monkeypatch.setattr(mc.encode_ntv3, "save_features", fail)
    monkeypatch.setattr(rf, "save_prediction", forbidden)
    assert (
        cli.main(
            [
                "run",
                "--input",
                str(ROOT / "examples/D0.fasta"),
                "--mode",
                "direct",
                "--out-dir",
                str(tmp_path),
            ]
        )
        == 30
    )
    work = next((tmp_path / ".work").glob("*/run.json")).parent
    assert not (work / c.FEATURES).exists() and not (tmp_path / "results").exists()
    assert c.read_json(work / "failure.json")["code"] == 30
    assert mc.load_run(work)["stages"]["prepare"]["status"] == "completed"


def test_invalid_asset_same_size(tmp_path, monkeypatch):
    good = b"trusted"
    spec = [{"path": "models/rf/stage1.joblib", "size_bytes": len(good), "sha256": c.digest(good)}]
    monkeypatch.setattr(c, "asset_rows", lambda: spec)
    (tmp_path / "stage1.joblib").write_bytes(b"changed")
    with pytest.raises(c.Error) as err:
        registry.verified_assets({"rf_dir": str(tmp_path)}, "predict")
    assert err.value.code == 11
