"""Isolated miniature distributions. The real review pin and external assets stay untouched."""
import itertools
import json
import os
import shutil
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.request import ProxyHandler, build_opener

import pytest

import common as c
import model_registry as registry

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import model_install as mi
import transfer


def put(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def snapshot(folder):
    return {str(f.relative_to(folder)): (f.lstat().st_mtime_ns, c.sha(f) if not f.is_symlink() and f.is_file() else None)
            for f in folder.rglob("*")}


def records():
    return [c.read_json(p) for p in (c.ROOT / ".install/receipts").glob("*.json")]


def result(*args, code=0):
    before = {r["install_id"] for r in records()}
    assert mi.main(list(map(str, args))) == code
    new = [r for r in records() if r["install_id"] not in before]
    assert len(new) == 1
    row = new[0]
    assert row["activated"] is (code == 0)
    assert row["started_at"] <= row["ended_at"]
    print("receipt", c.compact(row))
    return row


@pytest.fixture
def tiny(tmp_path, monkeypatch):
    work = tmp_path / "demo root"
    source = tmp_path / "offline tree"
    work.mkdir()
    shutil.copytree(ROOT / "config", work / "config",
                    ignore=shutil.ignore_patterns("local*.json", "shared*.json", "private*.json"))
    monkeypatch.setattr(c, "ROOT", work)
    monkeypatch.setattr(c, "CFG", work / "config")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(transfer, "_open", lambda *a: pytest.fail("unexpected network request"))
    manifest = c.read_json(c.CFG / "model_delivery.json")
    assets = c.read_json(c.CFG / "assets.json")
    # Materialize inert local bytes for all assets. Only RF attachments may reach the loopback server.
    blobs = {}
    multipart = manifest["sources"]["rf"]["multipart"]
    part_size = len(b"stage2.joblib.part-001") * 2
    monkeypatch.setattr(registry, "PART_BYTES", part_size)
    multipart.update(part_bytes=part_size, sha256=[])
    for row in assets["files"]:
        if row["path"] == "config/thresholds.tsv":
            continue
        path = source / row["path"]
        name = path.name
        body = ("test-only/" + name).encode()
        if name == multipart["file"]:
            body = b""
            for ordinal in range(1, 23):
                part_name = f"{name}.part-{ordinal:03d}"
                chunk = part_name.encode() * (2 if ordinal < 22 else 1)
                blobs[part_name] = chunk
                multipart["sha256"].append(c.digest(chunk))
                body += chunk
        elif name == "stage1.joblib":
            blobs[name] = body
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        row.update(size_bytes=len(body), sha256=c.digest(body))

    def pin():
        put(c.CFG / "assets.json", assets)
        manifest["assets_sha256"] = c.sha(c.CFG / "assets.json")
        monkeypatch.setattr(c, "MANIFEST", manifest["assets_sha256"])
        put(c.CFG / "model_delivery.json", manifest)
        monkeypatch.setattr(registry, "DELIVERY", c.sha(c.CFG / "model_delivery.json"))

    pin()
    return SimpleNamespace(work=work, source=source, blobs=blobs, plan=manifest, assets=assets, pin=pin)


def populate(folder):
    for rel in c.MODEL_DIRS.values():
        shutil.copytree(folder / rel, c.ROOT / rel)


def assert_active(cfg=None):
    assert len(registry.verified_assets(cfg or {}, "encode")) == 11
    assert len(registry.verified_assets(cfg or {}, "predict")) == 3


@pytest.mark.parametrize("explicit,offline,check", list(itertools.product(
    (False, True), ("absent", "bare", "directory"), (False, True))))
def test_matrix(tiny, explicit, offline, check, capsys):
    put(Path("settings.json"), {})
    if offline != "directory" or check:
        populate(tiny.source)
    args = ["--config", "settings.json"] if explicit else []
    if offline != "absent":
        args += ["--offline"] + (["offline tree"] if offline == "directory" else [])
    source = snapshot(tiny.source)
    if check:
        args += ["--check"]
        old = snapshot(c.ROOT)
        if offline == "absent":
            assert mi.main(args) == 1
            report = capsys.readouterr().out
            assert "registration=unregistered" in report and "readiness=not_ready" in report
        else:
            with pytest.raises(SystemExit) as error:
                mi.main(args)
            assert error.value.code == 2
        assert snapshot(c.ROOT) == old
    else:
        receipt = result(*args)
        assert receipt["offline_state"] == offline
        assert receipt["config_source"] == ("explicit" if explicit else "defaults")
        assert receipt["transport"] == {"bare": "existing", "directory": "offline",
                                        "absent": "online"}[offline]
        assert not receipt["network_bytes"]
        assert (receipt["copied_bytes"] > 0) == (offline == "directory")
        assert len(receipt["items"]) == 14 and receipt["schema"] == 2
        assert receipt["access"] == dict.fromkeys(("ntv3", "vendor", "rf"), "not_attempted")
        assert_active()
    assert source == snapshot(tiny.source)


@pytest.mark.parametrize("key,value", [
    ("policy_version", 1), ("redistribute", False), ("files", []),
    ("software_compat", {}), ("source_mapping", {}), ("model_version", "test"),
    ("usage_policy", {}), ("source_id", "vendor"), ("usage_status", "approved"),
])
def test_reject_redundant_fields(tiny, key, value):
    populate(tiny.source)
    target = tiny.plan["sources"]["vendor"] if key in ("usage_policy", "source_id", "usage_status") else tiny.plan
    target[key] = value
    tiny.pin()
    rec = result("--offline", code=1)
    assert rec["phase"] == "setup" and not rec["activated"]
    with pytest.raises(c.Error):
        registry.verified_assets({}, "predict")


@pytest.mark.parametrize("key", ["usage_evidence", "usage_status", "licence", "token", "accept_terms"])
def test_no_private_confirmation_config(tiny, key):
    populate(tiny.source)
    put(c.CFG / "local.json", {key: "not-for-registration"})
    rec = result(code=1)
    assert rec["phase"] == "setup" and "not-for-registration" not in c.compact(rec)


@pytest.mark.parametrize("args", [["--config"], ["--offline", ""], ["--config", ""],
                                  ["--off"], ["--install"], ["--offline", "--offline"],
                                  ["download"], ["--help"], ["-h"], ["--device", "cuda"]])
def test_parse_no_writes(tiny, args):
    old = snapshot(c.ROOT)
    with pytest.raises(SystemExit) as exit_info:
        mi.main(args)
    assert exit_info.value.code == (0 if args[0] in ("-h", "--help") else 2)
    assert old == snapshot(c.ROOT)


def test_setup_paths_and_priority(tiny):
    values = dict(nt_dir="models/local", vendor_dir="another/code", rf_dir="elsewhere/rf")
    put(c.CFG / "local.json", {"nt_dir": "partial"})
    put(Path("relative.json"), values)
    result(code=1)
    rec = result("--config", "relative.json", "--offline", "offline tree")
    assert rec["location"]["models/rf"] == str(c.ROOT / values["rf_dir"])
    args = mi.parse(["--config", "relative.json"])
    assert_active(c.config(args))
    put(c.CFG / "local.json", values)
    assert result("--offline")["config_source"] == "local"
    for invalid in ("absent", "relative.json"):
        put(Path("relative.json"), dict(values, extra=True))
        result("--config", invalid, code=1)
    Path("relative.json").write_text("{")
    result("--config", "relative.json", code=1)
    for value in (None, "", True, "../escaped", "vendor/ntv3", "config"):
        put(Path("relative.json"), dict(values, vendor_dir="vendor/ntv3", nt_dir=value))
        result("--config", "relative.json", code=1)


def test_bare_and_same_destination(tiny):
    populate(tiny.source)
    old = snapshot(c.ROOT / "models")
    previous = result("--offline", tiny.work)
    again = result("--offline")
    assert previous["copied_bytes"] == again["copied_bytes"] == 0
    assert previous["install_id"] != again["install_id"]
    assert snapshot(c.ROOT / "models") == old
    assert_active()


def test_external_reuse(tiny):
    values = {k: str(tiny.source / v) for k, v in c.MODEL_DIRS.items()}
    put(c.CFG / "local.json", values)
    old = snapshot(tiny.source)
    for arg in ([], ["--offline"], ["--offline", tiny.source]):
        rec = result(*arg)
        assert rec["deployment"] == "external"
        assert not rec["network_bytes"] and not rec["copied_bytes"]
    assert old == snapshot(tiny.source)
    assert_active(values)


@pytest.mark.parametrize("name", ["contract.json", "assets.json", "model_delivery.json", "thresholds.tsv"])
def test_config_byte_identity(tiny, name):
    path = c.CFG / name
    path.write_bytes(path.read_bytes() + b" ")
    assert result("--offline", tiny.source, code=1)["phase"] == "setup"


@pytest.mark.parametrize("mutation", ["revision", "order", "size", "path", "compat", "mapping", "schema"])
def test_wrong_definition(tiny, mutation):
    plan = tiny.plan
    if mutation == "revision":
        plan["sources"]["vendor"]["revision"] = "main"
    if mutation == "order":
        plan["sources"]["rf"]["multipart"]["sha256"].pop(5)
    if mutation == "size":
        plan["sources"]["rf"]["multipart"]["part_bytes"] += 1
    if mutation == "path":
        tiny.assets["files"][0]["path"] = "../x"
    if mutation == "compat":
        tiny.assets["schema"] = 30
    if mutation == "mapping":
        plan["sources"]["vendor"]["acquisition"] = "official_download"
    if mutation == "schema":
        plan["schema"] = 30
    tiny.pin()
    assert result(code=1)["phase"] == "setup"


@pytest.mark.parametrize("problem", ["missing", "broken", "link", "outside", "extra", "hardlink", "object"])
def test_offline_unsafe(tiny, tmp_path, problem):
    path = tiny.source / "models/rf/stage1.joblib"
    if problem == "missing":
        path.unlink()
    elif problem == "broken":
        path.write_bytes(b"!" * path.stat().st_size)
    elif problem == "link":
        path.unlink()
        path.symlink_to(tmp_path / "whatever")
    elif problem == "outside":
        (c.ROOT / "models").symlink_to(tiny.source / "models")
    elif problem == "extra":
        path.with_name("untracked").touch()
    elif problem == "hardlink":
        os.link(path, path.with_name("another"))
    else:
        path.unlink()
        path.mkdir()
    snap = snapshot(tiny.source)
    result("--offline", tiny.source, code=1)
    assert snap == snapshot(tiny.source)
    assert not any(r["activated"] for r in records())


def test_foreign_target_preserved(tiny):
    populate(tiny.source)
    path = c.ROOT / "models/rf/stage2.joblib"
    path.write_bytes(b"x" * path.stat().st_size)
    old = snapshot(c.ROOT / "models")
    for args in ([], ["--offline"], ["--offline", tiny.source]):
        result(*args, code=1)
        assert snapshot(c.ROOT / "models") == old
    assert mi.main(["--check"]) == 1


def test_quota(tiny, monkeypatch):
    monkeypatch.setattr(shutil, "disk_usage", lambda _: SimpleNamespace(free=0))
    assert result("--offline", tiny.source, code=1)["phase"] == "preflight"
    assert not (c.ROOT / "models").exists()


def test_real_pins(tmp_path):
    plan, threshold = registry.delivery()
    raw = c.read_json(c.CFG / "model_delivery.json")
    assert set(raw) == {"schema", "assets_sha256", "contract_sha256", "sources"} and raw["schema"] == 2
    assert {k: v["acquisition"] for k, v in raw["sources"].items()} == {
        "ntv3": "official_download", "vendor": "user_provided", "rf": "official_download",
    }
    assert sum(r["size_bytes"] for r in plan["files"]) == 27355546503
    assert threshold["size_bytes"] == 458
    stage = next(row for row in plan["files"] if row["assembly"] == "concat")
    assert len(stage["parts"]) == 22 and stage["size_bytes"] == 22864832025
    for name in ("requirements.txt", "tools/model_install.py", "tools/transfer.py", "scripts/common.py", "scripts/model_registry.py",
                 "config/contract.json", "config/model_delivery.json", "config/assets.json",
                 "config/local.example.json", "config/thresholds.tsv"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, tmp_path / name)
    before = snapshot(tmp_path)
    for args in ([], ["--config", "config/local.example.json"]):
        bundle = subprocess.run([sys.executable, "-B", "tools/model_install.py", *args, "--check"],
                                cwd=tmp_path, text=True, capture_output=True)
        assert bundle.returncode == 1
        assert "readiness=not_ready" in bundle.stdout
        assert before == snapshot(tmp_path)


@pytest.fixture
def local(tiny, monkeypatch):
    for rel in ("models/ntv3", "vendor/ntv3"):
        shutil.copytree(tiny.source / rel, tiny.work / rel)
    state = SimpleNamespace(requests=[], fault=None)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            name = self.path.rsplit("/", 1)[1]
            data = tiny.blobs[name]
            start = int(self.headers.get("Range", "bytes=0-")[6:-1])
            state.requests.append((name, start))
            self.send_response(206 if start else 200)
            self.send_header("Content-Length", str(len(data) - start))
            self.send_header("ETag", '"demo"')
            if start:
                self.send_header("Content-Range", f"bytes {start}-{len(data)-1}/{len(data)}")
            self.end_headers()
            if state.fault == name:
                data = data[:len(data)//2]
            self.wfile.write(data[start:])

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        worker = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        worker.start()
        opener = build_opener(ProxyHandler({}))
        def loopback(url, headers):
            from urllib.request import Request
            base = "https://github.com/chrisjack007/IncFinder_showcase/releases/download/v0.5.0rc2/"
            assert url.startswith(base) and url[len(base):] in tiny.blobs
            req = Request(f"http://127.0.0.1:{server.server_port}/" + url.rsplit("/", 1)[1],
                          headers=headers)
            return opener.open(req, timeout=4)
        monkeypatch.setattr(transfer, "_open", loopback)
        try:
            yield state
        finally:
            server.shutdown()
            worker.join()


def test_loopback_resume(tiny, local):
    local.fault = "stage2.joblib.part-022"
    failure = result(code=1)
    assert failure["status"] == "partial"
    parts = failure["items"][-1]["parts"]
    assert len(parts) == 22
    assert all(x["status"] == "verified" for x in parts[:21])
    assert parts[-1]["received_bytes"] == len(tiny.blobs[local.fault]) // 2
    assert not registry.registered(c.model_dirs({}))
    local.requests.clear()
    local.fault = None
    restored = result()
    assert restored["resumed_from"] == failure["install_id"]
    assert local.requests == [("stage2.joblib.part-022", parts[-1]["received_bytes"])]
    assert restored["network_bytes"] + failure["network_bytes"] == sum(map(len, tiny.blobs.values()))
    assert len(restored["items"][-1]["parts"]) == 22
    assert restored["access"] == {"ntv3": "not_attempted", "vendor": "not_attempted", "rf": "success"}
    assert_active()
    assert result()["network_bytes"] == 0


def test_part_tamper_repair(tiny, local):
    local.fault = "stage2.joblib.part-022"
    result(code=1)
    path = next(tiny.work.rglob("stage2.joblib.part-003"))
    path.write_bytes(b"x" * path.stat().st_size)
    path.with_name("stage2.joblib.part-011").unlink()
    local.requests.clear()
    local.fault = None
    result()
    assert [n for n, _ in local.requests] == ["stage2.joblib.part-003",
                                              "stage2.joblib.part-011", "stage2.joblib.part-022"]
    assert_active()


def test_wrong_final_digest(tiny, local):
    path = "models/rf/stage2.joblib"
    row = next(r for r in tiny.assets["files"] if r["path"] == path)
    row["sha256"] = "1" * 64
    tiny.pin()
    rec = result(code=1)
    parts = rec["items"][-1]["parts"]
    assert len(parts) == 22 and all(p["status"] == "verified" for p in parts)
    assert not (tiny.work / path).exists()


def fail_receipt(record):
    raise OSError("simulated write failure")


def test_c1_reuse_failure(tiny, monkeypatch):
    populate(tiny.source)
    result("--offline")
    before = snapshot(c.ROOT / "models"), snapshot(c.ROOT / ".install/receipts")
    monkeypatch.setattr(mi, "save_receipt", fail_receipt)
    assert mi.main(["--offline"]) == 1
    assert before == (snapshot(c.ROOT / "models"), snapshot(c.ROOT / ".install/receipts"))
    assert_active()


def test_c2_first_failure(tiny, monkeypatch):
    monkeypatch.setattr(mi, "save_receipt", fail_receipt)
    assert mi.main(["--offline", str(tiny.source)]) == 1
    assert records() == []
    assert len(list(c.ROOT.rglob("model.safetensors"))) == 1
    with pytest.raises(c.Error):
        registry.verified_assets({}, "encode")


def test_c3_new_failure_previous_layout(tiny, monkeypatch):
    populate(tiny.source)
    result("--offline")
    old = snapshot(c.ROOT / "models")
    put(Path("next.json"), {k: "next/" + d for k, d in c.MODEL_DIRS.items()})
    with monkeypatch.context() as patch:
        patch.setattr(mi, "save_receipt", fail_receipt)
        assert mi.main(["--offline", str(tiny.source), "--config", "next.json"]) == 1
    assert old == snapshot(c.ROOT / "models")
    assert_active()
    with pytest.raises(c.Error):
        registry.verified_assets(c.read_json(Path("next.json")), "encode")


def test_c4_original_retry(tiny, local, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(mi, "save_receipt", fail_receipt)
        assert mi.main([]) == 1
    previous = c.read_json(next((c.ROOT / ".install/work").glob("*.json")))
    assert len(local.requests) == 23
    assert {name for name, _ in local.requests} == set(tiny.blobs)
    local.requests.clear()
    retry = result()
    assert retry["resumed_from"] == previous["install_id"] != retry["install_id"]
    assert not local.requests and not retry["network_bytes"]
    assert_active()


def test_c5_historical(tiny):
    populate(tiny.source)
    assert not records()
    assert result("--offline")["copied_bytes"] == 0
    assert_active()
    path = c.ROOT / "vendor/ntv3/__init__.py"
    path.write_bytes(b"x" * path.stat().st_size)
    with pytest.raises(c.Error):
        registry.verified_assets({}, "encode")


def test_c6_failed_candidate(tiny, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(mi, "save_receipt", fail_receipt)
        assert mi.main(["--offline", str(tiny.source)]) == 1
    result("--offline", code=1)
    result("--offline", c.ROOT, code=1)
    dirs = {k: str(next((c.ROOT / d / c.CACHE).iterdir())) for k, d in c.MODEL_DIRS.items()}
    put(Path("staging.json"), dirs)
    result("--config", "staging.json", "--offline", code=1)
    with pytest.raises(c.Error):
        registry.verified_assets(dirs, "predict")
    assert not registry.registered(c.model_dirs({}))


def test_c7_read_only(tiny, capsys):
    for populated in (False, True):
        if populated:
            populate(tiny.source)
        before = snapshot(c.ROOT)
        assert mi.main(["--check"]) == 1
        report = capsys.readouterr().out
        assert "registration=unregistered" in report and "readiness=not_ready" in report
        assert before == snapshot(c.ROOT)
        assert not records() and not registry.registered(c.model_dirs({}))
    result("--offline")
    before = snapshot(c.ROOT)
    capsys.readouterr()
    assert mi.main(["--check"]) == 0
    assert "registration=registered" in capsys.readouterr().out
    assert before == snapshot(c.ROOT)


def test_crash_recovery(tiny, monkeypatch):
    # Exit in the critical interval after all renames, before receipt publication.
    def crash(record):
        os._exit(78)
    with monkeypatch.context() as patch:
        patch.setattr(mi, "save_receipt", crash)
        pid = os.fork()
        if not pid:
            os._exit(mi.main(["--offline", str(tiny.source)]))
        assert os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]) == 78
    assert not records()
    assert mi.main(["--check"]) == 1
    result("--offline", code=1)
    result("--offline", c.ROOT, code=1)
    with pytest.raises(c.Error):
        registry.verified_assets({}, "encode")
    restored = result("--offline", tiny.source)
    assert restored["resumed_from"] != restored["install_id"]
    assert_active()


def test_lock(tiny):
    with mi.exclusive(c.ROOT):
        assert mi.main(["--offline", str(tiny.source)]) == 1
    assert not records()
    result("--offline", tiny.source)


def test_bad_receipt(tiny):
    populate(tiny.source)
    rec = result("--offline")
    path = c.ROOT / ".install/receipts" / (rec["install_id"] + ".json")
    for key in ("items", "licence", "model_version", "location", "delivery_sha256", "activated", "access"):
        put(path, {k: v for k, v in rec.items() if k != key})
        with pytest.raises(c.Error):
            registry.verified_assets({}, "encode")
    rec["items"][-1]["actual_sha256"] = "0" * 64
    put(path, rec)
    with pytest.raises(c.Error):
        registry.verified_assets({}, "predict")


def test_orphan_complete_file(tiny, tmp_path):
    body = b"complete-before-rename"
    path = tmp_path / "checkpoint"
    path.with_name("checkpoint.part").write_bytes(body)
    transfer.fetch("https://huggingface.co/test/example", path,
                   {"size_bytes": len(body), "sha256": c.digest(body)}, {"network_bytes": 0})
    assert path.read_bytes() == body


def test_marker_failure(tiny, monkeypatch):
    original = mi.atomic_record

    def stop(path, data):
        if path.name == c.PENDING:
            raise OSError("interrupted marker")
        original(path, data)

    with monkeypatch.context() as patch:
        patch.setattr(mi, "atomic_record", stop)
        result("--offline", tiny.source, code=1)
    assert not registry.registered(c.model_dirs({}))
    result("--offline", tiny.source)
    assert_active()


def test_after_commit(tiny, monkeypatch):
    original = Path.unlink

    def stop(path, *args, **kwargs):
        if path.name == c.PENDING:
            raise OSError("cleanup pending")
        original(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "unlink", stop)
        result("--offline", tiny.source)
    assert_active()
    state = snapshot(c.ROOT)
    assert mi.main(["--check"]) == 0
    assert state == snapshot(c.ROOT)
    result("--offline", tiny.source)
    assert not list(tiny.work.rglob(c.PENDING))
    assert_active()


def test_reject_source_overlap_before_writing(tiny):
    put(c.CFG / "local.json", {k: str(tiny.source / v) for k, v in c.MODEL_DIRS.items()})
    before = snapshot(tiny.work)
    assert mi.main(["--offline", str(tiny.work)]) == 1
    assert snapshot(tiny.work) == before


def test_missing_dir_and_damaged_config(tiny):
    result("--offline", "no-such-directory", code=1)
    put(c.CFG / "local.json", {})
    Path("bad.json").write_text('{"device":"cpu","device":"cuda"}')
    result("--config", "bad.json", code=1)
    result("--config", "not-found", code=1)
    assert not (tiny.work / "models").exists()


def test_project_threshold_change_after_registration(tiny):
    populate(tiny.source)
    result("--offline")
    path = c.CFG / "thresholds.tsv"
    path.write_bytes(b"!" * path.stat().st_size)
    with pytest.raises(c.Error):
        registry.verified_assets({}, "predict")


def test_no_permissions(tiny, monkeypatch):
    original = os.access
    monkeypatch.setattr(os, "access", lambda path, mode: False if path == c.ROOT else original(path, mode))
    assert result("--offline", tiny.source, code=1)["phase"] == "preflight"


def test_incomplete_source_no_network(tiny):
    result("--offline", "missing", code=1)
    populate(tiny.source)
    rec = result("--offline")
    assert rec["network_bytes"] == 0
    empty = Path("empty")
    empty.mkdir()
    result("--offline", empty, code=1)
    assert_active()


def test_same_user_external_scope(tiny):
    settings = {k: str(tiny.work.parent / "shared" / v) for k, v in c.MODEL_DIRS.items()}
    put(Path("shared.json"), settings)
    for extra in (["--offline", "offline tree"], ["--offline"], []):
        rec = result("--config", "shared.json", *extra)
        assert rec["transport"] == ("offline" if len(extra) == 2 else "existing" if extra else "online")
        assert rec["config_source"] == "explicit" and rec["deployment"] == "external"
    assert mi.main(["--config", "shared.json", "--check"]) == 0
    assert_active(settings)
    assert not (tiny.work.parent / "shared" / ".install").exists()


def test_moved_source_no_spurious_resume(tiny, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(mi, "save_receipt", fail_receipt)
        assert mi.main(["--offline", str(tiny.source)]) == 1
    moved = tiny.source.rename("moved")
    rec = result("--offline", moved)
    assert "resumed_from" not in rec
    assert rec["copied_bytes"] > 0


def test_linked_receipts(tiny):
    before = snapshot(tiny.source)
    (c.ROOT / ".install").symlink_to(tiny.source)
    assert mi.main(["--offline", str(tiny.source)]) == 1
    assert snapshot(tiny.source) == before


def test_rerun_after_permission_correction(tiny, monkeypatch):
    original = os.access
    with monkeypatch.context() as patch:
        patch.setattr(os, "access", lambda p, m: False if p.name == "receipts" else original(p, m))
        assert mi.main(["--offline", str(tiny.source)]) == 1
        assert not records()
    assert "resumed_from" not in result("--offline", tiny.source)


@pytest.mark.parametrize("name", ["ntv3", "vendor", "rf"])
def test_invalid_source_never_fetches(tiny, name):
    tiny.plan["sources"][name]["kind"] = "unknown"
    tiny.pin()
    for args in [[], ["--offline"], ["--offline", tiny.source]]:
        rec = result(*args, code=1)
        assert rec["phase"] == "setup" and not rec["network_bytes"] and not rec["copied_bytes"]
        assert not (c.ROOT / "models").exists()


@pytest.mark.parametrize("phase", ["config", "threshold", "acquisition", "missing"])
def test_fix1_directory_before_failure(tiny, monkeypatch, phase):
    options = ["--offline", "missing" if phase == "missing" else "offline tree"]
    expected = str(Path(options[-1]).absolute())
    if phase == "config":
        options += ["--config", "absent.json"]
    elif phase == "threshold":
        (c.CFG / "thresholds.tsv").write_bytes(b"broken")
    elif phase == "acquisition":
        tiny.plan["sources"]["vendor"]["acquisition"] = "official_download"
        tiny.pin()
    old = snapshot(tiny.source)
    if phase != "missing":
        monkeypatch.setattr(mi, "source_tree", lambda *a: pytest.fail("read source before preflight"))
    rec = result(*options, code=1)
    assert rec["offline_state"] == "directory" and rec["source_dir"] == expected
    assert not rec["network_bytes"] and not rec["copied_bytes"]
    assert snapshot(tiny.source) == old


@pytest.mark.parametrize("args", [[], ["--offline"]])
def test_fix1_other_states(tiny, args):
    rec = result(*args, "--config", "absent.json", code=1)
    assert rec["offline_state"] == ("bare" if args else "absent")
    assert rec["source_dir"] is None


def test_fix2_objects(tiny):
    rec = result("--offline", tiny.source)
    assert rec["licence"] == {"sources": tiny.plan["sources"]}
    assert rec["compatibility"] == registry.delivery()[0]["software_compat"]
    assert_active()


@pytest.mark.parametrize("field", [
    "started_at", "ended_at", "phase", "config_source", "config_file", "config_sha256",
    "deployment", "offline_state", "transport", "source_dir", "space", "network_bytes",
    "copied_bytes", "licence", "compatibility", "location", "items", "layout_id",
])
def test_fix2_missing_field(tiny, field):
    rec = result("--offline", tiny.source)
    assert_active()
    del rec[field]
    put(c.ROOT / ".install/receipts" / (rec["install_id"] + ".json"), rec)
    with pytest.raises(c.Error):
        registry.verified_assets({}, "encode")
    with pytest.raises(c.Error):
        registry.verified_assets({}, "predict")


@pytest.mark.parametrize("key,value", [
    ("started_at", "not-utc"), ("started_at", "2026-04-31T00:00:00Z"),
    ("ended_at", "2000-01-01T00:00:00Z"), ("ended_at", "2035-01-01T00:00:00"),
    ("phase", "preflight"), ("schema", True), ("config_source", "local"),
    ("config_source", "other"), ("config_file", "/private/file"), ("config_sha256", "bad"),
    ("deployment", "external"), ("transport", "existing"), ("transport", []),
    ("offline_state", "bare"), ("source_dir", None), ("source_dir", "relative"),
    ("source_dir", "/bad/../source"), ("space", []), ("space", {"1": {}}),
    ("network_bytes", 1), ("copied_bytes", -1), ("copied_bytes", True),
    ("resumed_from", "not-an-id"), ("error", {"reason": "failed"}),
])
def test_fix2_inconsistent_field(tiny, key, value):
    rec = result("--offline", tiny.source)
    rec[key] = value
    put(c.ROOT / ".install/receipts" / (rec["install_id"] + ".json"), rec)
    with pytest.raises(c.Error):
        registry.verified_assets({}, "predict")


@pytest.mark.parametrize("corrupt", ["licence", "parts", "action", "measured", "threshold"])
def test_fix2_nested(tiny, local, corrupt):
    rec = result()
    assert_active()
    if corrupt == "licence":
        rec["licence"] = tiny.plan["sources"]
    elif corrupt == "parts":
        rec["items"][-1]["parts"][-1]["actual_sha256"] = "0" * 64
    elif corrupt == "action":
        rec["items"][1]["action"] = "imported"
    elif corrupt == "measured":
        rec["items"][-1]["parts"][-1]["received_bytes"] = 0
    else:
        rec["items"][0]["action"] = "downloaded"
    put(c.ROOT / ".install/receipts" / (rec["install_id"] + ".json"), rec)
    with pytest.raises(c.Error):
        registry.verified_assets({}, "encode")


def test_fix2_prior_record_is_history(tiny):
    put(Path("earlier.json"), {"threads": 2})
    result("--config", "earlier.json", "--offline", tiny.source)
    Path("earlier.json").unlink()
    tiny.source.rename("source-moved")
    assert_active()
    # One invalid attempt cannot invalidate another intact success for this layout.
    rec = result("--offline")
    rec.pop("ended_at")
    put(c.ROOT / ".install/receipts" / (rec["install_id"] + ".json"), rec)
    assert_active()


@pytest.mark.parametrize("complete", [True, False])
@pytest.mark.parametrize("damage", ["one_empty", "missing_group", "missing", "same_length"])
def test_fix3_full_source_required(tiny, complete, damage):
    populate(tiny.source)
    good = result("--offline")
    if not complete:
        (c.ROOT / "models/rf/stage2.joblib").unlink()
    if damage == "one_empty":
        empty = Path("incomplete")
        (empty / "models/ntv3").mkdir(parents=True)
        origin = empty
    else:
        origin = tiny.source
        original = origin / "models/ntv3/vocab.json"
        if damage == "missing_group":
            (origin / "vendor/ntv3").rename(origin / "vendor/other")
        elif damage == "missing":
            original.unlink()
        else:
            original.write_bytes(b"!" * original.stat().st_size)
    receipt = c.ROOT / ".install/receipts" / (good["install_id"] + ".json")
    prior = snapshot(origin), snapshot(c.ROOT / "models"), snapshot(c.ROOT / "vendor"), c.sha(receipt)
    rec = result("--offline", origin, code=1)
    assert rec["phase"] == "preflight"
    assert not rec["copied_bytes"] and not rec["network_bytes"]
    assert prior == (snapshot(origin), snapshot(c.ROOT / "models"), snapshot(c.ROOT / "vendor"),
                     c.sha(receipt))
    if complete:
        assert_active()


@pytest.mark.parametrize("complete", [True, False])
def test_fix3_full_source_selective_copy(tiny, complete, monkeypatch):
    populate(tiny.source)
    old = snapshot(tiny.source)
    gap = "models/rf/stage2.joblib"
    if not complete:
        (c.ROOT / gap).unlink()
    inspected = set()
    original = mi.observed

    def trace(path):
        if tiny.source in path.parents:
            inspected.add(str(path.relative_to(tiny.source)))
        return original(path)

    monkeypatch.setattr(mi, "observed", trace)
    rec = result("--offline", tiny.source)
    assert inspected == {r["path"] for r in tiny.assets["files"] if r["path"] != "config/thresholds.tsv"}
    assert rec["copied_bytes"] == (0 if complete else (tiny.source / gap).stat().st_size)
    assert rec["network_bytes"] == 0
    assert old == snapshot(tiny.source)
    assert_active()


def leave_markers(tiny, monkeypatch):
    original = Path.unlink

    def stop(path, *args, **kwargs):
        if path.name == c.PENDING:
            raise OSError("cleanup pending")
        return original(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "unlink", stop)
        return result("--offline", tiny.source)


def test_fix4_cleanup_is_read_only(tiny, monkeypatch):
    rec = leave_markers(tiny, monkeypatch)
    assert len(list(c.ROOT.rglob(c.PENDING))) == 3
    old = snapshot(c.ROOT)
    assert_active()
    assert mi.main(["--check"]) == 0
    assert snapshot(c.ROOT) == old
    assert records() == [rec]


@pytest.mark.parametrize("corrupt", ["identifier", "wrong_key", "missing_key", "no_receipt",
                                     "failed", "wrong_layout", "missing_time", "wrong_type"])
def test_fix4_failed_marker(tiny, monkeypatch, corrupt):
    rec = leave_markers(tiny, monkeypatch)
    marker = c.ROOT / "models/rf" / c.PENDING
    body = c.read_json(marker)
    receipt = c.ROOT / ".install/receipts" / (rec["install_id"] + ".json")
    if corrupt == "no_receipt":
        receipt.unlink()
    elif corrupt in ("failed", "wrong_layout", "missing_time"):
        if corrupt == "failed":
            rec["status"] = "failed"
        elif corrupt == "wrong_layout":
            rec["layout_id"] = "0" * 64
        else:
            rec.pop("started_at")
        put(receipt, rec)
    else:
        if corrupt == "identifier":
            body["install_id"] = "not-an-id"
        elif corrupt == "wrong_key":
            body["key"] = "0" * 64
        elif corrupt == "missing_key":
            body.pop("key")
        else:
            body = []
        put(marker, body)
    old = snapshot(c.ROOT)
    assert mi.main(["--check"]) == 1
    with pytest.raises(c.Error):
        registry.verified_assets({}, "predict")
    assert snapshot(c.ROOT) == old


def test_fix4_second_registration_failure(tiny, monkeypatch):
    leave_markers(tiny, monkeypatch)
    with monkeypatch.context() as patch:
        patch.setattr(mi, "save_receipt", fail_receipt)
        assert mi.main(["--offline", str(tiny.source)]) == 1
    assert_active()
    assert mi.main(["--check"]) == 0


@pytest.mark.parametrize("key,new_value", [
    ("config_sha256", "9" * 64), ("config_file", "/another/valid.json"),
    ("source_dir", "/elsewhere"), ("request_sha256", None),
    ("licence", {"sources": []}), ("compatibility", []),
])
def test_fix2_rebound_request(tiny, key, new_value):
    put(Path("chosen.json"), {"threads": 2})
    rec = result("--config", "chosen.json", "--offline", tiny.source)
    assert_active()
    rec[key] = new_value
    put(c.ROOT / ".install/receipts" / (rec["install_id"] + ".json"), rec)
    with pytest.raises(c.Error):
        registry.verified_assets({}, "encode")


def test_fix4_different_receipt_cannot_clear_marker(tiny, monkeypatch):
    populate(tiny.source)
    old = result("--offline")
    assert_active()
    (c.ROOT / "models/rf/stage2.joblib").unlink()
    new = leave_markers(tiny, monkeypatch)
    assert old["install_id"] != new["install_id"]
    receipt = c.ROOT / ".install/receipts" / (new["install_id"] + ".json")
    receipt.unlink()
    # An earlier success still exists for these very same directories.
    assert registry.registered(c.model_dirs({}))
    before = snapshot(c.ROOT)
    assert mi.main(["--check"]) == 1
    with pytest.raises(c.Error):
        registry.verified_assets({}, "encode")
    assert snapshot(c.ROOT) == before

