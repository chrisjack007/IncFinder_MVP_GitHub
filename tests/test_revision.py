"""Regression checks for immutable receipts, write-only replay and interrupted input.

Only synthetic fixtures in pytest's per-test directory are changed. Fake estimators
exercise error semantics and never stand in for model qualification.
"""

import contextlib
import csv
import errno
import io
import json
import os
from pathlib import Path

import cli
import common as c
import joblib
import mode_control as mc
import pipeline
import numpy as np
import predict_rf as rf
import pytest

MODES = ("direct", "weighted")


def call(*args, expected=0):
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        rc = cli.main(list(map(str, args)))
    print(
        c.compact(
            dict(
                argv=list(map(str, args)),
                rc=rc,
                expected=expected,
                last=stderr.getvalue().splitlines()[-1:],
            )
        )
    )
    assert rc == expected, stderr.getvalue()
    if not rc:
        return json.loads(stdout.getvalue())


def snapshot(folder):
    return {
        str(p.relative_to(folder)): (
            "link:" + os.readlink(p) if p.is_symlink() else c.sha(p) if p.is_file() else "dir"
        )
        for p in folder.rglob("*")
    }


def practice(folder, mode="direct", raw=None, stop="write"):
    if not raw:
        raw = folder / "empty.fa"
        raw.write_text(">unscored\nNNN\n")
    result = call("step", "prepare", "--mode", mode, "--input", raw, "--out-dir", folder)
    directory = Path(result["directory"])
    for stage in mc.STAGES[1:]:
        if stage in ("encode", "predict") and not result["unit_count"]:
            continue
        call("step", stage, "--source", directory)
        if stage == stop:
            break
    return directory


@pytest.mark.parametrize(
    "case",
    [
        "directory",
        "same_size",
        "missing",
        "link",
        "broken_link",
        "hardlink",
        "ancestor",
        "receipt",
        "unmanaged",
        "digest",
        "rollback",
        "late_file",
    ],
)
def test_replace_integrity(tmp_path, monkeypatch, case):
    p = practice(tmp_path)
    note = tmp_path / "outside"
    note.write_text("protected")
    (p / "notes").write_text("mine")
    target = p / c.CSV
    code = 20
    action = "aggregate"
    if case == "directory":
        target.unlink()
        target.mkdir()
        (target / "personal.txt").write_bytes(b"sentinel")
    elif case == "same_size":
        target.write_bytes(b"!" + target.read_bytes()[1:])
    elif case == "missing":
        target.unlink()
    elif case in ("link", "broken_link"):
        target.unlink()
        target.symlink_to(note if case == "link" else tmp_path / "absent")
    elif case == "hardlink":
        (tmp_path / "copy").hardlink_to(target)
    elif case == "ancestor":
        action = "prepare"
        outer = tmp_path / "map"
        (p / "details").rename(outer)
        (p / "details").symlink_to(outer, target_is_directory=True)
    elif case == "receipt":
        (tmp_path / "old").hardlink_to(p / "run.json")
    elif case == "digest":
        m = c.read_json(p / "run.json")
        del m["files"][c.CSV]["sha256"]
        (p / "run.json").write_text(c.compact(m))
        code = 21
    elif case == "unmanaged":
        call("step", "aggregate", "--replace", "--source", p)
        target.write_text("not managed")
        code = 12
    before = snapshot(tmp_path)
    moves = []
    original = Path.rename

    def observe(source, dest):
        moves.append([source.name, dest.name])
        if case == "rollback" and source.name == "run.json" and ".pending-" in source.parent.name:
            raise OSError(errno.EIO, "simulated commit interruption")
        result = original(source, dest)
        if case == "late_file" and dest.name == c.CSV and dest.parent.name.startswith(".previous-"):
            (dest.parent / "foreign").write_text("retain")
        return result

    monkeypatch.setattr(Path, "rename", observe)
    if case == "rollback":
        code = 32
    if case == "late_file":
        code = 0
    call("step", action, "--replace", "--source", p, expected=code)
    after = snapshot(tmp_path)
    print(c.compact(dict(case=case, before=before, after=after, moves=moves)))
    if code:
        assert before == after
        assert bool(moves) == (case == "rollback")
    else:
        assert next(p.glob(".previous-*/foreign")).read_text() == "retain"
    assert (p / "notes").read_text() == "mine" and note.read_text() == "protected"


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("known", [True, False])
def test_interrupted_identity(tmp_path, mode, known):
    raw = tmp_path / "records.fa"
    raw.write_text(">a\nNNN\n")
    copy = tmp_path / "same.fa"
    copy.write_bytes(raw.read_bytes())
    opts = cli.parse(["run", "--input", str(raw), "--mode", mode])
    cfg = c.config(opts)
    work = mc.allocate(tmp_path, mode, False)
    run = mc.new_run(work, opts, cfg, mode, False)
    mc.checkpoint(work, run)
    if known:
        mc.advance(work, run, "prepare", cfg, c.Progress())
    ts = raw.stat()
    raw.write_text(">z\nNNN\n")
    os.utime(raw, ns=(ts.st_atime_ns, ts.st_mtime_ns))
    assert raw.stat().st_mtime_ns == ts.st_mtime_ns and raw.stat().st_size == ts.st_size
    args = ["resume", "--source", work]
    before = snapshot(work)
    call(*args, "--input", tmp_path / "gone", expected=10)
    call(*args, "--input", raw, expected=20 if known else 21)
    if not known:
        call(*args, expected=21)
        call(*args, "--input", copy, expected=21)
        assert snapshot(work) == before and not (tmp_path / "results").exists()
    else:
        conflict = tmp_path / "resource.json"
        c.write_json(conflict, dict(rf_block=17))
        call(*args, "--config", conflict, expected=12)
        assert snapshot(work) == before
        data = call(*args, "--input", copy)
        assert data["run_id"] == work.name and data["files"] == 3
        assert mc.load_run(Path(data["directory"]))["input_sha256"] == c.sha(copy)


