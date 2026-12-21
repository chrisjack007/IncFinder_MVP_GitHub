"""Explicit model maintenance. No model imports, implicit install or credential persistence."""
import argparse
import fcntl
import json
import os
import shutil
import sys
import uuid
from contextlib import ExitStack, contextmanager
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import common as c
import model_registry as registry
import transfer


class InstallerParser(argparse.ArgumentParser):
    def error(self, message):
        # argparse can echo unknown values, including accidentally supplied credentials.
        if message.startswith("unrecognized arguments") or "ignored explicit argument" in message:
            message = "invalid arguments; use --help for supported options"
        super().error(message)


def parse(argv):
    parser = InstallerParser(
        allow_abbrev=False,
        description="Verify local NTv3 assets and user-provided code. Only missing RF files can be downloaded.",
        epilog="For an interrupted install, rerun the exact command. Never change local.json.",
    )
    parser.add_argument("--config", metavar="FILE", help="whole configuration (default: local.json or project)")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--offline", nargs="?", const=True, metavar="DIR",
                       help="never connect; register existing files or import from read-only DIR")
    modes.add_argument("--check", action="store_true",
                       help="read-only readiness: 0 ready, 1 not ready, 2 invalid arguments")
    args = parser.parse_args(argv)
    for flag, value in (("--config", args.config), ("--offline", args.offline)):
        if (isinstance(value, str) and (not value.strip() or "://" in value or "?" in value or "#" in value)) or sum(
                a.split("=", 1)[0] == flag for a in argv) > 1:
            parser.error("provide " + flag + " once with a valid path")
    return args


def observed(path):
    if not os.path.lexists(path):
        return None, None
    c.setup(not path.is_symlink() and path.is_file() and path.stat().st_nlink == 1,
            "Expected an unlinked regular file")
    before = path.stat()
    digest = c.sha(path)
    after = path.stat()
    c.setup((before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns)
            == (after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns),
            "File changed during inspection")
    return after.st_size, digest


def matches(path, spec, report=None):
    size, checksum = observed(path)
    ok = (size, checksum) == (spec["size_bytes"], spec["sha256"])
    if report is not None:
        report.update(actual_bytes=size, actual_sha256=checksum,
                      status="verified" if ok else "missing" if size is None else "invalid")
    return ok


def url_for(source, name):
    # Only RF downloads are enabled. Never make a metadata or file request for vendor code.
    c.setup(source["kind"] == "github" and source["acquisition"] == "official_download"
            and source["repository"] == "chrisjack007/IncFinder_showcase"
            and source["tag"] == "v0.5.0rc2", "Unsupported automatic download")
    return f"https://github.com/{source['repository']}/releases/download/{source['tag']}/{name}"


def target(dirs, row):
    path = Path(row["path"])
    return dirs[str(path.parent)] / path.name


def info(row):
    return dict(path=row["path"], source_id=row.get("source_id", "project"),
                size_bytes=row["size_bytes"], sha256=row["sha256"], action="skipped",
                actual_bytes=None, actual_sha256=None, status="unchecked")


def describe(args, record, *, inspection=False):
    cfg = c.config(args)
    dirs = c.model_dirs(cfg)
    record.update(config_sha256=cfg["config_source"]["sha256"],
                  config_file=cfg["config_source"]["file"],
                  location={k: str(v) for k, v in dirs.items()},
                  deployment=registry.deployment(dirs),
                  layout_id=registry.layout_id(dirs))
    plan, threshold = registry.delivery(inspection=inspection)
    record.update(software_version=plan["software_compat"]["release"],
                  model_version=plan["model_version"], delivery_sha256=registry.DELIVERY,
                  assets_sha256=plan["assets_sha256"], contract_sha256=plan["contract_sha256"],
                  compatibility=plan["software_compat"], licence={"sources": plan["sources"]})
    record["items"] = [info(threshold)] + [info(row) for row in plan["files"]]
    local = record["items"][0]
    local["action"] = "reused"
    c.setup(matches(c.safe_path(c.ROOT / threshold["path"]), threshold, local),
            "Project thresholds failed verification")
    return dirs, plan


