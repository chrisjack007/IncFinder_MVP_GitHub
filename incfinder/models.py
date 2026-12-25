"""Offline inference. Only the reviewed asset hashes can reach the model loaders."""
from contextlib import contextmanager
import gc
import hashlib
import importlib.util
import json
import sys
import tempfile
import time
import uuid
from importlib.metadata import version
from pathlib import Path

from .rules import CUTOFF, THRESHOLDS, planned

IDENTITY = "eb30a1393ed7369a611ccee6c0454d081d2ebe20d8d9f20b7bfeb120f31f7754"
WIDTH = 1536
FEATURES = "details/features.npy"
PROBS = "details/probabilities.npy"


def asset_identity():
    table = Path(__file__).with_name("identity.tsv").read_bytes()
    if hashlib.sha256(table).hexdigest() != IDENTITY:
        raise ValueError("changed identity.tsv")
    return [line.split("\t") for line in table.decode().splitlines()]


def assets(config):
    files = {}
    for expected, size, name in asset_identity():
        key = {".py": "vendor_dir", ".joblib": "rf_dir"}.get(Path(name).suffix, "nt_dir")
        path = Path(config[key]) / name
        if not path.is_absolute() or not path.is_file() or path.stat().st_size != int(size):
            raise ValueError(f"missing model file or wrong size: {name}")
        files[name] = path, expected
    for name, (path, expected) in files.items():
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != expected:
                raise ValueError(f"model hash mismatch: {name}")
    return {k: v[0] for k, v in files.items()}


VENDOR_MODULES = ("configuration_ntv3_pretrained", "modeling_ntv3_pretrained", "tokenization_ntv3")


@contextmanager
def _isolated_modules(sources):
    """Import only the supplied source bytes, keeping peers alive through encoding."""
    namespace = "_incfinder_ntv3_" + uuid.uuid4().hex
    with tempfile.TemporaryDirectory(prefix="incfinder-vendor-") as directory:
        root = Path(directory)
        for name, data in sources.items():
            (root / name).write_bytes(data)
        spec = importlib.util.spec_from_file_location(
            namespace, root / "__init__.py", submodule_search_locations=[directory]
        )
        package = importlib.util.module_from_spec(spec)
        sys.modules[namespace] = package
        try:
            spec.loader.exec_module(package)
            yield [importlib.import_module("." + name, namespace) for name in VENDOR_MODULES]
        finally:
            for name in tuple(sys.modules):
                if name == namespace or name.startswith(namespace + "."):
                    sys.modules.pop(name, None)


def _vendor_sources(files):
    names = ["__init__.py", *(name + ".py" for name in VENDOR_MODULES)]
    return {name: files[name].read_bytes() for name in names}


def upstream(files):
    """Read isolated peer modules from explicitly supplied files for import checks."""
    with _isolated_modules(_vendor_sources(files)) as modules:
        return modules


@contextmanager
def load_encoder(files, device):
    import torch
    if device not in ("cpu", "cuda") or (device == "cuda" and not torch.cuda.is_available()):
        raise ValueError(f"device unavailable: {device}")
    if device == "cuda":
        torch.backends.cuda.matmul.allow_tf32 = False
        torch.backends.cudnn.allow_tf32 = False
    sources = _vendor_sources(files)
    expected = {name: checksum for checksum, size, name in asset_identity()}
    for name, data in sources.items():
        if hashlib.sha256(data).hexdigest() != expected[name]:
            raise ValueError(f"vendor source hash mismatch: {name}")
    with _isolated_modules(sources) as modules:
        config_module, model_module, token_module = modules
        model_class = model_module.NTv3PreTrained
        tokenizer_class = token_module.NTv3Tokenizer
        conf = config_module.Ntv3PreTrainedConfig
        settings = conf.from_json_file(str(files["config.json"]))
        tokenizer = tokenizer_class(vocab_file=str(files["vocab.json"]))
        model = model_class.from_pretrained(
            str(files["model.safetensors"].parent), config=settings, local_files_only=True,
            use_safetensors=True, dtype=torch.float32,
        )
        yield tokenizer, model.eval().to(device)


def vector(bases, tokenizer, model, device):
    import torch
    reverse = bases.translate(bytes.maketrans(b"ACGT", b"TGCA"))[::-1]
    sequences = [s.decode("ascii") + "N" * (-len(s) % 128) for s in (bases, reverse)]
    ids = tokenizer(sequences, add_special_tokens=False, truncation=False, return_tensors="pt")
    if ids.input_ids.shape != (2, len(sequences[0])):
        raise ValueError("unexpected token count")
    with torch.inference_mode():
        result = model(input_ids=ids.input_ids.to(device), output_hidden_states=True)
        hidden = result.hidden_states[-1]
        if hidden.shape != (2, len(sequences[0]), WIDTH) or hidden.dtype != torch.float32:
            raise ValueError("encoder shape or precision")
        return hidden[:, :len(bases)].mean(dim=1).mean(dim=0).cpu().numpy()


def encode(source, mode, features, encoder, device):
    import numpy as np
    count = 0
    for row, seq in planned(source, mode):
        for start, end, index in row["parts"]:
            if index is None:
                continue
            if index != count:
                raise ValueError("feature order mismatch")
            feat = vector(seq[start-1:end], *encoder, device)
            if not np.isfinite(feat).all():
                raise ValueError(f"invalid feature at {index}")
            features[index] = feat
            count += 1
            if count == 1 or count % 100 == 0:
                print(f"encoded {count}/{len(features)}", file=sys.stderr, flush=True)
    if count != len(features):
        raise ValueError("changed input during encoding")
    features.flush()