@pytest.mark.parametrize("mode", MODES)
def test_unchanged_timestamp_after_preparation(tmp_path, mode, monkeypatch):
    raw = tmp_path / "records.fa"
    raw.write_text(">a\n" + "A" * 300 + "\n")
    opts = cli.parse(["run", "--input", str(raw), "--mode", mode])
    cfg = c.config(opts)
    work = mc.allocate(tmp_path, mode, False)
    run = mc.new_run(work, opts, cfg, mode, False)
    mc.checkpoint(work, run)
    mc.advance(work, run, "prepare", cfg, c.Progress())
    ts = raw.stat()
    raw.write_text(">b\n" + "A" * 300 + "\n")
    os.utime(raw, ns=(ts.st_atime_ns, ts.st_mtime_ns))
    before = snapshot(work)
    monkeypatch.setattr(
        mc.encode_ntv3, "save_features", lambda *a: pytest.fail("must reject before encoding")
    )
    call("resume", "--source", work, expected=20)
    assert before == snapshot(work)


@pytest.fixture
def models(monkeypatch):
    """Inject synthetic encoded rows and estimator outputs, retaining pipeline I/O."""
    cfg = {"fault": None, "blocks": []}

    def encode(out, units, n, settings, ctx, monitor):
        rows = list(units)
        assert len(rows) == n
        values = np.zeros((n, 1536), "f4")
        values[:, 0] = np.arange(n)
        (out / c.INDEX).parent.mkdir(parents=True)
        with (out / c.INDEX).open("w", newline="") as fh:
            writer = csv.writer(fh, delimiter="\t", lineterminator="\n")
            writer.writerow(c.INDEX_FIELDS)
            writer.writerows((i, u, len(s), h) for i, u, s, h in rows)
        np.save(out / c.FEATURES, values)
        c.write_json(
            out / c.F_META,
            dict(
                ctx,
                shape=[n, 1536],
                dtype="float32",
                index_sha256=c.sha(out / c.INDEX),
                features_sha256=c.sha(out / c.FEATURES),
            ),
        )

    class Estimator:
        n_features_in_ = 1536
        estimators_ = [None] * 500

        def __init__(self, stage):
            self.stage = stage
            self.n_outputs_ = 1 if stage == 1 else 21
            self.classes_ = [0, 1] if stage == 1 else [[0, 1]] * 21

        def predict_proba(self, x):
            fault = cfg["fault"]
            cfg["blocks"].append([self.stage, len(x)])
            if self.stage == 1:
                p = np.where(x[:, 0] == 0, 0.75, 0.125)
                if fault == "all_first":
                    p.fill(np.nan)
                if fault == "all_second":
                    p.fill(0.75)
                return np.column_stack([1 - p, p])
            if fault == "shared":
                raise RuntimeError("shared estimator failure")
            if fault == "generic":
                raise ValueError("invalid common parameter")
            if fault == "interface":
                return []
            if fault == "unit":
                raise rf.UnitPredictionError("fixture index zero")
            mat = np.tile([[0.9, 0.1]], (len(x), 1))
            if fault in ("row", "all_second"):
                mat[:] = np.nan
            return [mat] * 21

    monkeypatch.setattr(mc.encode_ntv3, "save_features", encode)
    monkeypatch.setattr(rf, "verified_assets", lambda *a: {"stage1.joblib": 1, "stage2.joblib": 2})
    monkeypatch.setattr(joblib, "load", lambda stage, **kw: Estimator(stage))
    return cfg


