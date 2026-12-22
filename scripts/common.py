"""Run-independent contracts, verified inputs, bounded I/O and resource accounting."""

import csv
import errno
import fcntl
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
from collections import deque
from contextlib import contextmanager
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CFG = ROOT / "config"
STAGES = ("prepare", "encode", "predict", "aggregate", "write")
FILES = {
    "prepare": ("details/prepared/record_map.tsv", "fragments.fasta"),
    "encode": (
        "details/features/features.npy",
        "details/features/feature_index.tsv",
        "details/features/features.json",
    ),
    "predict": ("details/prediction/probabilities.npz", "details/prediction/prediction.json"),
    "aggregate": ("record_results.jsonl",),
    "write": ("sequence_results.csv",),
}
MAP, FRAG = FILES["prepare"]
FEATURES, INDEX, F_META = FILES["encode"]
PROBS, P_META = FILES["predict"]
JSONL, CSV = "record_results.jsonl", "sequence_results.csv"
MANAGED = tuple(name for group in FILES.values() for name in group)
CODES = {
    0: "SUCCESS",
    1: "INTERNAL_ERROR",
    2: "CLI_ERROR",
    10: "INPUT_ERROR",
    11: "SETUP_ERROR",
    12: "STATE_ERROR",
    20: "INTEGRITY_ERROR",
    21: "EVIDENCE_MISSING",
    30: "COMPUTE_ERROR",
    31: "RESOURCE_ERROR",
    32: "IO_ERROR",
    40: "BUSY",
}
MANIFEST = "03a719bb355cb7a221d6ae60bb12dd7716eb9b28d8b68252eb2788dce19e66cc"
MAP_FIELDS = (
    "row_index record_id header length_bp sequence_sha256 unit_id segment_index "
    "start_bp stop_bp weight unit_sha256 plan_status reason"
).split()
INDEX_FIELDS = "feature_index unit_id unit_length_bp unit_sha256".split()


class Error(Exception):
    def __init__(self, code, message):
        self.code = code
        super().__init__(str(message))


def require(ok, msg, code=20):
    if not ok:
        raise Error(code, msg)


def error_code(exc):
    if isinstance(exc, Error):
        return exc.code
    if isinstance(exc, MemoryError) or "out of memory" in str(exc).lower():
        return 31
    if isinstance(exc, OSError):
        return 31 if exc.errno in (errno.ENOMEM, errno.ENOSPC, errno.EDQUOT) else 32
    return 1


def utc(fmt="%Y-%m-%dT%H:%M:%SZ"):
    return datetime.now(timezone.utc).strftime(fmt)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sha(path):
    with Path(path).open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def compact(value):
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
    )


def signature(value):
    return digest(compact(value).encode())


def strict_json(value, *, unique_keys=False):
    def reject(token):
        raise ValueError("non-finite JSON value: " + token)

    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("Duplicate JSON key")
        return obj

    return json.loads(value, parse_constant=reject, object_pairs_hook=unique if unique_keys else None)


def read_json(path, missing=21, corrupt=20, *, unique_keys=False):
    require(path.is_file(), f"Missing {path}", missing)
    try:
        return strict_json(path.read_text(encoding="utf-8-sig"), unique_keys=unique_keys)
    except (UnicodeError, ValueError) as exc:
        raise Error(corrupt, f"Invalid JSON: {path}: {exc}") from exc


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as out:
        out.write(
            json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n"
        )
        out.flush()
        os.fsync(out.fileno())


def table(path, fields):
    with path.open(encoding="utf-8", newline="") as src:
        try:
            reader = csv.DictReader(src, delimiter="\t", strict=True)
            require(reader.fieldnames == fields, f"Bad header: {path}")
            for row in reader:
                require(
                    None not in row and None not in row.values(),
                    f"Bad row: {path}:{reader.line_num}",
                )
                yield row
        except (csv.Error, UnicodeError) as exc:
            raise Error(20, f"Invalid TSV: {path}") from exc


def path_for(value):
    path = Path(value).expanduser()
    return path if path.is_absolute() else ROOT / path


