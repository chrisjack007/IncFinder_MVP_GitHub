"""Command grammar, stage controls, data protection and fault injection."""

import csv
import errno
import gzip
import os
import subprocess
import sys
from pathlib import Path

import cli
import common as c
import mode_control as mc
import pipeline
import pytest

ROOT = Path(__file__).resolve().parents[1]


ACTIONS = [
    "run",
    "run",
    "resume",
    "verify",
    "step read",
    "step prepare",
    "step prepare",
    "step encode",
    "step predict",
    "step aggregate",
    "step write",
]
FLAGS = [
    "--input",
    "--mode",
    "--source",
    "--out-dir",
    "--config",
    "--device",
    "--batch-size",
    "--from-stage",
    "--scope",
    "--export",
    "--row-index",
    "--replace",
    "--help",
]
VALUES = [
    "x.fa",
    "weighted",
    "src",
    "out",
    "local.json",
    "cuda",
    "2",
    "prepare",
    "all",
    "fragments",
    "0",
    None,
    None,
]
# Each row covers 13 switches. 继 is inherited and cannot be overridden.
MATRIX = [
    "必必禁选选选选禁禁条禁禁选",
    "条继必选选条条必禁条禁禁选",
    "条继必继选继继禁禁继禁禁选",
    "选继必禁选禁禁禁选禁禁禁选",
    "必禁禁禁选禁禁禁禁禁选禁选",
    "必必禁选选禁禁禁禁条禁禁选",
    "条继必继选禁禁禁禁条禁必选",
    "条继必继选选选禁禁禁禁条选",
    "禁继必继选禁禁禁禁禁禁条选",
    "禁继必继选禁禁禁禁禁禁条选",
    "禁继必继选禁禁禁禁禁禁条选",
]


def arguments(i, selected):
    args = ACTIONS[i].split()
    for column in sorted(selected):
        args.append(FLAGS[column])
        if VALUES[column]:
            args.append(VALUES[column])
    return args


@pytest.mark.parametrize("row,col", [(i, j) for i in range(11) for j in range(13)])
def test_cli_cell(row, col):
    mandatory = {k for k, v in enumerate(MATRIX[row]) if v == "必"}
    flag = MATRIX[row][col]
    options = arguments(row, mandatory | {col})
    if flag in "继禁" or col == 12:
        with pytest.raises(SystemExit) as code:
            cli.parse(options)
        assert code.value.code == (0 if col == 12 else 2)
    else:
        args = cli.parse(options)
        assert getattr(args, FLAGS[col][2:].replace("-", "_")) is not None
        if flag == "必":
            with pytest.raises(SystemExit) as code:
                cli.parse(arguments(row, mandatory - {col}))
            assert code.value.code == 2


@pytest.mark.parametrize(
    "bad",
    [
        "rerun",
        "prepare",
        "aggregate",
        "run --input x --mode weight",
        "step read --input a --row-index -1",
        "run --input x --mode direct --export fragments",
        "run --input x --mode weighted --export run",
        "run --source x --from-stage write --export record-results",
        "run --source x --from-stage aggregate --device cpu",
        "run --source y --from-stage predict --batch-size 1",
        "step encode --source x --batch-size 0",
        "step predict --source x --force",
        "step prepare --source x",
        "step read --inp a",
        "step read --input a --overwrite",
        "step prepare --source x --replace --mode direct",
        "run --input x --mode direct --device gpu",
        "run --source a --from-stage encode --export fragments",
    ],
)
def test_bad_options(bad):
    with pytest.raises(SystemExit) as rc:
        cli.parse(bad.split())
    assert rc.value.code == 2


class Silent:
    phase = "test"

    def begin(self, *args):
        self.phase = args[0]

    def tick(self, *args):
        pass

    def emit(self):
        pass

    def metrics(self):
        return {"elapsed_s": 1.0}


def act(*args):
    opts = cli.parse([str(x) for x in args])
    return mc.dispatch(opts, c.config(opts), Silent())


def expect(code, *args):
    with pytest.raises(c.Error) as caught:
        act(*args)
    assert caught.value.code == code, str(caught.value)


def snap(p):
    return {str(f.relative_to(p)): c.sha(f) for f in p.rglob("*") if f.is_file()}


def start(tmp, mode="weighted", file=None, *extra):
    return Path(
        act(
            "step",
            "prepare",
            "--input",
            file or ROOT / "examples/Z.fasta",
            "--mode",
            mode,
            "--out-dir",
            tmp,
            *extra,
        )["directory"]
    )