def sequence_file(folder, mode):
    p = folder / "units.fasta"
    p.write_text(
        ">same\n" + "A" * (10500 if mode == "weighted" else 500) + "\n>same\n" + "C" * 300 + "\n"
    )
    return p


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("nonempty", [False, True])
def test_write_no_aggregate(tmp_path, models, mode, nonempty, monkeypatch):
    raw = sequence_file(tmp_path, mode)
    if not nonempty:
        raw.write_bytes(b">none\nNNN\n")
    practice_dir = practice(tmp_path, mode, raw, "aggregate")
    original = call(
        "run", "--input", raw, "--mode", mode, "--out-dir", tmp_path, "--export", "record-results"
    )
    p = Path(original["directory"])
    before = snapshot(p)
    digest = c.sha(practice_dir / c.JSONL)

    def forbidden(*args, **kwargs):
        pytest.fail("write invoked aggregation or record stream")

    monkeypatch.setattr(pipeline, "aggregate", forbidden)
    monkeypatch.setattr(pipeline, "record_stream", forbidden)
    monkeypatch.setattr(pipeline, "summarize", forbidden)
    for extra in ([], ["--replace"]):
        data = call("step", "write", "--source", practice_dir, *extra)
        assert data["files"] == (9 if nonempty else 4)
        assert c.sha(practice_dir / c.JSONL) == digest
    res = call("run", "--source", p, "--from-stage", "write", "--out-dir", tmp_path)
    d = Path(res["directory"])
    assert res["files"] == (8 if nonempty else 3) and not (d / c.JSONL).exists()
    assert snapshot(p) == before and c.sha(p / c.CSV) == c.sha(d / c.CSV) == c.sha(
        practice_dir / c.CSV
    )
    print(
        c.compact(
            dict(
                case="write-only",
                mode=mode,
                N=res["unit_count"],
                calls=0,
                input=digest,
                csv=c.sha(d / c.CSV),
                files=res["files"],
                practice=data["files"],
            )
        )
    )


