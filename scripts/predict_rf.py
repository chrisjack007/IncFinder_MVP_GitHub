"""Checked two-stage inference. Positions in all arrays are feature_index values."""

import gc
import resource
import struct
import zipfile
from tempfile import TemporaryDirectory

import numpy as np
from model_registry import verified_assets
from common import (
    F_META,
    FEATURES,
    INDEX,
    INDEX_FIELDS,
    P_META,
    PROBS,
    Error,
    contract,
    error_code,
    read_json,
    require,
    sha,
    space,
    table,
    thresholds,
    write_json,
)

ARRAYS = (
    "stage1",
    "stage2",
    "gate",
    "labels",
    "internal_status",
    "external_classified",
    "external_unclassified",
)


def shape_type(key, n):
    return (
        (n, 21) if key in ("stage2", "labels") else (n,),
        np.dtype("<U12" if key == "internal_status" else "<f4"),
    )


def validate_features(folder, n):
    meta = read_json(folder / F_META)
    require(
        meta["features_sha256"] == sha(folder / FEATURES)
        and meta["index_sha256"] == sha(folder / INDEX),
        "Feature digest mismatch",
    )
    values = np.load(folder / FEATURES, mmap_mode="r", allow_pickle=False)
    require(
        values.shape == (n, 1536)
        and values.dtype == np.float32
        and meta["shape"] == [n, 1536]
        and meta["dtype"] == "float32",
        "Feature shape or dtype",
    )
    for start in range(0, n, 512):
        require(np.isfinite(values[start : start + 512]).all(), "Non-finite input feature")
    count = 0
    for row in table(folder / INDEX, INDEX_FIELDS):
        require(
            row["feature_index"] == str(count)
            and row["unit_id"]
            and int(row["unit_length_bp"]) > 0
            and len(row["unit_sha256"]) == 64,
            "Invalid feature index",
        )
        count += 1
    require(count == n, "Missing feature index rows")
    return values


def decide(first, second, cutoffs, failed):
    """A missing value is allowed only at a rejected gate or a documented failure."""
    n = len(first)
    require(
        first.shape == (n,)
        and second.shape == (n, 21)
        and len(cutoffs) == 21
        and failed.shape == (n,),
        "Probability shape",
    )
    require((np.isnan(first) | ((first >= 0) & (first <= 1))).all(), "Invalid Stage1 value")
    require(np.isfinite(first[~failed]).all(), "Unexplained missing Stage1")
    passed = first >= 0.5
    valid = passed & ~failed
    require(np.isnan(second[~valid]).all(), "Unexpected Stage2 output")
    require(((second[valid] >= 0) & (second[valid] <= 1)).all(), "Invalid or missing Stage2 value")
    require((~failed | np.isnan(first) | passed).all(), "Failure with a rejected gate")
    gate = np.where(np.isnan(first), np.nan, passed).astype("f4")
    labels = np.zeros((n, 21), dtype="f4")
    labels[valid] = second[valid].astype("f8") >= np.asarray(cutoffs, dtype="f8")
    classified = labels.any(axis=1).astype("f4")
    status = np.where(
        passed, np.where(classified, "Inc_called", "Inc_no_call"), "Unclassified"
    ).astype("U12")
    status[failed] = "failed"
    labels[failed] = classified[failed] = np.nan
    return dict(
        zip(ARRAYS, (first, second, gate, labels, status, classified, 1 - classified), strict=True)
    )


class UnitPredictionError(ValueError):
    """A model adapter may report a specifically attributable unit-local failure."""


class _BatchError(Exception):
    """An unclassified numerical exception still needs a successful control."""


def _positive(model, block, stage):
    try:
        result = model.predict_proba(block)
    except (FloatingPointError, ValueError) as exc:
        if error_code(exc) == 31:
            raise Error(31, str(exc)) from exc
        raise _BatchError(str(exc)) from exc
    if stage == 1:
        require(
            list(model.classes_) == [0, 1]
            and isinstance(result, np.ndarray)
            and result.shape == (len(block), 2),
            "Stage1 model interface",
            30,
        )
        return result[:, 1].astype("f4")
    require(isinstance(result, list) and len(result) == 21, "Stage2 interface", 30)
    cols = []
    for labels, values in zip(model.classes_, result, strict=True):
        require(
            set(labels).issubset({0, 1}) and values.shape == (len(block), len(labels)),
            "Stage2 class structure",
            30,
        )
        cols.append(values[:, list(labels).index(1)] if 1 in labels else np.zeros(len(block)))
    return np.column_stack(cols).astype("f4")