def scan(plan, dirs, items, *, pending=False):
    for key, folder in dirs.items():
        names = {r["source_path"] for r in plan["files"] if str(Path(r["path"]).parent) == key}
        registry.validate_directory(folder, names, pending=pending)
    missing = []
    for row, entry in zip(plan["files"], items[1:], strict=True):
        if matches(target(dirs, row), row, entry):
            entry["action"] = "reused"
        else:
            missing.append((row, entry))
    return missing


def inspect(args):
    report = {}
    integrity = compatibility = registration = "unknown"
    ready = False
    try:
        dirs, plan = describe(args, report, inspection=True)
        mismatched = report["compatibility"]["mismatched"]
        compatibility = "incompatible" if mismatched else "compatible"
        if mismatched:
            print("Missing or incompatible dependencies:", ", ".join(mismatched))
        for key, source in plan["sources"].items():
            print(key, "acquisition=" + source["acquisition"], "access=not_attempted")
        gaps = scan(plan, dirs, report["items"], pending=True)
        integrity = "incomplete" if gaps else "complete"
        for item in report["items"]:
            print(item["status"], item["path"], item["actual_bytes"], item["actual_sha256"])
        if mismatched:
            return 1
        registration = "unregistered"
        registry.check_markers(dirs)
        if registry.registered(dirs):
            registration = "registered"
            ready = not gaps
    finally:
        if "compatibility" in report and compatibility == "unknown":
            compatibility = "incompatible" if report["compatibility"]["mismatched"] else "compatible"
            integrity = "incomplete"
        print("integrity=" + integrity, "compatibility=" + compatibility,
              "registration=" + registration, "readiness=" + ("ready" if ready else "not_ready"))
    return 0 if ready else 1