@pytest.mark.parametrize("mode", ["direct", "weighted"])
def test_zero_and_history(tmp_path, mode):
    root = tmp_path / "out"
    p = start(root, mode)
    note = p / "notes.txt"
    note.write_text("keep")
    prior = []
    assert len(snap(p)) == 3
    for rev, stage in enumerate(["aggregate", "write"], 2):
        prior.append(c.sha(p / "run.json"))
        r = act("step", stage, "--source", p)
        assert r["revision"] == rev and r["files"] == rev + 1
        assert mc.load_run(p)["history"] == prior
    for wrong in ["predict", "encode"]:
        expect(12, "step", wrong, "--source", p)
        expect(12, "verify", "--scope", wrong, "--source", p)
    expect(12, "step", "write", "--source", p)
    assert act("step", "write", "--source", p, "--replace")["files"] == 4
    assert act("step", "aggregate", "--source", p, "--replace")["files"] == 3
    assert not (p / c.CSV).exists()
    expect(12, "verify", "--scope", "write", "--source", p)
    assert act("verify", "--source", p)["flow_status"] == "INCOMPLETE"
    assert note.read_text() == "keep"
    assert act("step", "prepare", "--source", p, "--replace")["files"] == 2
    assert not (p / c.JSONL).exists()


@pytest.mark.parametrize("mode", ["direct", "weighted"])
def test_zero_formal_recompute(tmp_path, mode):
    args = ["run", "--input", ROOT / "examples/Z.fasta", "--mode", mode, "--out-dir", tmp_path]
    p = Path(act(*args)["directory"])
    assert len(snap(p)) == 3
    expect(12, "step", "write", "--source", p, "--replace")
    expect(12, "run", "--source", p, "--from-stage", "write", "--out-dir", tmp_path)
    route = ["run", "--source", p, "--from-stage", "aggregate", "--out-dir", tmp_path]
    before = snap(p)
    r = Path(act(*route, "--export", "record-results")["directory"])
    assert len(snap(r)) == 4 and snap(p) == before
    assert not (r / c.MAP).samefile(p / c.MAP)
    before = snap(r)
    new = Path(
        act("run", "--source", r, "--from-stage", "write", "--out-dir", tmp_path)["directory"]
    )
    assert snap(r) == before and len(snap(new)) == 3 and not (new / c.JSONL).exists()
    assert mc.load_run(new)["source_run_id"] == r.name
    act("verify", "--source", new)
    (r / c.JSONL).unlink()
    expect(20, "run", "--source", r, "--from-stage", "write", "--out-dir", tmp_path)
    (r / "run.json").unlink()
    expect(21, "run", "--source", r, "--from-stage", "write", "--out-dir", tmp_path)


@pytest.mark.parametrize("mode", ["direct", "weighted"])
def test_migration_and_hidden_changes(tmp_path, mode):
    f = tmp_path / "original"
    raw = (ROOT / "examples/Q0.fastq").read_bytes()
    f.write_bytes(raw)
    p = start(tmp_path, mode, f)
    state = mc.load_run(p)
    state["prepare"]["input_path"] = os.path.relpath(f, p)
    state.pop("actual_path")
    assert pipeline.locate(p, state) == f
    copy = tmp_path / "copy"
    copy.write_bytes(raw)
    assert pipeline.locate(p, state, copy) == copy
    assert list(pipeline.iter_units(copy, p, state))
    bad = tmp_path / "notfound"
    expect(10, "verify", "--source", p, "--input", bad)
    expect(10, "step", "prepare", "--source", p, "--replace", "--input", bad)
    copy.write_bytes(raw.replace(b"!", b"?", 1))
    expect(20, "verify", "--source", p, "--input", copy)
    expect(20, "step", "encode", "--source", p, "--input", copy)
    stat = f.stat()
    f.write_bytes(copy.read_bytes())
    os.utime(f, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    with pytest.raises(c.Error, match="Second pass"):
        list(pipeline.iter_units(f, p, state))
    f.write_bytes(gzip.compress(raw, mtime=1))
    r = start(tmp_path, mode, f)
    copy.write_bytes(gzip.compress(raw, mtime=2))
    expect(20, "step", "prepare", "--source", r, "--replace", "--input", copy)
    assert act("verify", "--source", r)["revision"] == 1


def test_tail_and_skipped_identity(tmp_path):
    f = tmp_path / "raw"
    f.write_text(">bad\nA\n>a\n" + "G" * 600 + "\n>b\nNN\n")
    p = start(tmp_path, "weighted", f, "--export", "fragments")
    assert (p / c.FRAG).exists()
    old = mc.load_run(p)
    f.write_bytes(f.read_bytes().replace(b"NN", b"NC"))
    with pytest.raises(c.Error, match="Record or unit"):
        list(pipeline.iter_units(f, p, old))
    expect(20, "step", "prepare", "--source", p, "--replace")
    assert (p / c.FRAG).exists()
    f.write_bytes(f.read_bytes().replace(b"NC", b"NN"))
    act("step", "prepare", "--source", p, "--replace")
    assert not (p / c.FRAG).exists()


def test_transaction_rollback_and_journal(tmp_path, monkeypatch):
    p = start(tmp_path)
    act("step", "aggregate", "--source", p)
    act("step", "write", "--source", p)
    before = snap(p)
    original = Path.rename
    hit = []

    def fail_once(src, target):
        if not hit and src.name == "run.json" and src.parent != p:
            hit.append(str(src))
            raise OSError(errno.EIO, "commit interruption")
        return original(src, target)

    monkeypatch.setattr(Path, "rename", fail_once)
    with pytest.raises(OSError):
        act("step", "aggregate", "--source", p, "--replace")
    assert hit and snap(p) == before
    (p / ".committing").write_text("{}")
    expect(20, "verify", "--source", p)
    expect(20, "step", "write", "--source", p, "--replace")


def test_workspace_concurrency(tmp_path):
    p = start(tmp_path)

    # Separate interpreter, different file descriptor, immediate non-blocking request.
    def call(*args):
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts/cli.py"), *args, "--source", p],
            capture_output=True,
            timeout=15,
        ).returncode

    with c.lock(p, False):
        assert call("verify") == 0
        assert call("step", "aggregate") == 40
    with c.lock(p, True):
        assert call("verify") == 40
        assert call("step", "aggregate") == 40
        assert call("step", "prepare", "--replace") == 40
        assert act("verify", "--source", start(tmp_path))["files"] == 2