def _predict(model, features, ids, dest, stage, failures):
    try:
        values = _positive(model, features[ids], stage)
    except _BatchError as exc:
        if len(ids) > 1:
            for ix in ids:
                _predict(model, features, np.array([ix]), dest, stage, failures)
            return
        failures[int(ids[0])] = {
            "stage": stage,
            "cause": str(exc)[:240] or type(exc.__cause__).__name__,
            "evidence": "unit_error"
            if isinstance(exc.__cause__, UnitPredictionError)
            else "isolated_exception",
        }
        return
    for ix, value in zip(ids, values, strict=True):
        if np.isfinite(value).all() and np.min(value) >= 0 and np.max(value) <= 1:
            dest[ix] = value
        else:
            failures[int(ix)] = {
                "stage": stage,
                "cause": "invalid_probability",
                "evidence": "invalid_row",
            }


def _run_stage(files, arrays, features, cfg, failures, monitor, stage, count, lengths=None):
    monitor.begin(f"predict.stage{stage}", count, "batch=0")
    if not count:
        return
    import joblib

    model = joblib.load(files[f"stage{stage}.joblib"], mmap_mode="r")
    require(
        model.n_features_in_ == 1536
        and len(model.estimators_) == 500
        and model.n_outputs_ == (1 if stage == 1 else 21),
        "Unexpected frozen RF structure",
        11,
    )
    model.n_jobs = 1
    done = bases = 0
    for start in range(0, len(features), cfg["rf_block"]):
        ids = np.arange(start, min(start + cfg["rf_block"], len(features)))
        sizes = [next(lengths) for _ in ids] if lengths is not None else []
        if stage == 2:
            ids = ids[arrays["stage1"][ids] >= 0.5]
        if len(ids):
            _predict(model, features, ids, arrays[f"stage{stage}"], stage, failures)
            done += len(ids)
            if sizes:
                bases += sum(sizes[i - start] for i in ids)
            monitor.tick(done, f"batch={len(ids)}", bases)
    monitor.emit()
    require(done == count, "Stage count")
    stage_bad = [f for f in failures.values() if f["stage"] == stage]
    if len(stage_bad) == count and any(f["evidence"] == "isolated_exception" for f in stage_bad):
        raise Error(30, "No successful control for model exception")
    # Count all planned positions, including successful Stage1 rejections.
    require(len(failures) < len(features), "All planned units failed", 30)
    del model
    gc.collect()


def load_arrays(path, n):
    """Read our uncompressed NPY members in place, without unpacking N rows to RAM."""
    arrays = {}
    with zipfile.ZipFile(path) as archive, path.open("rb") as raw:
        require(sorted(archive.namelist()) == sorted(k + ".npy" for k in ARRAYS), "NPZ members")
        for key in ARRAYS:
            info = archive.getinfo(key + ".npy")
            require(info.compress_type == zipfile.ZIP_STORED, "Unexpected compression")
            raw.seek(info.header_offset)
            header = raw.read(30)
            require(header.startswith(b"PK\x03\x04"), "Invalid ZIP header")
            raw.seek(sum(struct.unpack("<HH", header[26:])), 1)
            start = raw.tell()
            require(np.lib.format.read_magic(raw) == (1, 0), "Unsupported NPY")
            shape, fortran, dtype = np.lib.format.read_array_header_1_0(raw)
            require(
                (shape, dtype) == shape_type(key, n)
                and not fortran
                and raw.tell() - start + int(np.prod(shape)) * dtype.itemsize == info.file_size,
                "Array shape or type: " + key,
            )
            arrays[key] = np.memmap(path, mode="r", offset=raw.tell(), shape=shape, dtype=dtype)
    return arrays