def config(options):
    data = {
        "device": "cuda",
        "batch_size": 1,
        "threads": 4,
        "rf_block": 512,
        "max_batch_bases": 10112,
        "run_root": "runs",
    }
    if options.config is not None:
        setup(str(options.config).strip(), "Empty configuration path")
    file = Path(options.config) if options.config else CFG / "local.json"
    data["config_source"] = {"resources": "defaults", "file": None, "sha256": None, "overrides": []}
    if options.config or os.path.lexists(file):
        safe_path(file, private=True)
        require(file.is_file(), "Missing local configuration", 11)
        file_sha = sha(file)
        local = read_json(file, 11, 11, unique_keys=True)
        require(sha(file) == file_sha, "Configuration changed during load", 11)
        require(
            isinstance(local, dict)
            and set(local) <= (set(data) - {"config_source"}) | {"nt_dir", "vendor_dir", "rf_dir"},
            "Invalid local configuration keys",
            11,
        )
        data.update(local)
        data["config_source"].update(
            resources="config", file=str(file.resolve()), sha256=file_sha, keys=sorted(local)
        )
    for key in ("device", "batch_size"):
        if getattr(options, key, None) is not None:
            data[key] = getattr(options, key)
            data["config_source"]["overrides"].append(key)
    for k in ("batch_size", "threads", "max_batch_bases", "rf_block"):
        require(type(data[k]) is int and data[k] > 0, f"Invalid {k}", 11)
    require(data["device"] in ("cpu", "cuda"), "Invalid device", 11)
    for key in ("nt_dir", "vendor_dir", "rf_dir", "run_root"):
        if key in data:
            require(isinstance(data[key], str) and data[key].strip(), "Invalid " + key, 11)
    model_dirs(data)
    for key, default in MODEL_DIRS.items():
        data.setdefault(key, default)
    return data


# The trust anchor belongs to the reviewed software, never to local.json or the network.
DELIVERY = "903a41eacdd455106122c3f7060b36423a99e1df3f00d5fa8e473873dad0d18c"
MODEL_DIRS = {"nt_dir": "models/ntv3", "vendor_dir": "vendor/ntv3", "rf_dir": "models/rf"}
CACHE = ".incfinder-cache"
PENDING = ".incfinder-pending"


def setup(ok, message):
    require(ok, message, 11)


def safe_path(path, *, private=False):
    """Examine path components before resolving. Never follow a link into another tree."""
    path = Path(path).absolute()
    # Reject links before lexical normalization, including links hidden by /../.
    if not private:
        setup(not {CACHE, PENDING, ".install", ".git"}.intersection(path.parts),
              "Reserved directory cannot supply models")
    for component in (*reversed(path.parents), path):
        setup(not component.is_symlink(), "Symbolic link in asset or configuration path")
    return Path(os.path.abspath(path))


def model_dirs(cfg):
    keys = MODEL_DIRS.keys() & cfg.keys()
    setup(not keys or len(keys) == 3, "Set all three model directories or none")
    dirs = {}
    for key, default in MODEL_DIRS.items():
        raw = str(cfg.get(key, default))
        setup("://" not in raw and "?" not in raw and "#" not in raw,
              "Use local filesystem paths for model directories")
        value = Path(raw)
        if not value.is_absolute():
            setup(".." not in value.parts, "Model paths cannot escape project root")
        path = safe_path(path_for(value))
        setup(path != ROOT and path.parent != path, "Invalid model directory")
        if ROOT in path.parents:
            setup(path.relative_to(ROOT).parts[0] not in ("config", "tests", "scripts", "tools"),
                  "Model directory overlaps project files")
        setup(not path.exists() or path.is_dir(), "Expected model directory")
        setup(all(path != old and path not in old.parents and old not in path.parents
                  for old in dirs.values()), "Overlapping model directories")
        dirs[default] = path
    return dirs


