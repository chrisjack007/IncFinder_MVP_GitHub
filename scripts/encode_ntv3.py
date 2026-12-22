"""Fully offline FP32 encoder. No downloaded or unverified model code is imported."""

import csv
import hashlib
import importlib
import importlib.util
import sys
import tempfile
import uuid
from contextlib import contextmanager
from itertools import islice
from pathlib import Path

import numpy as np
from common import (
    F_META,
    FEATURES,
    INDEX,
    INDEX_FIELDS,
    Error,
    asset_rows,
    digest,
    error_code,
    require,
    sha,
    space,
    verified_assets,
    write_json,
)


def verify_encoder(cfg):
    return verified_assets(cfg, "encode")


@contextmanager
def _classes(files):
    # Materialize only the verified four Python files. No arbitrary vendor search path.
    namespace = "_verified_nt_" + uuid.uuid4().hex
    with tempfile.TemporaryDirectory() as directory:
        base = Path(directory)
        for spec in asset_rows():
            if spec["path"].startswith("vendor/"):
                name = Path(spec["path"]).name
                data = files[name].read_bytes()
                require(digest(data) == spec["sha256"], "Encoder source changed", 11)
                (base / name).write_bytes(data)
        definition = importlib.util.spec_from_file_location(
            namespace, base / "__init__.py", submodule_search_locations=[directory]
        )
        package = importlib.util.module_from_spec(definition)
        sys.modules[namespace] = package
        try:
            definition.loader.exec_module(package)
            modules = [
                importlib.import_module(namespace + "." + name)
                for name in (
                    "configuration_ntv3_pretrained",
                    "modeling_ntv3_pretrained",
                    "tokenization_ntv3",
                )
            ]
            yield (
                modules[0].Ntv3PreTrainedConfig,
                modules[1].NTv3PreTrained,
                modules[2].NTv3Tokenizer,
            )
        finally:
            for key in list(sys.modules):
                if key == namespace or key.startswith(namespace + "."):
                    del sys.modules[key]