@pytest.mark.parametrize(
    "issue",
    ["order", "mode", "short", "header", "reason", "deps", "summary", "no_proof", "invalidated"],
)
def test_no_fallback_to_aggregate(tmp_path, issue, monkeypatch):
    p = practice(tmp_path)
    rec = mc.load_run(p)
    records = list(mc.writer.records_from_json(p / c.JSONL))
    if issue == "invalidated":
        call("step", "prepare", "--source", p, "--replace")
    else:
        if issue == "order":
            records[0]["row_index"] = 1
        elif issue == "mode":
            records[0]["length_mode"] = "weighted"
        elif issue == "short":
            records = []
        elif issue == "header":
            records[0]["header"] = "spoof"
        elif issue == "reason":
            records[0]["reason"] = "calculation_failed"
        elif issue == "deps":
            rec["stages"]["aggregate"]["inputs"]["prepare"] = "wrong"
        elif issue == "summary":
            rec["summary"]["failed_units"] = 1
        (p / c.JSONL).write_text("".join(c.compact(r) + "\n" for r in records))
        rec["files"][c.JSONL] = mc.descriptor(p / c.JSONL)
        rec["summary"]["records_sha256"] = c.sha(p / c.JSONL)
        if issue == "no_proof":
            del rec["summary"]["records_sha256"]
        (p / "run.json").write_text(c.compact(dict(rec, envelope_sha256=c.signature(rec))))
    before = snapshot(p)
    monkeypatch.setattr(pipeline, "aggregate", lambda *a: pytest.fail("unauthorized fallback"))
    args = ["step", "write", "--source", p]
    if issue != "invalidated":
        args.append("--replace")
    call(*args, expected={"no_proof": 21, "invalidated": 12}.get(issue, 20))
    assert snapshot(p) == before


@pytest.mark.parametrize("mode", MODES)
def test_resource_origin(tmp_path, models, mode):
    raw = sequence_file(tmp_path, mode)
    p = practice(tmp_path, mode, raw, "encode")
    start = mc.load_run(p)
    cfg = tmp_path / "block.json"
    c.write_json(cfg, dict(rf_block=1))
    for block in (1, 512, 2):
        models["blocks"].clear()
        extra = [] if block == 1 else ["--replace"]
        if block != 512:
            cfg.write_text(c.compact(dict(rf_block=block)))
            extra += ["--config", cfg]
        call("step", "predict", "--source", p, *extra)
        end = mc.load_run(p)
        s = end["stages"]["predict"]
        meta = c.read_json(p / c.P_META)
        assert end["plan"] == start["plan"] and end["stages"]["encode"] == start["stages"]["encode"]
        assert s["plan"] == meta["plan"] and s["plan"]["rf_block"] == block
        assert meta["config_source"] == s["config_source"]
        assert s["config_source"]["sha256"] == (c.sha(cfg) if block != 512 else None)
        first = [n for stage, n in models["blocks"] if stage == 1]
        assert sum(first) == end["unit_count"] and max(first) == min(end["unit_count"], block)
        print(
            c.compact(
                dict(observed=first, stage=meta["plan"], mode=mode, source=s["config_source"])
            )
        )
        call("verify", "--source", p)


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize(
    "case", ["row", "unit", "all_first", "all_second", "generic", "shared", "interface"]
)
def test_failure_scope(tmp_path, mode, case, models):
    raw = sequence_file(tmp_path, mode)
    models["fault"] = case
    stop = case not in ("row", "unit")
    info = call(
        "run",
        "--mode",
        mode,
        "--input",
        raw,
        "--out-dir",
        tmp_path,
        "--export",
        "record-results",
        expected=30 if stop else 0,
    )
    if stop:
        assert not (tmp_path / "results").exists()
        work = next((tmp_path / ".work").iterdir())
        assert c.read_json(work / "failure.json")["code"] == 30
        assert not (work / c.PROBS).exists() and not (work / c.CSV).exists()
        assert mc.load_run(work)["stages"]["predict"]["status"] == "pending"
        return
    p = Path(info["directory"])
    call("verify", "--source", p)
    meta = c.read_json(p / c.P_META)
    (failed,) = meta["failures"]
    assert meta["gate_count"] == 1 and failed["feature_index"] == 0 and failed["stage"] == 2
    assert failed["unit_id"] == "R000000_S001" and info["summary"]["failed_units"] == 1
    with np.load(p / c.PROBS) as prob:
        assert prob["stage1"][0] == 0.75 and prob["gate"][0] == 1
        assert (prob["gate"][1:] == 0).all() and prob["internal_status"][0] == "failed"
        assert (prob["internal_status"][1:] == "Unclassified").all()
        for key in ("stage2", "labels", "external_classified", "external_unclassified"):
            assert np.isnan(prob[key][0]).all()
        assert (prob["labels"][1:] == 0).all()
    with (p / c.CSV).open(encoding="utf-8-sig") as f:
        first, last = list(csv.DictReader(f))
    assert first["status"] == ("failed" if mode == "direct" else "incomplete")
    assert first["reason"] == "calculation_failed" and first["failed_unit_ids"] == failed["unit_id"]
    assert [first[k] for k in ("gate_pass", "result", "predicted_label_count")] == ["NA"] * 3
    assert last["status"] == "predicted" and last["result"] == "Inc Unclassified"
    print(c.compact(dict(fault=case, failure=failed, first=first, last=last)))