# Installer receipts evolve separately from the scientific and delivery schemas.
RECEIPT_SCHEMA = 2
PART_BYTES = 1 << 30
REQUIREMENTS = "a4009a21f51dfd80ec8972e8a9aacc5f9fa08882736e3699cdaefa0f7df8c7d9"
VENDOR_REVISION = "27682ed2f537a4c4fcc356b6b8201e7dfceca602"
COMPUTE_REVISION = "0ecff3637f0d3ba5b686d1095083218157c2ca34"
# Order for reporting only. All file identities come from the path-keyed inventory.
GROUPS = {
    "ntv3": ("models/ntv3", ("config.json", "model.safetensors", "tokenizer_config.json",
                             "special_tokens_map.json", "vocab.json", "MODEL-LICENSE.md", "README.md")),
    "vendor": ("vendor/ntv3", ("__init__.py", "configuration_ntv3_pretrained.py",
                               "modeling_ntv3_pretrained.py", "tokenization_ntv3.py")),
    "rf": ("models/rf", ("stage1.joblib", "stage2.joblib")),
}


def runtime_compatibility():
    """Inspect installed metadata without importing model libraries or opening a device."""
    path = safe_path(Path(__file__).resolve().parents[1] / "requirements.txt")
    pins = path.read_bytes()
    setup(digest(pins) == REQUIREMENTS, "Unexpected dependency definitions")
    mismatched = [] if sys.version_info[:2] == (3, 12) else ["python"]
    actual = {"python": platform.python_version()}
    for line in pins.decode().splitlines():
        name, required = line.split("==")
        if name == "pytest":
            continue
        try:
            version = metadata.version(name)
        except metadata.PackageNotFoundError:
            version = None
        if version is None or version.partition("+")[0] != required:
            mismatched.append(name)
        actual[name] = version
    return actual, mismatched


def _parts(spec, size):
    setup(isinstance(spec, dict) and set(spec) == {"file", "part_bytes", "sha256"}
          and spec["file"] == "stage2.joblib" and type(spec["part_bytes"]) is int
          and spec["part_bytes"] == PART_BYTES and isinstance(spec["sha256"], list)
          and len(spec["sha256"]) == 22 and 21 * PART_BYTES < size <= 22 * PART_BYTES,
          "Invalid RF assembly plan")
    parts = []
    for ordinal, checksum in enumerate(spec["sha256"], 1):
        setup(isinstance(checksum, str) and re.fullmatch("[0-9a-f]{64}", checksum),
              "Invalid RF part checksum")
        parts.append(dict(ordinal=ordinal, name=f"stage2.joblib.part-{ordinal:03d}",
                          size_bytes=min(PART_BYTES, size - (ordinal - 1) * PART_BYTES),
                          sha256=checksum))
    return parts


def _sources(sources, spec, version):
    setup(isinstance(sources, dict) and set(sources) == set(GROUPS), "Invalid source keys")
    setup(spec["encode"]["source"] == COMPUTE_REVISION, "Invalid computing revision")
    expected = {
        "ntv3": ("huggingface", "InstaDeepAI/NTv3_650M_pre", spec["encode"]["checkpoint"],
                 "gated", "official_download"),
        "vendor": ("huggingface", "InstaDeepAI/ntv3_base_model", VENDOR_REVISION,
                   "gated", "user_provided"),
        "rf": ("github", "chrisjack007/IncFinder_showcase", "v" + version,
               "public", "official_download"),
    }
    for name, values in expected.items():
        source = sources[name]
        fields = ("kind", "repository", "tag" if name == "rf" else "revision", "access", "acquisition")
        keys = {*fields, "license_ref"}
        if name == "rf":
            keys.add("multipart")
        setup(isinstance(source, dict) and set(source) == keys
              and tuple(source[k] for k in fields) == values
              and isinstance(source["license_ref"], str) and source["license_ref"].startswith("https://"),
              "Unexpected distribution source: " + name)


