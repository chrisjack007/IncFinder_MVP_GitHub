"""PUB v2: exercise only inert bytes, miniature RF fixtures and local checks."""
import json
import os
import shutil
from pathlib import Path

import pytest

import model_registry as registry
from test_installer import (
    assert_active, c, local, mi, populate, put, result, snapshot, tiny, transfer,
)


def receipt_path(row):
    return c.ROOT / ".install/receipts" / (row["install_id"] + ".json")


def check(capsys, code, *expected, args=()):
    before = snapshot(c.ROOT)
    capsys.readouterr()
    assert mi.main([*args, "--check"]) == code
    captured = capsys.readouterr()
    print("check", code, captured.out.splitlines()[-1], captured.err.strip())
    assert all(value in captured.out for value in expected), captured.out
    assert snapshot(c.ROOT) == before


def test_f01_complete_requires_local_registration(tiny, capsys):
    populate(tiny.source)
    check(capsys, 1, "integrity=complete", "compatibility=compatible",
          "registration=unregistered", "readiness=not_ready")
    with pytest.raises(c.Error):
        registry.verified_assets({}, "encode")
    result("--offline")
    check(capsys, 0, "integrity=complete", "compatibility=compatible",
          "registration=registered", "readiness=ready")
    assert_active()


def test_mapping_by_path_not_input_order(tiny):
    expected = [item["path"] for item in registry.delivery()[0]["files"]]
    tiny.assets["files"].reverse()
    tiny.plan["sources"] = dict(reversed(tiny.plan["sources"].items()))
    tiny.pin()
    rec = result("--offline", tiny.source)
    assert [item["path"] for item in rec["items"]] == ["config/thresholds.tsv", *expected]
    assert [item["source_id"] for item in rec["items"]] == (
        ["project"] + ["ntv3"] * 7 + ["vendor"] * 4 + ["rf"] * 2)
    assert_active()


@pytest.mark.parametrize("case", ["duplicate_path", "duplicate_key", "extra", "float", "missing",
                                  "old", "unsigned", "tag", "vendor_mode", "repository", "escape"])
def test_invalid_definitions(tiny, case):
    data = tiny.plan
    if case == "duplicate_path":
        tiny.assets["files"].append(tiny.assets["files"][0])
    if case == "extra":
        data["files"] = []
    if case == "float":
        data["schema"] = 2.0
    if case == "missing":
        data["sources"]["ntv3"].pop("license_ref")
    if case == "old":
        data["schema"] = 1
    if case == "tag":
        data["sources"]["rf"]["tag"] = "latest"
    if case == "vendor_mode":
        data["sources"]["vendor"]["acquisition"] = "official_download"
    if case == "repository":
        data["sources"]["ntv3"]["repository"] = "unknown/example"
    if case == "escape":
        tiny.assets["files"][0]["path"] = "models/rf/../rf/stage1.joblib"
    tiny.pin()
    f = c.CFG / "model_delivery.json"
    if case == "unsigned":
        f.write_bytes(f.read_bytes() + b"\n")
    if case == "duplicate_key":
        f.write_text('{"schema":2,' + f.read_text()[1:])
        original_digest = registry.DELIVERY
        # Even a pinned miniature distribution must reject a repeated JSON key.
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(registry, "DELIVERY", c.sha(f))
            assert result(code=1)["phase"] == "setup"
        assert registry.DELIVERY == original_digest
    else:
        assert result(code=1)["phase"] == "setup"