def test_recent_throughput(monkeypatch, capsys):
    now = [0.0]
    monkeypatch.setattr(c.time, "monotonic", lambda: now[0])
    p = c.Progress()
    p.prior = 120
    p.tty = False
    p.begin("predict.stage1", 200)
    for t, n in ((5, 100), (10, 105), (65, 160), (70, 165)):
        now[0] = t
        p.tick(n, "batch=5", n * 200)
    p.emit()
    obs = p.metrics()["recent_rates"][p.phase]
    assert obs["rate"] == 1 and obs["bp_per_s"] == 200 and obs["eta_s"] == 35
    line = capsys.readouterr().err
    assert "units/s=1.00 bp/s=200.00" in line and "cumulative=190.00s" in line
    print(line)
    p.begin("predict.stage2", 0, "batch=0")
    assert p.rates[p.phase]["eta_s"] is None and p.rates[p.phase]["rate"] is None
    p.begin("read")
    now[0] += 1
    p.tick(4)
    p.emit()
    assert p.rates[p.phase]["eta_s"] is None and p.rates[p.phase]["rate"] == 4
    now[0] += 70
    p.tick()
    now[0] += 61
    p.tick()
    assert p.rates[p.phase]["rate"] is None


def test_progress_probe_and_cadence(monkeypatch, capsys):
    now = [0.0]
    monkeypatch.setattr(c.time, "monotonic", lambda: now[0])

    def fail(*a, **kw):
        raise OSError("unavailable")

    monkeypatch.setattr(c.subprocess, "check_output", fail)
    for tty, interval in ((True, 1), (False, 60)):
        p = c.Progress()
        p.tty = tty
        p._sample()
        p.begin("encode", 8)
        assert "gpu_pct=NA" in capsys.readouterr().err
        now[0] += interval - 0.1
        p.tick(1)
        assert not capsys.readouterr().err
        now[0] += 0.2
        p.tick(2)
        assert "2/8" in capsys.readouterr().err
        assert p.metrics()["sample_period_s"] == (2 if tty else 5)


@pytest.mark.parametrize("mode", MODES)
def test_abort_unsubmitted_prepare(tmp_path, mode, monkeypatch):
    raw = sequence_file(tmp_path, mode)
    original = pipeline.prepare

    def abort(*args):
        original(*args)
        raise c.Error(32, "after reading, before committing")

    monkeypatch.setattr(pipeline, "prepare", abort)
    call("run", "--input", raw, "--mode", mode, "--out-dir", tmp_path, expected=32)
    work = next((tmp_path / ".work").iterdir())
    monkeypatch.setattr(pipeline, "prepare", original)
    assert "input_sha256" not in mc.load_run(work)
    call("resume", "--source", work, expected=21)
    call("resume", "--source", work, "--input", raw, expected=21)
    assert not (tmp_path / "results").exists()


@pytest.mark.parametrize("mode", MODES)
def test_nested_rollback(tmp_path, mode, models, monkeypatch):
    raw = sequence_file(tmp_path, mode)
    p = practice(tmp_path, mode, raw)
    before = snapshot(p)
    original = Path.rename

    def crash(file, to):
        if file.name == "run.json" and file.parent.name.startswith(".pending-"):
            raise OSError(errno.EIO, "new receipt unavailable")
        return original(file, to)

    monkeypatch.setattr(Path, "rename", crash)
    call("step", "encode", "--source", p, "--replace", expected=32)
    assert before == snapshot(p)
    call("verify", "--source", p)