def delivery(*, inspection=False):
    """Check raw pins before deriving a local, ordered acquisition plan by exact paths."""
    raw = safe_path(CFG / "model_delivery.json").read_bytes()
    setup(digest(raw) == DELIVERY, "Untrusted model_delivery.json")
    plan = strict_json(raw, unique_keys=True)
    setup(isinstance(plan, dict) and set(plan) == {"schema", "assets_sha256", "contract_sha256", "sources"}
          and type(plan["schema"]) is int and plan["schema"] == 2, "Unsupported delivery schema")
    base = safe_path(CFG / "assets.json").read_bytes()
    definition = safe_path(CFG / "contract.json").read_bytes()
    setup(digest(base) == MANIFEST == plan["assets_sha256"]
          and digest(definition) == plan["contract_sha256"], "Asset or contract identity changed")
    assets = strict_json(base, unique_keys=True)
    spec = strict_json(definition, unique_keys=True)
    setup(type(assets["schema"]) is int and assets["schema"] == 1
          and spec["schema_version"] == "1" and assets["version"] == "0.5.0rc2"
          and spec["release"] == "v0.5.0rc2-linux.21"
          and spec["encode"]["checkpoint"] == "5e6050bed864a5a8fb32481096bf555495316b31"
          and all(spec[k]["version"] == "1" for k in STAGES), "Incompatible installation definitions")
    _sources(plan["sources"], spec, assets["version"])
    inventory = {}
    for row in assets["files"]:
        setup(isinstance(row, dict) and set(row) == {"path", "size_bytes", "sha256"}
              and isinstance(row["path"], str) and row["path"] not in inventory
              and type(row["size_bytes"]) is int and row["size_bytes"] > 0
              and isinstance(row["sha256"], str) and re.fullmatch("[0-9a-f]{64}", row["sha256"]),
              "Invalid or duplicate asset")
        inventory[row["path"]] = row
    setup(len(inventory) == 14 and "config/thresholds.tsv" in inventory, "Invalid inventory count")
    files = []
    for source_id, (folder, names) in GROUPS.items():
        for name in names:
            path = folder + "/" + name
            setup(path in inventory, "Missing asset definition: " + path)
            entry = dict(inventory[path], source_id=source_id, source_path=name, assembly="single")
            if name == "stage2.joblib":
                parts = _parts(plan["sources"]["rf"]["multipart"], entry["size_bytes"])
                entry.update(assembly="concat", parts=parts)
            files.append(entry)
    # These are derived runtime facts, not extra fields in the public distribution.
    runtime, mismatched = runtime_compatibility()
    setup(inspection or not mismatched, "Missing or incompatible dependencies: " + ", ".join(mismatched))
    compat = dict(release=spec["release"], schema_version=spec["schema_version"],
                  stages={key: spec[key]["version"] for key in STAGES},
                  runtime=runtime, mismatched=mismatched)
    return dict(plan, files=files, model_version=assets["version"],
                software_compat=compat), inventory["config/thresholds.tsv"]


def layout_id(dirs):
    """Scope receipts to this local user, host and project. Never store raw host identifiers."""
    machine = Path("/etc/machine-id").read_text(encoding="ascii").strip()
    setup(re.fullmatch("[0-9a-f]{32}", machine) and int(machine, 16), "Missing machine identity")
    return signature(["incfinder-install-v2", machine, os.geteuid(), str(ROOT), ROOT.stat().st_ino,
                      DELIVERY, {key: str(path) for key, path in dirs.items()}])


def validate_directory(directory, names, *, pending=False):
    safe_path(directory)
    if not directory.exists():
        return
    for path in directory.iterdir():
        if path.name in names and (path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1):
            # Report only expected asset names, never arbitrary names found in a user's directory.
            vendor = path.name in GROUPS["vendor"][1]
            label = "vendor/ntv3/" + path.name + " at " + VENDOR_REVISION if vendor else path.name
            raise Error(11, "Unsafe file: " + label)
        if path.name in names:
            continue
        setup(not path.is_symlink(), "Linked object in model directory")
        if path.name == CACHE and path.is_dir():
            continue
        setup(pending and path.name == PENDING and path.is_file() and path.stat().st_nlink == 1,
              "Unknown object or incomplete model activation")


def deployment(dirs):
    return "project" if all(ROOT in d.parents for d in dirs.values()) else "external"


def request_key(record):
    """Bind the selected configuration, destination layout and acquisition policy."""
    fields = ("layout_id", "config_source", "config_sha256", "config_file",
              "source_dir", "transport", "delivery_sha256")
    return signature({field: record[field] for field in fields})


def _record_path(value):
    # Check historical syntax only. The offline medium or local settings may have moved.
    return (isinstance(value, str) and "\0" not in value and Path(value).is_absolute()
            and value == os.path.abspath(value))


