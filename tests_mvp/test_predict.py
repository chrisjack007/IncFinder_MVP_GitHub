"""Contract of the public command. All fixtures are model-free."""
import hashlib
import json
from pathlib import Path

import pytest

from incfinder import installation, models, pipeline
from incfinder.__main__ import predict_main


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(installation, "ROOT", tmp_path)
    monkeypatch.setattr(installation, "CFG", tmp_path / "config")
    installation.CFG.mkdir()
    source = tmp_path / "short.fa"
    source.write_bytes(b">a\nACGT\n>b\n" + b"N" * 220 + b"\n")
    return ["--input", str(source)]


def success(args, root, capsys, mode="weighted"):
    assert predict_main(["predict", *args]) == 0
    folder, = root.glob(f"short_{mode}_*")
    receipt = root / "receipts" / (folder.name + ".sha256")
    stdout = capsys.readouterr().out
    assert str(folder / pipeline.TABLE) in stdout and str(receipt) in stdout
    report = pipeline.verify(folder, Path(args[1]), receipt)
    assert report["counts"]["N"] == 0 and report["counts"]["R"] == 2
    return json.loads((folder / "run.json").read_bytes())


def test_public_defaults_and_overrides(project, tmp_path, capsys):
    default = success(project, tmp_path / "outputs", capsys)
    assert default["settings"] == dict(device="cuda", batch_size=1, threads=4, rf_block=512,
                                       max_batch_bases=10112, config_sha256=None)
    path = installation.CFG / "local.json"
    path.write_text('{"device":"cpu","run_root":"local","threads":2,"rf_block":17}')
    saved = success(project, tmp_path / "local", capsys)
    assert saved["settings"]["device"] == "cpu"
    assert saved["settings"]["threads"] == 2 and saved["settings"]["rf_block"] == 17
    assert saved["settings"]["config_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    Path("private.json").write_text('{"device":"cuda","run_root":"other"}')
    direct = success([*project, "--config", "private.json", "--device", "cpu",
                      "--mode", "direct", "--out-dir", "chosen", "--batch-size", "1"],
                     tmp_path / "chosen", capsys, "direct")
    assert direct["mode"] == "direct" and direct["settings"]["device"] == "cpu"
    assert direct["settings"]["threads"] == 4 and not Path("other").exists()


@pytest.mark.parametrize("raw", [
    '{"batch_size":2}', '{"device":"auto"}', '{"threads":false}', '{"max_batch_bases":1}',
    '{"rf_dir":"rf"}', '{"unexpected":1}', '{"device":"cpu","device":"cuda"}',
])
def test_reject_unsupported_settings(project, raw):
    (installation.CFG / "local.json").write_text(raw)
    assert predict_main(["predict", *project]) == 11
    assert not Path("outputs").exists()


def test_registered_layout_required_before_model_import(project, monkeypatch):
    Path(project[1]).write_bytes(b">eligible\n" + b"A" * 200 + b"\n")
    monkeypatch.setattr(models, "load_encoder", lambda *a: pytest.fail("no encoder allowed"))
    monkeypatch.setattr(models, "predict", lambda *a: pytest.fail("no RF allowed"))
    assert predict_main(["predict", *project]) == 11
    assert not list(Path("outputs").rglob("run.json"))


def test_delivery_matches_rebuild(monkeypatch):
    # Read public manifests only. No external model path or weight file is accessed.
    cfg = Path(__file__).resolve().parents[1] / "config"
    monkeypatch.setattr(installation, "CFG", cfg)
    sentry = object()
    def checked(config, stage):
        assert stage == "all"
        return sentry
    monkeypatch.setattr(installation, "verified_assets", checked)
    assert models.registered_files({}) is sentry
    monkeypatch.setattr(installation, "thresholds", lambda: [0.0] * 21)
    with pytest.raises(installation.Error, match="Threshold mismatch"):
        models.registered_files({})


@pytest.mark.parametrize("option,value", [("--batch-size", "2"), ("--device", "auto"),
                                          ("--mode", "default"), ("--from-stage", "encode")])
def test_no_silent_option_fallback(project, option, value):
    with pytest.raises(SystemExit) as error:
        predict_main(["predict", *project, option, value])
    assert error.value.code == 2 and not Path("outputs").exists()


def test_prevent_public_result_mutation(project, tmp_path, capsys):
    previous = success(project, tmp_path / "outputs", capsys)
    root = tmp_path / "outputs" / previous["run_id"]
    assert predict_main(["predict", *project, "--out-dir", str(root / "new")]) == 12
    assert not (root / "new").exists()


def test_invalid_input_never_published(project):
    Path(project[1]).write_bytes(b"@wrong\nAAA\n+\n!\n")
    assert predict_main(["predict", *project]) == 10
    assert not list(Path("outputs").rglob(pipeline.TABLE))
    assert not (Path("outputs") / "receipts").exists()


@pytest.mark.parametrize("directory", ["models/ntv3", "models/rf/sub", "vendor/ntv3"])
def test_protect_model_layout(project, directory):
    assert predict_main(["predict", *project, "--out-dir", directory]) == 12
    assert not Path(directory).exists()
    (installation.CFG / "local.json").write_text(json.dumps({"run_root": directory}))
    assert predict_main(["predict", *project]) == 12
    assert not Path(directory).exists()


def test_older_project_rejected_before_writing(project):
    (installation.CFG / "model_delivery.json").write_text("{}")
    assert predict_main(["predict", *project]) == 11
    assert not Path("outputs").exists()


def test_long_header_survives_verification(project, tmp_path, capsys):
    import csv
    previous = csv.field_size_limit()
    title = "x" * 131073
    Path(project[1]).write_text(">" + title + "\nA\n>other\nN\n")
    try:
        success(project, tmp_path / "outputs", capsys)
        assert csv.field_size_limit() == previous
        csv.field_size_limit(len(title))
        table, = (tmp_path / "outputs").glob("short_weighted_*/sequence_results.csv")
        with table.open(encoding="utf-8-sig", newline="") as stream:
            assert next(csv.DictReader(stream))["header"] == title
    finally:
        csv.field_size_limit(previous)