@pytest.mark.parametrize("mode", MODES)
def test_successful_replacement_with_identical_output(tmp_path, mode, models):
    raw = sequence_file(tmp_path, mode)
    p = practice(tmp_path, mode, raw)
    source = mc.load_run(p)
    original = c.sha(p / c.PROBS)
    receipt = c.sha(p / "run.json")
    call("step", "predict", "--source", p, "--replace")
    end = mc.load_run(p)
    assert not (p / c.CSV).exists() and not (p / c.JSONL).exists()
    assert c.sha(p / c.PROBS) == original and end["revision"] == source["revision"] + 1
    assert end["history"][-1] == receipt
    assert end["files"][c.CSV]["status"] == end["files"][c.JSONL]["status"] == "invalidated"


@pytest.mark.parametrize("mode", MODES)
def test_forbid_publish_on_rollback_failure(tmp_path, mode, monkeypatch):
    p = practice(tmp_path, mode)
    original = Path.rename

    def interrupt(file, to):
        if file.name == "run.json" and file.parent != p:
            raise OSError(errno.EIO, "unrecoverable rename")
        return original(file, to)

    monkeypatch.setattr(Path, "rename", interrupt)
    call("step", "write", "--source", p, "--replace", expected=32)
    assert (p / ".committing").exists()
    assert not (p / "run.json").exists()
    call("verify", "--source", p, expected=21)


@pytest.mark.parametrize("mode", MODES)
def test_journal_covers_backup_retirement(tmp_path, mode, monkeypatch):
    original = Path.unlink
    retired = []

    def observe(path, *args, **kwargs):
        if path.name == ".committing":
            assert not list(path.parent.glob(".previous-*"))
            retired.append(c.sha(path.parent / "run.json"))
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", observe)
    source = tmp_path / "none.fa"
    source.write_text(">empty\nNNNN\n")
    call("run", "--input", source, "--mode", mode, "--out-dir", tmp_path)
    assert len(set(retired)) == 4


def interrupted_write(root, mode, raw, stop, monkeypatch):
    """Interrupt only after the real commit returns, before the next operation."""
    result = call(
        "run", "--input", raw, "--mode", mode, "--out-dir", root, "--export", "record-results"
    )
    source = Path(result["directory"])
    method = "checkpoint" if stop == "aggregate" else "advance"
    original = getattr(mc, method)

    def pause(*args, **kwargs):
        original(*args, **kwargs)
        raise KeyboardInterrupt

    with monkeypatch.context() as m:
        m.setattr(mc, method, pause)
        with pytest.raises(KeyboardInterrupt):
            call("run", "--source", source, "--from-stage", "write", "--out-dir", root)
    (work,) = (root / ".work").iterdir()
    receipt = c.read_json(work / "run.json")
    assert receipt["from_stage"] == "write"
    assert receipt["stages"]["aggregate"]["status"] == "reused"
    assert (work / c.CSV).exists() == (stop == "write")
    return source, work


def ban_computation(patch):
    def forbidden(*args, **kwargs):
        pytest.fail("write-only resume entered an upstream calculation")

    for name in ("aggregate", "record_stream", "summarize"):
        patch.setattr(pipeline, name, forbidden)
    patch.setattr(mc.encode_ntv3, "save_features", forbidden)
    patch.setattr(rf, "save_prediction", forbidden)