def _count(value):
    return type(value) is int and value >= 0


def _valid_request(record, dirs):
    if not {"source_dir", "config_file", "config_sha256"} <= record.keys():
        return False
    strategy = record.get("transport")
    states = {"online": "absent", "offline": "directory", "existing": "bare"}
    if not isinstance(strategy, str) or strategy not in states or record.get("offline_state") != states[strategy]:
        return False
    if strategy == "offline":
        if not _record_path(record["source_dir"]):
            return False
    elif record["source_dir"] is not None:
        return False
    source = record.get("config_source")
    file, checksum = record["config_file"], record["config_sha256"]
    if source == "defaults":
        if file is not None or checksum is not None or any(d != ROOT / k for k, d in dirs.items()):
            return False
    elif source in ("local", "explicit"):
        if not (_record_path(file) and isinstance(checksum, str) and re.fullmatch("[a-f0-9]{64}", checksum)):
            return False
        if source == "local" and file != str(CFG / "local.json"):
            return False
    else:
        return False
    network, copied = record.get("network_bytes"), record.get("copied_bytes")
    if not (_count(network) and _count(copied)
            and (strategy == "online" or network == 0)
            and (strategy == "offline" or copied == 0)):
        return False
    space = record.get("space")
    if not isinstance(space, dict) or not all(
        device.isdecimal() and isinstance(data, dict)
        and _count(data.get("required_bytes")) and _count(data.get("available_bytes"))
        and data["required_bytes"] <= data["available_bytes"]
        for device, data in space.items()
    ):
        return False
    return (record.get("deployment") == deployment(dirs)
            and record.get("request_sha256") == request_key(record))


def _valid_times(record):
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    start, end = record.get("started_at"), record.get("ended_at")
    try:
        return (isinstance(start, str) and isinstance(end, str)
                and datetime.strptime(start, fmt).strftime(fmt) == start
                and datetime.strptime(end, fmt).strftime(fmt) == end and start <= end)
    except ValueError:
        return False


def _verified_bytes(item, expected):
    return (isinstance(item, dict) and item.get("status") == "verified"
            and item.get("actual_sha256") == item.get("sha256") == expected["sha256"]
            and _count(item.get("actual_bytes")) and _count(item.get("size_bytes"))
            and item["actual_bytes"] == item["size_bytes"] == expected["size_bytes"])


def _valid_item(item, expected, strategy):
    if not (_verified_bytes(item, expected) and item.get("path") == expected["path"]
            and item.get("source_id") == expected.get("source_id", "project")):
        return False
    action = item.get("action")
    if action == "merged":
        parts = item.get("parts")
        if (strategy != "online" or expected.get("assembly") != "concat"
                or not isinstance(parts, list) or len(parts) != len(expected["parts"])):
            return False
        return all(_verified_bytes(part, ref) and part.get("name") == ref["name"]
                   and type(part.get("ordinal")) is int and part["ordinal"] == ref["ordinal"]
                   and _count(part.get("received_bytes")) and part["received_bytes"] == ref["size_bytes"]
                   for part, ref in zip(parts, expected["parts"], strict=True))
    if "parts" in item:
        return False
    if action == "reused":
        return True
    return "source_id" in expected and (
        (action == "imported" and strategy == "offline") or
        (action == "downloaded" and strategy == "online" and expected["assembly"] == "single"
         and expected["source_id"] == "rf")
    )


