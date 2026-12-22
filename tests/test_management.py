"""Command grammar, stage controls, data protection and fault injection."""

import errno
import gzip
import os
import subprocess
import sys
from pathlib import Path

import cli
import common as c
import mode_control as mc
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
    assert mc.locate(p, state) == f
    copy = tmp_path / "copy"
    copy.write_bytes(raw)
    assert mc.locate(p, state, copy) == copy
    assert list(mc.iter_units(copy, p, state))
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
        list(mc.iter_units(f, p, state))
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
        list(mc.iter_units(f, p, old))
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


@pytest.mark.parametrize("saved, override, chosen", [
    (None, None, "cuda"),
    ("cpu", None, "cpu"),
    ("cuda", "cpu", "cpu"),
    ("cpu", "cuda", "cuda"),
])
def test_device_priority(tmp_path, monkeypatch, saved, override, chosen):
    monkeypatch.setattr(c, "CFG", tmp_path)
    if saved is not None:
        (tmp_path / "local.json").write_text('{"device":"' + saved + '"}', encoding="utf-8")
    argv = ["run", "--input", "x.fa", "--mode", "direct"]
    if override is not None:
        argv.extend(["--device", override])
    cfg = c.config(cli.parse(argv))
    assert cfg["device"] == chosen
    assert cfg["config_source"]["overrides"] == (["device"] if override else [])


def test_cuda_missing_stops_encoding(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import encode_ntv3 as enc
    cuda = SimpleNamespace(is_available=lambda: False)
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(cuda=cuda))
    monkeypatch.setattr(enc, "verify_encoder", lambda cfg: {})
    monitor = SimpleNamespace(begin=lambda *args: None)
    with pytest.raises(c.Error, match="--device cpu") as caught:
        enc.save_features(tmp_path, iter(()), 1, {"device": "cuda"}, {}, monitor)
    assert caught.value.code == 11
    assert not list(tmp_path.iterdir())


def test_resume_respects_recorded_device():
    plan = dict(device="cpu", batch_size=1, max_batch_bases=10112, threads=4, rf_block=512)
    run = dict(plan=plan, definitions=mc.rules(), environment=mc.versions(), elapsed_s=0)
    mc.resume_plan(run, plan.copy())
    with pytest.raises(c.Error, match="Plan conflict") as caught:
        mc.resume_plan(run, dict(plan, device="cuda"))
    assert caught.value.code == 12


def test_predict_entry(tmp_path, monkeypatch):
    monkeypatch.setattr(c, "CFG", tmp_path)
    args = cli.parse(["predict", "--input", "T6.fasta"], installed=True)
    assert args.mode == "weighted" and c.config(args)["device"] == "cuda"
    with pytest.raises(SystemExit) as err:
        cli.parse(["run", "--input", "T6.fasta"])
    assert err.value.code == 2
    for flags in ([], ["--input", "a", "--batch-size", "0"], ["--input", "a", "--source", "b"]):
        with pytest.raises(SystemExit) as err:
            cli.parse(["predict", *flags], installed=True)
        assert err.value.code == 2


def test_predict_named_id(tmp_path):
    suffix = "20261222T000000Z-W-01234567-89ab-4cde-a123-456789abcdef"
    assert mc.named_id("目录/文件.fa.gz", "weighted", suffix) == "文件_weighted_" + suffix
    name = mc.named_id("中文" * 80 + ".fasta.gz", "direct", suffix)
    assert len(name.encode()) <= 255 and name.endswith("_direct_" + suffix)
    assert "/" not in name and "\ufffd" not in name
    first = mc.allocate(tmp_path, "weighted", False, "Q0.fasta")
    second = mc.allocate(tmp_path, "weighted", False, "Q0.fastq")
    assert first != second and first.is_dir() and second.is_dir()


def test_predict_config_and_resume(tmp_path, monkeypatch):
    monkeypatch.setattr(c, "CFG", ROOT / "config")
    custom = tmp_path / "自选结果"
    config = tmp_path / "local.json"
    config.write_text(c.compact(dict(run_root=str(custom), device="cpu")), encoding="utf-8")
    base = ["predict", "--input", str(ROOT / "examples/Z.fasta"), "--config", str(config)]
    options = cli.parse(base, installed=True)
    original = mc.writer.publish_csv
    monkeypatch.setattr(mc.writer, "publish_csv", None)
    with c.Progress() as monitor, pytest.raises(TypeError):
        mc.dispatch(options, c.config(options), monitor)
    work, = (custom / ".work").iterdir()
    assert not (custom / work.name).exists() and (work / "failure.json").is_file()
    monkeypatch.setattr(mc.writer, "publish_csv", original)
    args = cli.parse(["resume", "--source", str(work)])
    with c.Progress() as monitor:
        result = mc.dispatch(args, c.config(args), monitor)
    target = custom / work.name
    assert Path(result["directory"]) == target and result["files"] == 3
    record = mc.load_run(target)
    assert record["plan"]["device"] == "cpu" and record["run_id"] == target.name
    assert record["flow_status"] == "COMPLETE" and not work.exists()
    args = cli.parse(base + ["--out-dir", str(tmp_path), "--mode", "direct"], installed=True)
    with c.Progress() as monitor:
        result = mc.dispatch(args, c.config(args), monitor)
    assert Path(result["directory"]).parent == tmp_path and result["mode"] == "direct"