def padded(length):
    return ((length + 127) // 128) * 128


def iter_batches(units, limit, budget, free=None):
    """Bound both records and padded bases. Only equal-size buckets share a forward pass."""
    pending = []
    cap = 1
    previous = None
    for unit in units:
        width = padded(len(unit[2]))
        if pending and (width != previous or len(pending) >= cap):
            yield pending
            pending = []
        if not pending:
            available = budget
            if free is not None:
                available = min(available, max(0, free() - 512 * 2**20) // (512 * 1024))
            cap = max(1, min(limit, available // width))
            previous = width
        pending.append(unit)
    if pending:
        yield pending


def encode_batch(batch, model, tokenizer, device, torch):
    seqs = [row[2] for row in batch]
    width = padded(max(map(len, seqs)))
    lengths = torch.tensor(list(map(len, seqs)), device=device)
    original = torch.arange(width, device=device).unsqueeze(0) < lengths.unsqueeze(1)
    complement = str.maketrans("ACGTN", "TGCAN")
    means = []
    with torch.inference_mode():
        for reverse in (False, True):
            data = [
                (s.translate(complement)[::-1] if reverse else s).ljust(width, "N") for s in seqs
            ]
            tokens = tokenizer(data, add_special_tokens=False, padding=False, return_tensors="pt")[
                "input_ids"
            ].to(device)
            require(tuple(tokens.shape) == (len(data), width), "Tokenizer length", 30)
            result = model(
                input_ids=tokens,
                output_attentions=False,
                output_hidden_states=True,
                return_dict=True,
            )
            hidden = result.hidden_states[-1]
            require(tuple(hidden.shape) == (len(data), width, 1536), "Hidden shape", 30)
            mean = (hidden.float() * original.unsqueeze(-1)).sum(dim=1, dtype=torch.float32)
            means.append((mean / lengths[:, None].float()).cpu().numpy())
            del result, hidden, tokens, mean
    return (means[0] + means[1]) / np.float32(2)


def scatter_window(window, results, destination, writer, start, hasher):
    """Bound the reorder buffer. Only positions, never IDs or sequence equality, define identity."""
    seen = set()
    for batch, values in results:
        require(
            values.shape == (len(batch), 1536)
            and np.isfinite(values).all()
            and values.dtype == np.float32,
            "Invalid feature batch",
            30,
        )
        for item, value in zip(batch, values, strict=True):
            pos = item[0]
            require(
                start <= pos < start + len(window)
                and pos not in seen
                and window[pos - start] == item,
                "Duplicate, displaced or out-of-range row",
            )
            destination[pos] = value
            require(np.array_equal(destination[pos], value), "Write-back mismatch")
            seen.add(pos)
    require(len(seen) == len(window), "Incomplete window")
    for i, (pos, unit, seq, fingerprint) in enumerate(window, start):
        require(pos == i and digest(seq.encode()) == fingerprint, "Unit identity mismatch")
        writer.writerow([pos, unit, len(seq), fingerprint])
        hasher.update(destination[pos].tobytes())


def save_features(out, units, total, cfg, context, monitor):
    monitor.begin("encode", total, "checking assets")
    paths = verify_encoder(cfg)
    try:
        import torch
    except ImportError as exc:
        raise Error(11, str(exc)) from exc
    device = cfg["device"]
    if device == "cuda":
        require(torch.cuda.is_available(), "CUDA unavailable for NTv3. Check the GPU and PyTorch, or use --device cpu on a new run or step encode. Resume keeps its original plan.", 11)
        torch.backends.cuda.matmul.allow_tf32 = False
        torch.backends.cudnn.allow_tf32 = False
        torch.backends.cudnn.benchmark = False
        torch.cuda.reset_peak_memory_stats()
    torch.manual_seed(42)
    torch.set_num_threads(cfg["threads"])
    space(out, total * 6400 + 65536)
    (out / FEATURES).parent.mkdir(parents=True, exist_ok=True)
    destination = np.lib.format.open_memmap(
        out / FEATURES, mode="w+", dtype="float32", shape=(total, 1536)
    )
    count = bases = batch_count = peak_batch = 0
    try:
        with (
            _classes(paths) as classes,
            (out / INDEX).open("x", encoding="utf8", newline="") as stream,
        ):
            writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
            writer.writerow(INDEX_FIELDS)
            home = paths["model.safetensors"].parent
            params, encoder, tokenizer_class = classes
            model_config = params.from_pretrained(home, local_files_only=True)
            tokenizer = tokenizer_class.from_pretrained(home, local_files_only=True)
            model = (
                encoder.from_pretrained(
                    home, config=model_config, local_files_only=True, dtype=torch.float32
                )
                .to(device)
                .eval()
            )
            require(next(model.parameters()).dtype == torch.float32, "FP32 required", 11)
            free = (lambda: torch.cuda.mem_get_info()[0]) if device == "cuda" else None
            matrix_hash = hashlib.sha256()
            source = iter(units)
            while window := list(islice(source, 16)):
                ordered = sorted(window, key=lambda row: padded(len(row[2])))
                batches = list(
                    iter_batches(ordered, cfg["batch_size"], cfg["max_batch_bases"], free)
                )
                values = (
                    (batch, encode_batch(batch, model, tokenizer, device, torch))
                    for batch in batches
                )
                scatter_window(window, values, destination, writer, count, matrix_hash)
                count += len(window)
                bases += sum(len(row[2]) for row in window)
                batch_count += len(batches)
                peak_batch = max(peak_batch, max(map(len, batches)))
                monitor.tick(count, f"batch={len(batches[-1])}", bases)
            del model
            if device == "cuda":
                torch.cuda.empty_cache()
        require(count == total, "Incomplete features")
        destination.flush()
        monitor.emit()
    except (Error, OSError, MemoryError):
        raise
    except Exception as exc:
        raise Error(31 if error_code(exc) == 31 else 30, f"Encoding failed: {exc}") from exc
    finally:
        del destination
    reread = np.load(out / FEATURES, mmap_mode="r", allow_pickle=False)
    checked = hashlib.sha256()
    for i in range(0, total, 512):
        checked.update(reread[i : i + 512].tobytes())
    require(checked.digest() == matrix_hash.digest(), "Feature round trip")
    meta = dict(
        context,
        data_sha256=checked.hexdigest(),
        device=device,
        batch_limit=cfg["batch_size"],
        peak_batch=peak_batch,
        batches=batch_count,
        shape=[total, 1536],
        dtype="float32",
        bases=bases,
        index_sha256=sha(out / INDEX),
        features_sha256=sha(out / FEATURES),
        metrics=monitor.metrics(),
        fp32=True,
        tf32=False,
        cuda_runtime=torch.version.cuda,
        gpu=torch.cuda.get_device_name() if device == "cuda" else None,
        gpu_peak_bytes=torch.cuda.max_memory_allocated() if device == "cuda" else None,
    )
    write_json(out / F_META, meta)