def valid_registration(record, identifier, dirs, plan, threshold):
    if not isinstance(record, dict) or not (
        record.get("status") == "success" and record.get("activated") is True
        and record.get("phase") == "receipt" and "error" not in record and "recovery" not in record
        and type(record.get("schema")) is int and record["schema"] == RECEIPT_SCHEMA
        and record.get("install_id") == identifier and _valid_times(record)
        and record.get("layout_id") == layout_id(dirs)
        and record.get("location") == {k: str(v) for k, v in dirs.items()}
        and record.get("model_version") == plan["model_version"]
        and record.get("software_version") == plan["software_compat"]["release"]
        and record.get("compatibility") == plan["software_compat"]
        and record.get("licence") == {"sources": plan["sources"]}
        and not plan["software_compat"]["mismatched"]
        and record.get("access") == {
            "ntv3": "not_attempted", "vendor": "not_attempted",
            "rf": "success" if record.get("network_bytes") else "not_attempted"
        }
        and record.get("assets_sha256") == MANIFEST and record.get("delivery_sha256") == DELIVERY
        and record.get("contract_sha256") == plan["contract_sha256"]
        and isinstance(record.get("items"), list) and len(record["items"]) == 14
        and _valid_request(record, dirs)
    ):
        return False
    if "resumed_from" in record:
        prior = record["resumed_from"]
        if not isinstance(prior, str) or prior == identifier or not re.fullmatch(
            r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", prior
        ):
            return False
    copied = sum(spec["size_bytes"] for item, spec in zip(record["items"][1:], plan["files"])
                 if isinstance(item, dict) and item.get("action") == "imported")
    actions = {item["action"] for item in record["items"]
               if isinstance(item, dict) and isinstance(item.get("action"), str)}
    if ("downloaded" in actions and not record["network_bytes"]
            or record["network_bytes"] and not actions.intersection({"downloaded", "merged"})):
        return False
    return copied == record["copied_bytes"] and all(
        _valid_item(item, expected, record["transport"])
        for item, expected in zip(record["items"], [threshold, *plan["files"]], strict=True)
    )


def registered(dirs, identifier=None, key=None):
    import uuid

    plan, threshold = delivery()
    receipts = safe_path(ROOT / ".install" / "receipts", private=True)
    for file in receipts.glob("*.json"):
        try:
            if identifier is not None and file.stem != identifier:
                continue
            if (file.is_symlink() or not file.is_file() or file.stat().st_nlink != 1
                    or str(uuid.UUID(file.stem)) != file.stem):
                continue
            record = read_json(file, unique_keys=True)
            if valid_registration(record, file.stem, dirs, plan, threshold) and (
                    key is None or record["request_sha256"] == key):
                return True
        except (Error, OSError, ValueError, KeyError, TypeError):
            continue
    return False


def check_markers(dirs, *, retry_key=None):
    """Read only. An uncommitted marker must never fall back to a different receipt."""
    pending = None
    for folder in dirs.values():
        path = folder / PENDING
        if not os.path.lexists(path):
            continue
        setup(not path.is_symlink() and path.is_file() and path.stat().st_nlink == 1,
              "Unsafe activation marker")
        marker = read_json(path, 11, 11, unique_keys=True)
        setup(isinstance(marker, dict) and set(marker) == {"install_id", "key"}
              and isinstance(marker["install_id"], str)
              and re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", marker["install_id"])
              and isinstance(marker["key"], str) and re.fullmatch("[a-f0-9]{64}", marker["key"])
              and (pending is None or marker == pending or marker["key"] == pending["key"] == retry_key),
              "Inconsistent activation marker")
        pending = marker
    if pending is not None and retry_key is not None:
        setup(pending["key"] == retry_key, "Unfinished activation; rerun the original command")
    elif pending is not None:
        setup(registered(dirs, pending["install_id"], pending["key"]), "Incomplete activation")


def asset_rows():
    path = CFG / "assets.json"
    require(path.is_file() and sha(path) == MANIFEST, "Asset manifest mismatch", 11)
    return read_json(path, 11, 11)["files"]


def verified_assets(cfg, stage):
    try:
        plan, threshold = delivery()
        dirs = model_dirs(cfg)
        path = safe_path(ROOT / threshold["path"])
        setup(path.is_file() and path.stat().st_nlink == 1
              and path.stat().st_size == threshold["size_bytes"] and sha(path) == threshold["sha256"],
              "Project thresholds failed verification")
        for name, folder in dirs.items():
            names = {r["source_path"] for r in plan["files"] if str(Path(r["path"]).parent) == name}
            validate_directory(folder, names, pending=True)
        check_markers(dirs)
        setup(registered(dirs), "First register this model layout with tools/model_install.py")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise Error(11, "Cannot validate installation") from exc
    result = {}
    for row in asset_rows():
        rel = Path(row["path"])
        key = {
            "models/ntv3": "nt_dir",
            "vendor/ntv3": "vendor_dir",
            "models/rf": "rf_dir",
            "config": None,
        }[str(rel.parent)]
        if (stage == "encode") != (key in ("nt_dir", "vendor_dir")):
            continue
        if key:
            path = dirs[str(rel.parent)] / rel.name
        else:
            path = safe_path(CFG / rel.name)
        require(
            path.is_file()
            and path.stat().st_size == row["size_bytes"]
            and sha(path) == row["sha256"],
            f"Asset size or SHA-256 mismatch: {rel}",
            11,
        )
        result[rel.name] = path
    return result