def predict(features, result, files, timing, block=1024):
    import joblib
    import numpy as np
    result[:] = np.nan
    for level in (1, 2):
        eligible = np.arange(len(result)) if level == 1 else np.flatnonzero(result[:, 0] >= CUTOFF)
        if not len(eligible):
            break
        started = time.monotonic()
        forest = joblib.load(files[f"stage{level}.joblib"], mmap_mode="r")
        width = 1 if level == 1 else len(THRESHOLDS)
        if (forest.n_features_in_, forest.n_outputs_, len(forest.estimators_)) != (WIDTH, width, 500):
            raise ValueError(f"RF{level} structure mismatch")
        forest.n_jobs = 1
        loaded = time.monotonic()
        for offset in range(0, len(eligible), block):
            idx = eligible[offset:offset+block]
            prob = forest.predict_proba(features[idx])
            columns = [prob] if level == 1 else prob
            classes = [forest.classes_] if level == 1 else forest.classes_
            if any(list(c) != [0, 1] for c in classes):
                raise ValueError("unexpected RF classes")
            values = np.column_stack([a[:, 1] for a in columns])
            bad = ~np.isfinite(values).all(axis=1) | ((values < 0) | (values > 1)).any(axis=1)
            values[bad] = np.nan
            result[idx, level-1:level-1+width] = values
        timing[f"rf{level}_load"] = loaded - started
        timing[f"rf{level}_compute"] = time.monotonic() - loaded
        del forest
        gc.collect()
    result.flush()


def registered_files(settings):
    """Bind the public installer's verified files to the Rebuild identities."""
    from . import installation as install
    if not (install.CFG / "model_delivery.json").is_file():
        raise install.Error(11, "Run from the project root with config/model_delivery.json "
                           "and registered models (config/local.json or --config).")
    files = install.verified_assets(settings, "all")
    inventory = {(row["sha256"], str(row["size_bytes"]), Path(row["path"]).name)
                 for row in install.asset_rows() if row["path"].split("/")[0] != "config"}
    install.setup(inventory == set(map(tuple, asset_identity())), "Model inventory mismatch")
    install.setup(install.contract()["predict"]["labels"] == list(THRESHOLDS)
                  and install.thresholds() == list(THRESHOLDS.values()), "Threshold mismatch")
    return files


def compute(config, source, mode, folder, n):
    if config is None:
        raise ValueError("model configuration required for eligible records")
    public = isinstance(config, dict)
    settings = config if public else json.loads(config.read_text())
    started = time.monotonic()
    print("Checking model identity", file=sys.stderr, flush=True)
    if public:
        files = registered_files(settings)
    import numpy as np
    import torch
    device = settings["device"]
    expected = dict(torch="2.11.0", transformers="4.57.6", joblib="1.5.3",
                    numpy="2.4.6", scipy="1.17.1", tokenizers="0.22.2", safetensors="0.7.0")
    expected["scikit-learn"] = "1.9.0"
    packages = {p: version(p) for p in expected}
    for key, pinned in expected.items():
        if packages[key].split("+")[0] != pinned:
            raise ValueError(f"wrong version of {key}: expected {pinned}")
    if public:
        torch.set_num_threads(settings["threads"])
        if device == "cuda" and not torch.cuda.is_available():
            from .installation import Error
            raise Error(11, "CUDA unavailable. Select --device cpu explicitly.")
    else:
        files = assets(settings)
    checked = time.monotonic()
    features = np.lib.format.open_memmap(folder / FEATURES, "w+", "float32", (n, WIDTH))
    with load_encoder(files, device) as encoder:
        loaded = time.monotonic()
        encode(source, mode, features, encoder, device)
    del encoder
    gc.collect()
    timing = dict(check=checked-started, encoder_load=loaded-checked,
                  encode=time.monotonic()-loaded)
    result = np.lib.format.open_memmap(folder / PROBS, "w+", "float32", (n, 1+len(THRESHOLDS)))
    predict(features, result, files, timing, settings["rf_block"] if public else 1024)
    return dict(identity=IDENTITY, device=device, packages=packages, seconds=timing,
                threads=torch.get_num_threads(), gpu_bytes=torch.cuda.max_memory_allocated()
                if device == "cuda" else None)


def inspect_arrays(folder, counts):
    import numpy as np
    n = counts["N"]
    def read(name, width):
        data = np.load(folder / name, allow_pickle=False, mmap_mode="r")
        if data.shape != (n, width) or data.dtype != np.float32:
            raise ValueError(f"{name} shape or precision")
        return data
    features = read(FEATURES, WIDTH)
    scores = read(PROBS, 1 + len(THRESHOLDS))
    g = v = failed = 0
    for start in range(0, n, 2048):
        if not np.isfinite(features[start:start+2048]).all():
            raise ValueError("non-finite features")
        s = scores[start:start+2048]
        if np.any((s < 0) | (s > 1)):
            raise ValueError("invalid probabilities")
        gate = s[:, 0] >= CUTOFF
        complete = np.isfinite(s[:, 1:]).all(axis=1)
        empty = np.isnan(s[:, 1:]).all(axis=1)
        if not (empty | (gate & complete)).all():
            raise ValueError("inconsistent secondary probabilities")
        g += int(gate.sum())
        v += int(complete.sum())
        failed += int((np.isnan(s[:, 0]) | (gate & empty)).sum())
    if failed == n:
        raise ValueError("all model outputs failed")
    counts.update(G=g, V=v, failed_units=failed)
    return scores