def change_receipt(folder, change):
    path = folder / "run.json"
    data = c.read_json(path)
    data.pop("envelope_sha256")
    change(data)
    path.write_text(c.compact(dict(data, envelope_sha256=c.signature(data))))


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("empty", [False, True])
@pytest.mark.parametrize("stop", ["aggregate", "write"])
@pytest.mark.parametrize("legacy", [False, True])
def test_write_only_restart(tmp_path, models, monkeypatch, mode, empty, stop, legacy):
    raw = sequence_file(tmp_path, mode)
    if empty:
        raw.write_text(">unknown\nNNNN\n>short\n\n")
    source, work = interrupted_write(tmp_path, mode, raw, stop, monkeypatch)
    if legacy:
        change_receipt(work, lambda data: data.pop("from_stage"))
    parents = snapshot(source)
    planned = c.read_json(work / "run.json")
    with monkeypatch.context() as m:
        ban_computation(m)
        result = call("resume", "--source", work)
    final = Path(result["directory"])
    done = c.read_json(final / "run.json")
    assert result["files"] == (3 if empty else 8) and not (final / c.JSONL).exists()
    assert not work.exists() and done["run_id"] == work.name
    assert all(done[key] == planned[key] for key in ("plan", "input_sha256", "source_run_id"))
    assert parents == snapshot(source) and c.sha(source / c.CSV) == c.sha(final / c.CSV)
    # The independent verifier must also work without access to the export.
    source.rename(tmp_path / "offline")
    call("verify", "--source", final)


@pytest.mark.parametrize("stop", ["aggregate", "write"])
@pytest.mark.parametrize(
    ("fault", "code"),
    [
        ("location", 21),
        ("source", 21),
        ("receipt", 21),
        ("registration", 21),
        ("parent_hash", 21),
        ("files_type", 20),
        ("stages_type", 20),
        ("history_type", 20),
        ("summary_type", 20),
        ("summary_records", 21),
        ("environment", 21),
        ("plan_type", 20),
        ("identity", 20),
        ("content", 20),
        ("missing_file", 20),
        ("link", 20),
        ("wrong_stage", 20),
        ("state", 12),
        ("busy", 40),
        ("upstream", 20),
    ],
)
def test_restart_evidence(tmp_path, monkeypatch, stop, fault, code):
    raw = tmp_path / "source.fa"
    raw.write_text(">a\nNNN\n")
    src, work = interrupted_write(tmp_path, "direct", raw, stop, monkeypatch)
    ban_computation(monkeypatch)
    guard = contextlib.nullcontext()
    if fault == "location":
        change_receipt(work, lambda d: d.pop("detail_origin"))
    elif fault == "source":
        src.rename(tmp_path / "offline")
    elif fault == "receipt":
        (src / "run.json").unlink()
    elif fault == "registration":
        change_receipt(src, lambda d: d["files"].pop(c.JSONL))
    elif fault == "files_type":
        change_receipt(src, lambda d: d.update(files=None))
    elif fault == "stages_type":
        change_receipt(src, lambda d: d.update(stages=[{}]))
    elif fault == "history_type":
        change_receipt(src, lambda d: d.update(history=None))
    elif fault == "summary_type":
        change_receipt(src, lambda d: d.update(summary="invalid"))
    elif fault == "summary_records":
        change_receipt(src, lambda d: d["summary"].pop("records"))
    elif fault == "environment":
        change_receipt(work, lambda d: d.pop("environment"))
    elif fault == "plan_type":
        change_receipt(work, lambda d: d.update(plan=None))
    elif fault == "parent_hash":
        change_receipt(work, lambda d: d.pop("source_receipt_sha256"))
    elif fault == "identity":
        change_receipt(work, lambda d: d.update(source_run_id=work.name))
    elif fault == "content":
        (src / c.JSONL).write_bytes(b"!" + (src / c.JSONL).read_bytes()[1:])
    elif fault == "missing_file":
        (src / c.JSONL).unlink()
    elif fault == "link":
        detail = src / c.JSONL
        detail.rename(tmp_path / "outside")
        detail.symlink_to(tmp_path / "outside")
    elif fault == "wrong_stage":
        change_receipt(work, lambda d: d.update(from_stage="aggregate"))
    elif fault == "state":
        change_receipt(src, lambda d: d.update(flow_status="INCOMPLETE"))
    elif fault == "busy":
        guard = c.lock(src, True)
    elif fault == "upstream":
        (src / c.MAP).write_bytes(b"bad")
    before = snapshot(tmp_path)
    with guard:
        call("resume", "--source", work, expected=code)
    assert snapshot(tmp_path) == before
    assert not (tmp_path / "results" / work.name).exists()