def contract():
    definitions = read_json(CFG / "contract.json", 11, 11)
    require(all(k in definitions for k in STAGES), "Missing stage definitions", 11)
    scores = definitions["predict"]["labels"]
    require(
        len(scores) == 21 and scores == definitions["write"]["columns"][12:33],
        "Inconsistent labels",
        11,
    )
    return definitions


def thresholds():
    file = CFG / "thresholds.tsv"
    row = next(v for v in asset_rows() if v["path"] == "config/thresholds.tsv")
    require(file.is_file() and sha(file) == row["sha256"], "Threshold identity mismatch", 11)
    rows = list(table(file, ["model_key", "label_order", "label_name", "threshold"]))
    require(
        [r["label_name"] for r in rows] == contract()["predict"]["labels"], "Threshold order", 11
    )
    return [float(r["threshold"]) for r in rows]


def rules():
    definition = contract()
    result = {}
    for stage in STAGES:
        relevant = {"spec": definition[stage], "interface": definition["schema_version"]}
        if stage in ("encode", "predict"):
            relevant["assets"] = [
                r for r in asset_rows() if (stage == "encode") == ("ntv3/" in r["path"])
            ]
        if stage in ("aggregate", "write"):
            relevant["labels"] = definition["predict"]["labels"]
        if stage == "aggregate":
            relevant["thresholds"] = thresholds()
        result[stage] = signature(relevant)
    return result


def versions():
    info = {"python": platform.python_version(), "platform": platform.platform()}
    for pkg in (
        "numpy",
        "scipy",
        "scikit-learn",
        "torch",
        "transformers",
        "joblib",
        "tokenizers",
        "safetensors",
        "huggingface-hub",
        "packaging",
        "psutil",
    ):
        try:
            info[pkg] = metadata.version(pkg)
        except metadata.PackageNotFoundError:
            info[pkg] = None
    return info


def space(path, required):
    require(shutil.disk_usage(path).free >= required, f"Need {required} bytes free", 31)