@pytest.mark.parametrize("kind", ["missing", "changed", "link"])
@pytest.mark.parametrize("mode", ["default", "bare", "same", "source"])
def test_code_never_fetched(tiny, kind, mode):
    if mode != "source":
        populate(tiny.source)
    base = tiny.source if mode == "source" else c.ROOT
    f = base / "vendor/ntv3/tokenization_ntv3.py"
    original = f.read_bytes()
    f.unlink()
    if kind == "changed":
        f.write_bytes(b"!" * len(original))
    if kind == "link":
        f.symlink_to(base / "vendor/ntv3/__init__.py")
    args = {"default": [], "bare": ["--offline"], "same": ["--offline", c.ROOT],
            "source": ["--offline", tiny.source]}[mode]
    old = snapshot(tiny.source)
    rec = result(*args, code=1)
    assert rec["network_bytes"] == rec["copied_bytes"] == 0
    assert set(rec["access"].values()) == {"not_attempted"}
    assert snapshot(tiny.source) == old
    assert registry.VENDOR_REVISION in rec["error"]["reason"] and f.name in rec["error"]["reason"]


def test_ntv3_missing_no_network(tiny):
    populate(tiny.source)
    (c.ROOT / "models/ntv3/config.json").unlink()
    (c.ROOT / "models/rf/stage1.joblib").unlink()
    rec = result(code=1)
    assert "config.json" in rec["error"]["reason"]
    assert set(rec["access"].values()) == {"not_attempted"}


@pytest.mark.parametrize("group", ["vendor", "ntv3"])
def test_no_http_source_for_disabled_groups(tiny, group):
    with pytest.raises(c.Error):
        mi.url_for(tiny.plan["sources"][group], "config.json")


@pytest.mark.parametrize("field", ["schema", "layout", "licence", "access", "action", "bytes"])
def test_cannot_inherit_or_forge_receipt(tiny, capsys, field):
    row = result("--offline", tiny.source)
    if field == "schema":
        row["schema"] = 1
    if field == "layout":
        row["layout_id"] = "0" * 64
    if field == "licence":
        row["licence"]["sources"]["vendor"]["acquisition"] = "official_download"
    if field == "access":
        row["access"]["vendor"] = "success"
    if field == "action":
        row["items"][8]["action"] = "downloaded"
    if field == "bytes":
        row["network_bytes"] = 5
    put(receipt_path(row), row)
    check(capsys, 1, "integrity=complete", "registration=unregistered")
    with pytest.raises(c.Error):
        registry.verified_assets({}, "predict")


@pytest.mark.parametrize("boundary", ["host", "user", "project"])
def test_private_layout_boundary(tiny, monkeypatch, capsys, boundary):
    cfg = {k: str(tiny.source / v) for k, v in c.MODEL_DIRS.items()}
    put(c.CFG / "local.json", cfg)
    old_files = snapshot(tiny.source)
    first = result("--offline")
    if boundary == "host":
        original = Path.read_text
        machine = Path("/etc/machine-id")
        other = "a" * 32 if original(machine).strip() != "a" * 32 else "b" * 32
        monkeypatch.setattr(Path, "read_text", lambda p, *a, **k:
                            other if p == machine else original(p, *a, **k))
    elif boundary == "user":
        old_uid = os.geteuid()
        monkeypatch.setattr(os, "geteuid", lambda: old_uid + 1)
    else:
        new = c.ROOT.parent / "second independent project"
        shutil.copytree(c.ROOT, new)
        monkeypatch.setattr(c, "ROOT", new)
        monkeypatch.setattr(c, "CFG", new / "config")
    check(capsys, 1, "registration=unregistered", "readiness=not_ready")
    with pytest.raises(c.Error):
        registry.verified_assets(cfg, "encode")
    second = result("--offline")
    assert first["install_id"] != second["install_id"]
    assert first["layout_id"] != second["layout_id"]
    assert "resumed_from" not in second
    assert snapshot(tiny.source) == old_files
    assert_active(cfg)


def test_check_compatibility_and_integrity_are_distinct(tiny, monkeypatch, capsys):
    result("--offline", tiny.source)
    version = c.metadata.version
    monkeypatch.setattr(c.metadata, "version", lambda k: "0.0" if k == "joblib" else version(k))
    check(capsys, 1, "integrity=complete", "compatibility=incompatible", "readiness=not_ready")
    with pytest.raises(c.Error):
        registry.verified_assets({}, "predict")


