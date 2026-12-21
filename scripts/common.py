"""Run-independent contracts, verified inputs, bounded I/O and resource accounting."""

import csv
import errno
import fcntl
import hashlib
import json
import os
import platform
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
        "device": "cpu",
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

def asset_rows():
    path = CFG / "assets.json"
    require(path.is_file() and sha(path) == MANIFEST, "Asset manifest mismatch", 11)
    return read_json(path, 11, 11)["files"]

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