@contextmanager
def lock(directory, write):
    """Lock the directory inode itself. Readers create no lock file."""
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        try:
            fcntl.flock(fd, (fcntl.LOCK_EX if write else fcntl.LOCK_SH) | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise Error(40, "Run in use: " + str(directory)) from exc
        yield
    finally:
        os.close(fd)


class Progress:
    """Resource samples are observational. Never fail a stage because a probe failed."""

    def __init__(self):
        self.start = self.since = time.monotonic()
        self.prior = 0.0
        self.tty = sys.stderr.isatty()
        self.last = self.start
        self._guard = threading.RLock()
        self._samples = deque([(self.start, 0, 0)], maxlen=242)
        self.rates = {}
        self.bases = 0
        self.peaks = {}
        self.recent = {}
        self.phase = "start"
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._watch, daemon=True)
        self.count, self.total, self.detail = 0, None, ""
        self.proc = None

    def __enter__(self):
        try:
            import psutil

            self.proc = psutil.Process()
            self.proc.cpu_percent()
        except Exception:
            self.proc = None
        self._sample()
        self.thread.start()
        return self

    def _sample(self):
        vals = dict(
            cpu_pct=None,
            rss_MiB=None,
            gpu_pct=None,
            vram_MiB=None,
            allocated_MiB=None,
            reserved_MiB=None,
        )
        try:
            if self.proc:
                vals.update(
                    cpu_pct=self.proc.cpu_percent(),
                    rss_MiB=round(self.proc.memory_info().rss / 2**20, 1),
                )
            torch = sys.modules.get("torch")
            if torch and torch.cuda.is_initialized():
                vals.update(
                    allocated_MiB=round(torch.cuda.memory_allocated() / 2**20, 1),
                    reserved_MiB=round(torch.cuda.memory_reserved() / 2**20, 1),
                )
            command = [
                "nvidia-smi",
                "--query-gpu=utilization.gpu,memory.used",
                "--format=csv,noheader,nounits",
            ]
            fields = subprocess.check_output(
                command, timeout=2, text=True, stderr=subprocess.DEVNULL
            ).splitlines()[0]
            usage, memory = fields.split(",")
            vals.update(gpu_pct=float(usage), vram_MiB=float(memory))
        except Exception:
            pass
        self.recent = vals
        self.peaks = {
            k: max(v, self.peaks.get(k) or 0) if v is not None else self.peaks.get(k)
            for k, v in vals.items()
        }

    def _watch(self):
        while not self.stop.wait(2 if self.tty else 5):
            self._sample()
            self.tick()

    def begin(self, name, total=None, detail=""):
        with self._guard:
            self.since = time.monotonic()
            self.phase, self.total, self.count, self.detail = name, total, 0, detail
            self.bases = 0
            self._samples.clear()
            self._samples.append((self.since, 0, 0))
            self.emit()

    def tick(self, count=None, detail=None, bases=None):
        with self._guard:
            now = time.monotonic()
            if count is not None:
                self.count = count
            if bases is not None:
                self.bases = bases
            if detail is not None:
                self.detail = detail
            if now - self._samples[-1][0] >= 0.25:
                self._samples.append((now, self.count, self.bases))
            if now - self.last >= (1 if self.tty else 60):
                self.emit()

    def _rates(self, now):
        # Keep one sample spanning the leading edge for sparse or very slow batches.
        while len(self._samples) > 1 and self._samples[1][0] <= now - 60:
            self._samples.popleft()
        start, done, bp = self._samples[0]
        elapsed = now - start
        rate = base_rate = eta = None
        if elapsed >= 0.05 and self.count > done:
            rate = (self.count - done) / elapsed
            if self.bases > bp:
                base_rate = (self.bases - bp) / elapsed
            if self.total and (
                self.count >= self.total or any(done < n < self.count for _, n, _ in self._samples)
            ):
                eta = max(0, self.total - self.count) / rate
        return {"interval_s": round(elapsed, 6), "rate": rate, "bp_per_s": base_rate, "eta_s": eta}

    def emit(self):
        with self._guard:
            self.last = time.monotonic()
            dt = self.last - self.since
            n, total = self.count, self.total
            speed = self._rates(self.last)
            self.rates[self.phase] = dict(speed, done=n, total=total, bases=self.bases)
            rate = "NA" if speed["rate"] is None else f"{speed['rate']:.2f}"
            eta = "NA" if speed["eta_s"] is None else f"{speed['eta_s']:.1f}s"
            fields = f"rate={rate}/s"
            if self.phase == "encode" or self.phase.startswith("predict.stage"):
                bp = "NA" if speed["bp_per_s"] is None else f"{speed['bp_per_s']:.2f}"
                fields = f"units/s={rate} bp/s={bp}"
            stats = " ".join(f"{k}={v if v is not None else 'NA'}" for k, v in self.recent.items())
            print(
                f"{utc()} INFO {self.phase} {n}/{total if total is not None else '?'} "
                f"stage={dt:.2f}s total={self.last - self.start:.2f}s "
                f"cumulative={self.prior + self.last - self.start:.2f}s "
                f"{fields} window={speed['interval_s']:.2f}s ETA={eta} "
                f"{self.detail} {stats} peak_rss_MiB={self.peaks.get('rss_MiB') or 'NA'}",
                file=sys.stderr,
                flush=True,
            )

    def metrics(self):
        return {
            "elapsed_s": round(time.monotonic() - self.start, 6),
            "current": self.recent,
            "recent_rates": self.rates.copy(),
            "sampled_peak": self.peaks,
            "sample_period_s": 2 if self.tty else 5,
        }

    def __exit__(self, *args):
        self.stop.set()
        self.thread.join()