@contextmanager
def exclusive(folder):
    fd = os.open(folder, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def atomic_record(path, obj):
    """Never expose incomplete JSON as a finished receipt."""
    c.safe_path(path, private=True)
    c.setup(not os.path.lexists(path), "Record already exists")
    parent = path.parent / c.CACHE / obj["key"] if path.name == c.PENDING else path.parent
    temp = c.safe_path(parent / ("." + uuid.uuid4().hex + ".tmp"), private=True)
    c.write_json(temp, obj)
    os.rename(temp, path)


def budget(missing, dirs, cache_key, online):
    def complete(path, spec):
        return matches(path, spec) or (online and matches(path.with_name(path.name + ".part"), spec))

    volumes = {}
    for row, entry in missing:
        folder = target(dirs, row).parent
        existing = next(d for d in [folder, *folder.parents] if d.exists())
        c.setup(existing.is_dir() and os.access(existing, os.W_OK | os.X_OK),
                "Model destination is not writable")
        volume = volumes.setdefault(str(existing.stat().st_dev), {
            "required_bytes": 0, "available_bytes": shutil.disk_usage(existing).free,
        })
        cache = c.safe_path(folder / c.CACHE / cache_key, private=True)
        if complete(cache / row["source_path"], row):
            continue
        volume["required_bytes"] += row["size_bytes"]
        if online:
            for part in row.get("parts", ()):
                if not complete(cache / part["name"], part):
                    volume["required_bytes"] += part["size_bytes"]
    return volumes


def combine(files, dest, spec, metrics=None):
    """Stream verified local inputs into a private file, never directly into an active path."""
    tmp = dest.with_name(dest.name + ".incomplete")
    if os.path.lexists(tmp):
        observed(tmp)
        tmp.unlink()
    with tmp.open("xb") as out:
        for path in files:
            with path.open("rb") as src:
                while block := src.read(2**20):
                    out.write(block)
                    if metrics is not None:
                        metrics["copied_bytes"] += len(block)
        out.flush()
        os.fsync(out.fileno())
    c.setup(matches(tmp, spec), "Imported or assembled file failed verification")
    os.replace(tmp, dest)


def download(source, row, dest, item, stats):
    c.setup(row["source_id"] == "rf", "Only RF may be downloaded by this installer")
    before = stats["network_bytes"]
    if row["assembly"] == "single":
        transfer.fetch(url_for(source, row["source_path"]), dest, row, stats)
        if stats["network_bytes"] == before:
            item.update(action="reused", from_cache=True)
        else:
            item["action"] = "downloaded"
        return
    item["action"] = "merged"
    item["parts"] = []
    parts = []
    for part in row["parts"]:
        path = dest.with_name(part["name"])
        parts.append(path)
        detail = dict(part, received_bytes=0, actual_sha256=None, status="unchecked")
        item["parts"].append(detail)
        try:
            if not matches(path, part):
                transfer.fetch(url_for(source, path.name), path, part, stats)
        finally:
            matches(path, part, detail)
            prefix = path.with_name(path.name + ".part")
            detail["received_bytes"] = (detail["actual_bytes"] or
                                        (prefix.stat().st_size if prefix.is_file()
                                         and not prefix.is_symlink() else 0))
        c.setup(detail["status"] == "verified", "Invalid RF part")
    combine(parts, dest, row)


def stage(missing, plan, dirs, origin, key, record):
    sources = plan["sources"]
    for row, item in missing:
        record["current_item"] = row["path"]
        folder = target(dirs, row).parent
        cache = c.safe_path(folder / c.CACHE / key, private=True)
        cache.mkdir(parents=True, exist_ok=True)
        dest = cache / row["source_path"]
        if matches(dest, row):
            item["action"] = "reused"
            item["from_cache"] = True
        elif origin:
            item["action"] = "imported"
            combine([origin / row["path"]], dest, row, record)
        else:
            download(sources[row["source_id"]], row, dest, item, record)
        c.setup(matches(dest, row, item), "Invalid staged file")
    record.pop("current_item", None)


def source_tree(source_dir, dirs, plan, missing):
    if source_dir is None:
        return None
    origin = c.safe_path(Path(source_dir))
    c.setup(origin.is_dir() and os.access(origin, os.R_OK | os.X_OK), "Offline source unavailable")
    if all(origin / key == folder for key, folder in dirs.items()):
        # scan() already verified every target. Never copy back into the same tree.
        c.setup(not missing, "Incomplete in-place offline assets")
        return origin
    for folder in (*dirs.values(), c.ROOT / ".install"):
        c.setup(origin != folder and origin not in folder.parents and folder not in origin.parents,
                "Offline source must be independent of destination and receipts")
    # A supplied source must stand on its own, even when no copies are needed.
    for key in dirs:
        source = c.safe_path(origin / key)
        c.setup(source.is_dir() and os.access(source, os.R_OK | os.X_OK),
                "Missing or unreadable offline directory: " + key
                + (" at " + registry.VENDOR_REVISION if key == "vendor/ntv3" else ""))
        registry.validate_directory(source, {r["source_path"] for r in plan["files"]
                                      if str(Path(r["path"]).parent) == key})
    for row in plan["files"]:
        revision = " at " + registry.VENDOR_REVISION if row["source_id"] == "vendor" else ""
        c.setup(matches(c.safe_path(origin / row["path"]), row),
                "Offline source missing or invalid: " + row["path"] + revision)
    return origin


def set_result(record, status):
    record.update(status=status, ended_at=c.utc(), activated=(status == "success"))


def save_receipt(record):
    path = c.ROOT / ".install" / "receipts" / (record["install_id"] + ".json")
    atomic_record(path, record)


def begin_work(record):
    """Only an earlier attempt of this exact project, plan and acquisition policy may resume."""
    key = record["request_sha256"]
    path = c.safe_path(c.ROOT / ".install" / "work" / (key + ".json"), private=True)
    if path.exists():
        observed(path)
        previous = c.read_json(path, unique_keys=True)
        previous_id = previous["install_id"]
        c.setup(previous["key"] == key and str(uuid.UUID(previous_id)) == previous_id,
                "Untrusted installation journal")
        prior = c.safe_path(c.ROOT / ".install" / "receipts" / (previous_id + ".json"), private=True)
        if prior.exists():
            observed(prior)
            old = c.read_json(prior, unique_keys=True)
            c.setup(old.get("schema") == registry.RECEIPT_SCHEMA and old.get("install_id") == previous_id
                    and old.get("request_sha256") == key == registry.request_key(old),
                    "Conflicting previous installation receipt")
            if old.get("status") in ("failed", "partial"):
                record["resumed_from"] = previous_id
        else:
            # A crash before the receipt is covered by the original request journal.
            record["resumed_from"] = previous_id
    temp = path.with_name(record["install_id"] + ".tmp")
    c.write_json(temp, {"key": key, "install_id": record["install_id"]})
    os.replace(temp, path)
    return key


def commit(dirs, plan, record, key, missing):
    # Only absent names can be added. A marker blocks readers after a process crash.
    # On a handled error return newly inserted files to the same filesystem's cache.
    markers, inherited, promoted = [], set(), []
    try:
        for folder in dirs.values():
            marker = folder / c.PENDING
            if marker.exists():
                prior = c.read_json(marker, unique_keys=True)
                c.setup(prior.get("key") == key, "Rerun the original install command")
                if not missing and prior.get("install_id") and registry.registered(dirs, prior["install_id"], key):
                    # A failed re-registration must not strand a previously committed layout.
                    markers.append(marker)
                    inherited.add(marker)
                    continue
                inherited.add(marker)
                fresh = marker.parent / c.CACHE / key / ("marker-" + record["install_id"])
                atomic_record(fresh, {"key": key, "install_id": record["install_id"]})
                os.replace(fresh, marker)
                markers.append(marker)
            elif any(target(dirs, r).parent == folder for r, _ in missing):
                atomic_record(marker, {"key": key, "install_id": record["install_id"]})
                markers.append(marker)
        for row, _ in missing:
            dest = target(dirs, row)
            src = c.safe_path(dest.parent / c.CACHE / key / dest.name, private=True)
            c.setup(not os.path.lexists(dest) and matches(src, row), "Candidate changed")
            os.rename(src, dest)
            promoted.append((src, dest, row))
        for row, item in zip(plan["files"], record["items"][1:], strict=True):
            c.setup(matches(target(dirs, row), row, item), "Target changed before registration")
        for folder_key, folder in dirs.items():
            names = {r["source_path"] for r in plan["files"] if str(Path(r["path"]).parent) == folder_key}
            registry.validate_directory(folder, names, pending=True)
        current, threshold = registry.delivery()
        c.setup(current == plan and matches(c.CFG / "thresholds.tsv", threshold),
                "Definitions changed before registration")
        record["phase"] = "receipt"
        set_result(record, "success")
        c.setup(registry.valid_registration(record, record["install_id"], dirs, plan, threshold),
                "Incomplete success receipt")
        save_receipt(record)
    except BaseException:
        for src, dest, row in reversed(promoted):
            c.setup(not os.path.lexists(src) and matches(dest, row), "Interrupted activation; retry")
            os.rename(dest, src)
        # On failure keep earlier crash markers until the matching rerun succeeds.
        for marker in markers:
            if marker not in inherited:
                marker.unlink()
        raise
    for marker in markers:
        try:
            marker.unlink()
        except OSError:
            # The durable receipt already commits this exact marker and layout.
            print("Committed. Marker cleanup pending; rerun original command.", file=sys.stderr)


def install(args, record):
    dirs, plan = describe(args, record)
    record["phase"] = "preflight"
    key = record["request_sha256"] = registry.request_key(record)
    with ExitStack() as locks:
        for folder in sorted(dirs.values()):
            if folder.exists():
                locks.enter_context(exclusive(folder))
        registry.check_markers(dirs, retry_key=key)
        missing = scan(plan, dirs, record["items"], pending=True)
        in_place = record["source_dir"] is None or all(
            Path(record["source_dir"]) / rel == dest for rel, dest in dirs.items())
        vendor = [r["path"] for r, item in missing if r["source_id"] == "vendor"
                  and (in_place or item["status"] == "invalid")]
        c.setup(not vendor, "Supply original files from InstaDeepAI/ntv3_base_model at "
                + registry.VENDOR_REVISION + ": " + ", ".join(vendor))
        if args.offline is None:
            nt = [r["path"] for r, _ in missing if r["source_id"] == "ntv3"]
            c.setup(not nt, "NTv3 automatic download unavailable. Provide official files: " + ", ".join(nt))
        c.setup(not any(entry["status"] == "invalid" for _, entry in missing),
                "Existing file differs; preserve it and select a clean versioned location")
        c.setup(not (args.offline is True and missing), "Incomplete in-place offline assets")
        origin = source_tree(record["source_dir"], dirs, plan, missing)
        record["space"] = budget(missing, dirs, key, args.offline is None)
        c.setup(all(v["required_bytes"] <= v["available_bytes"] for v in record["space"].values()),
                "Insufficient free space")
        for folder in sorted(dirs.values()):
            if not folder.exists():
                c.setup(args.offline is not True, "Missing in-place directory")
                folder.mkdir(parents=True, exist_ok=False)
                locks.enter_context(exclusive(folder))
        begin_work(record)
        record["phase"] = "acquire"
        stage(missing, plan, dirs, origin, key, record)
        record["phase"] = "activate"
        commit(dirs, plan, record, key, missing)


def diagnostic(exc):
    # Only fixed diagnostics, never raw upstream URLs, headers or local config values.
    if isinstance(exc, c.Error) and exc.code == 11 and not str(exc).startswith(("Invalid JSON:", "Missing /")):
        return str(exc)
    if isinstance(exc, transfer._StatusError):
        return str(exc)
    if isinstance(exc, KeyboardInterrupt):
        return "Interrupted"
    if isinstance(exc, BlockingIOError):
        return "Installation busy"
    return type(exc).__name__ + " during installation or inspection"


def run(args):
    transport = "online" if args.offline is None else "existing" if args.offline is True else "offline"
    record = dict(schema=registry.RECEIPT_SCHEMA, access=dict.fromkeys(registry.GROUPS, "not_attempted"),
                  install_id=str(uuid.uuid4()), started_at=c.utc(), phase="setup",
                  config_source="explicit" if args.config else
                  "local" if os.path.lexists(c.CFG / "local.json") else "defaults",
                  offline_state={"online": "absent", "existing": "bare", "offline": "directory"}[transport],
                  transport=transport, source_dir=None, software_version=None, model_version=None,
                  deployment=None, assets_sha256=None, contract_sha256=None, delivery_sha256=None,
                  status="in_progress", activated=False, items=[], network_bytes=0, copied_bytes=0)
    if isinstance(args.offline, str):
        source = c.safe_path(Path(args.offline))
        record["source_dir"] = str(source)
        if source == c.ROOT or source in c.ROOT.parents:
            # A project root is a legitimate source only for exact in-place reuse.
            dirs = c.model_dirs(c.config(args))
            c.setup(all(source / k == d for k, d in dirs.items()), "Source overlaps receipt storage")
    receipts = c.safe_path(c.ROOT / ".install" / "receipts", private=True)
    receipts.mkdir(parents=True, exist_ok=True)
    c.setup(os.access(receipts, os.W_OK | os.X_OK), "Receipt directory is not writable")
    with exclusive(c.ROOT):
        try:
            install(args, record)
        except (Exception, KeyboardInterrupt) as exc:
            if record["phase"] == "receipt":
                print("Receipt or activation incomplete. Do not use new files. Retry original command.",
                      file=sys.stderr)
                return 1
            reason = diagnostic(exc)
            partial = record["phase"] in ("acquire", "activate")
            set_result(record, "partial" if partial else "failed")
            record["error"] = dict(phase=record["phase"], reason=reason, path=record.get("current_item"))
            record["recovery"] = dict(retryable=partial, next_step="Resolve failure and rerun original command",
                                      verified=[i["path"] for i in record["items"] if i["status"] == "verified"])
            print(reason, file=sys.stderr)
            save_receipt(record)
    print(f"{record['status']} .install/receipts/{record['install_id']}.json")
    return 0 if record["activated"] else 1


def main(argv=None):
    args = parse(sys.argv[1:] if argv is None else argv)
    try:
        if args.check:
            return inspect(args)
        return run(args)
    except (Exception, KeyboardInterrupt) as exc:
        print(diagnostic(exc), file=sys.stderr)
        if not args.check:
            print("No confirmed installation receipt. Retry after resolving the error.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
