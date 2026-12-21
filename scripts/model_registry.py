"""Shared model inventory, installation receipts and runtime readiness checks."""

import os
import platform
import re
import sys
from datetime import datetime
from importlib import metadata
from pathlib import Path

import common as c
from common import (
    CACHE, PENDING, STAGES, Error, digest, model_dirs, read_json, require,
    safe_path, setup, sha, signature, strict_json,
)

# The trust anchor belongs to the reviewed software, never to local.json or the network.
DELIVERY = "903a41eacdd455106122c3f7060b36423a99e1df3f00d5fa8e473873dad0d18c"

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
    raw = safe_path(c.CFG / "model_delivery.json").read_bytes()
    setup(digest(raw) == DELIVERY, "Untrusted model_delivery.json")
    plan = strict_json(raw, unique_keys=True)
    setup(isinstance(plan, dict) and set(plan) == {"schema", "assets_sha256", "contract_sha256", "sources"}
          and type(plan["schema"]) is int and plan["schema"] == 2, "Unsupported delivery schema")
    base = safe_path(c.CFG / "assets.json").read_bytes()
    definition = safe_path(c.CFG / "contract.json").read_bytes()
    setup(digest(base) == c.MANIFEST == plan["assets_sha256"]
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
    return signature(["incfinder-install-v2", machine, os.geteuid(), str(c.ROOT), c.ROOT.stat().st_ino,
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
    return "project" if all(c.ROOT in d.parents for d in dirs.values()) else "external"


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
        if file is not None or checksum is not None or any(d != c.ROOT / k for k, d in dirs.items()):
            return False
    elif source in ("local", "explicit"):
        if not (_record_path(file) and isinstance(checksum, str) and re.fullmatch("[a-f0-9]{64}", checksum)):
            return False
        if source == "local" and file != str(c.CFG / "local.json"):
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
        and record.get("assets_sha256") == c.MANIFEST and record.get("delivery_sha256") == DELIVERY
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
    receipts = safe_path(c.ROOT / ".install" / "receipts", private=True)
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

def verified_assets(cfg, stage):
    try:
        plan, threshold = delivery()
        dirs = model_dirs(cfg)
        path = safe_path(c.ROOT / threshold["path"])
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
    for row in c.asset_rows():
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
            path = safe_path(c.CFG / rel.name)
        require(
            path.is_file()
            and path.stat().st_size == row["size_bytes"]
            and sha(path) == row["sha256"],
            f"Asset size or SHA-256 mismatch: {rel}",
            11,
        )
        result[rel.name] = path
    return result