def check_prediction(folder, n):
    meta = read_json(folder / P_META)
    require(
        meta["probabilities_sha256"] == sha(folder / PROBS)
        and meta["row_count"] == n
        and meta["labels"] == contract()["predict"]["labels"]
        and meta["thresholds"] == thresholds()
        and meta["threshold_stage1"] == 0.5,
        "Prediction receipt",
    )
    arrays = load_arrays(folder / PROBS, n)
    failures = {v["feature_index"]: v for v in meta["failures"]}
    require(len(failures) == len(meta["failures"]) < n, "Failure count")
    for pos, detail in failures.items():
        require(
            0 <= pos < n
            and detail["cause"]
            and detail["stage"] in (1, 2)
            and bool(np.isnan(arrays["stage1"][pos])) == (detail["stage"] == 1),
            "Invalid failure evidence",
        )
    for i, row in enumerate(table(folder / INDEX, INDEX_FIELDS)):
        if i in failures:
            require(row["unit_id"] == failures[i]["unit_id"], "Failure position")
    for i in range(0, n, 1024):
        sl = slice(i, min(n, i + 1024))
        mask = np.array([j in failures for j in range(i, sl.stop)])
        expected = decide(arrays["stage1"][sl], arrays["stage2"][sl], meta["thresholds"], mask)
        for key in ARRAYS[2:]:
            require(
                np.array_equal(expected[key], arrays[key][sl], equal_nan=key != "internal_status"),
                f"Prediction mismatch: {key}",
            )
    return arrays


def save_prediction(folder, out, n, cfg, context, monitor):
    monitor.begin("predict", n, "checking features and RF")
    features = validate_features(folder, n)
    files = verified_assets(cfg, "predict")
    cuts = thresholds()
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    if 0 < soft < 32768:
        resource.setrlimit(resource.RLIMIT_NOFILE, (min(32768, hard) if hard > 0 else 32768, hard))
    space(out, n * 600 + 65536)
    (out / PROBS).parent.mkdir(parents=True, exist_ok=True)
    failures = {}
    with TemporaryDirectory(dir=out) as tmp:
        arrays = {}
        for key in ARRAYS:
            shape, dtype = shape_type(key, n)
            arrays[key] = np.memmap(tmp + "/" + key, dtype=dtype, mode="w+", shape=shape)
        arrays["stage1"].fill(np.nan)
        arrays["stage2"].fill(np.nan)
        try:

            def lengths():
                return (int(row["unit_length_bp"]) for row in table(folder / INDEX, INDEX_FIELDS))

            _run_stage(files, arrays, features, cfg, failures, monitor, 1, n, lengths())
            passed = sum(
                int(np.count_nonzero(arrays["stage1"][j : j + 4096] >= 0.5))
                for j in range(0, n, 4096)
            )
            _run_stage(files, arrays, features, cfg, failures, monitor, 2, passed, lengths())
        except (Error, MemoryError, OSError):
            raise
        except Exception as exc:
            raise Error(31 if error_code(exc) == 31 else 30, str(exc)) from exc
        for i in range(0, n, cfg["rf_block"]):
            sl = slice(i, min(n, i + cfg["rf_block"]))
            mask = np.array([j in failures for j in range(i, sl.stop)])
            rows = decide(arrays["stage1"][sl], arrays["stage2"][sl], cuts, mask)
            for key in ARRAYS[2:]:
                arrays[key][sl] = rows[key]
        np.savez(out / PROBS, **arrays)
        # WSL DrvFS cannot remove the directory while its mapped files remain open.
        del rows, arrays
        gc.collect()
    details = [
        dict(feature_index=i, unit_id=row["unit_id"], **failures[i])
        for i, row in enumerate(table(folder / INDEX, INDEX_FIELDS))
        if i in failures
    ]
    meta = dict(
        context,
        row_count=n,
        gate_count=passed,
        failures=details,
        threshold_stage1=0.5,
        thresholds=cuts,
        labels=contract()["predict"]["labels"],
        features_receipt_sha256=sha(folder / F_META),
        probabilities_sha256=sha(out / PROBS),
        metrics=monitor.metrics(),
    )
    write_json(out / P_META, meta)