def test_error_codes_and_sampling(tmp_path, monkeypatch):
    assert set(c.CODES) == {0, 1, 2, 10, 11, 12, 20, 21, 30, 31, 32, 40}
    for error, code in [
        (RuntimeError(), 1),
        (MemoryError(), 31),
        (OSError(errno.ENOSPC, "x"), 31),
        (OSError(errno.EIO, "x"), 32),
        (c.Error(30, "x"), 30),
    ]:
        assert c.error_code(error) == code
    with pytest.raises(c.Error) as err:
        c.space(tmp_path, 2**100)
    assert err.value.code == 31
    values = iter(["no device", "12, 500", "unavailable"])
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **k: next(values))
    probe = c.Progress()
    for _ in range(3):
        probe._sample()
    assert probe.peaks["vram_MiB"] == 500 and probe.recent["gpu_pct"] is None


def test_reject_reserved_names_and_conflicting_setup(tmp_path):
    p = start(tmp_path)
    (p / c.JSONL).write_text("user")
    expect(12, "step", "aggregate", "--source", p)
    assert (p / c.JSONL).read_text() == "user"
    bogus = tmp_path / "bad.json"
    bogus.write_text('{"input_sha256": "other"}')
    expect(11, "verify", "--source", p, "--config", bogus)
    expect(
        12,
        "step",
        "prepare",
        "--mode",
        "weighted",
        "--input",
        ROOT / "examples/Z.fasta",
        "--out-dir",
        p,
    )


@pytest.mark.parametrize("mode,counts", [("direct", (6, 6, 3)), ("weighted", (6, 7, 5))])
def test_prepared_counts(tmp_path, mode, counts):
    run = act("step", "prepare", "--input", ROOT / "examples/T6.fasta",
              "--mode", mode, "--out-dir", tmp_path)
    assert (run["record_count"], run["map_count"], run["unit_count"]) == counts


def test_zero_repeat_and_read_only_verify(tmp_path):
    source = ROOT / "examples/Z.fasta"
    seen = {}
    for _ in range(2):
        run = act("run", "--input", source, "--mode", "weighted", "--out-dir", tmp_path)
        path = Path(run["directory"])
        before = snap(path)
        assert run["unit_count"] == 0 and run["flow_status"] == "COMPLETE"
        assert set(before) == {"run.json", c.CSV, c.MAP}
        result = act("verify", "--source", path, "--input", source)
        assert result["external_input"] and result["verified"] == "all"
        assert snap(path) == before
        with (path / c.CSV).open(encoding="utf-8-sig", newline="") as stream:
            assert [len(row) for row in csv.reader(stream)] == [38, 38, 38]
        seen[run["run_id"]] = (path / c.CSV).read_bytes()
    assert len(seen) == 2 and len(set(seen.values())) == 1


def test_read_only_summary(tmp_path):
    source = ROOT / "examples/Z.fasta"
    path = Path(act("run", "--input", source, "--mode", "direct",
                    "--out-dir", tmp_path)["directory"])
    before = snap(path)
    cmd = [sys.executable, ROOT / "tools/check_run.py", "--source", path, "--input", source]
    summary = c.strict_json(subprocess.check_output(cmd, text=True))
    assert summary["verified"] and not summary["has_valid_stage2"]
    assert [summary[k] for k in "RMNGV"] == [2, 2, 0, 0, 0]
    assert snap(path) == before
    with (path / c.CSV).open("ab") as stream:
        stream.write(b"!")
    assert subprocess.run(cmd).returncode == 20