@pytest.mark.parametrize("target,stage", [
    ("config/thresholds.tsv", "encode"), ("config/thresholds.tsv", "predict"),
    ("vendor/ntv3/__init__.py", "encode"), ("models/ntv3/model.safetensors", "encode"),
    ("models/rf/stage2.joblib", "predict"), ("config/model_delivery.json", "predict"),
])
def test_recheck_after_registration(tiny, capsys, target, stage):
    result("--offline", tiny.source)
    f = c.ROOT / target
    f.write_bytes(b"!" * f.stat().st_size)
    check(capsys, 1, "readiness=not_ready")
    with pytest.raises(c.Error):
        registry.verified_assets({}, stage)


@pytest.mark.parametrize("args", [["--token", "private-example"], ["--check=private-example"],
                                  ["--offline", "https://example.invalid/?private-example"],
                                  ["--config", "https://example.invalid/?private-example"]])
def test_invalid_args_do_not_echo_secrets(tiny, capsys, args):
    before = snapshot(c.ROOT)
    with pytest.raises(SystemExit) as exc:
        mi.main(args)
    assert exc.value.code == 2
    assert "private-example" not in capsys.readouterr().err
    assert snapshot(c.ROOT) == before


def test_http_failure_before_first_byte(tiny, local, monkeypatch):
    def refused(url, headers):
        raise OSError("private-example")
    monkeypatch.setattr(transfer, "_open", refused)
    rec = result(code=1)
    assert rec["access"] == {"ntv3": "not_attempted", "vendor": "not_attempted", "rf": "failed"}
    assert rec["network_bytes"] == 0 and "private-example" not in json.dumps(rec)


def test_cached_parts_do_not_count_as_online_access(tiny, local, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(mi, "save_receipt", lambda row: (_ for _ in ()).throw(OSError()))
        assert mi.main([]) == 1
    local.requests.clear()
    success = result()
    assert not local.requests and success["network_bytes"] == 0
    assert set(success["access"].values()) == {"not_attempted"}
    assert "resumed_from" in success


def test_failed_journal_binding(tiny, local):
    local.fault = "stage2.joblib.part-022"
    row = result(code=1)
    row["request_sha256"] = "0" * 64
    put(receipt_path(row), row)
    local.requests.clear()
    assert not result(code=1).get("resumed_from")
    assert not local.requests


@pytest.mark.parametrize("failure", ["reorder", "dropped", "wrong_size"])
def test_rf_part_integrity(tiny, local, failure):
    hashes = tiny.plan["sources"]["rf"]["multipart"]["sha256"]
    if failure == "reorder":
        hashes[0], hashes[1] = hashes[1], hashes[0]
    elif failure == "dropped":
        hashes.pop()
    else:
        local.fault = "stage2.joblib.part-022"
    tiny.pin()
    failed = result(code=1)
    assert not failed["activated"]
    with pytest.raises(c.Error):
        registry.verified_assets({}, "predict")
    if failure == "dropped":
        assert not local.requests and failed["phase"] == "setup"
    else:
        assert failed["phase"] == "acquire" and not registry.registered(c.model_dirs({}))

@pytest.mark.parametrize("key", ["nt_dir", "rf_dir", "vendor_dir"])
def test_config_rejects_signed_url_before_recording_layout(tiny, capsys, key):
    values = dict(c.MODEL_DIRS)
    values[key] = "https://example.invalid/assets?private-example"
    put(c.CFG / "local.json", values)
    rec = result("--offline", tiny.source, code=1)
    captured = capsys.readouterr()
    assert "private-example" not in captured.out + captured.err + json.dumps(rec)
    assert "location" not in rec and not rec["copied_bytes"]
    assert not (c.ROOT / "https:").exists()
