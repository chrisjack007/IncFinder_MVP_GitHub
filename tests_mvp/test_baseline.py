"""Check frozen public expectations without importing the production constants."""
import hashlib
from pathlib import Path

import pytest

from incfinder import pipeline
from incfinder.table import COLUMNS, labels


def test_frozen_labels():
    order = ("Inc18 IncC IncFIA IncFIB IncFIC IncFII IncHI1 IncHI2 IncI IncK IncL "
             "IncN IncP IncQ IncR IncU IncX1 IncX3 IncX_other IncY Inc_other").split()
    cutoffs = [39, 25, 31, 43, 21, 33, 24, 27, 21, 20, 17, 21, 22, 17, 18, 17, 15, 15, 19, 18, 24]
    assert COLUMNS[12:33] == order
    assert labels([n / 100 for n in cutoffs]) == order
    assert labels([n / 100 - 1e-8 for n in cutoffs]) == []


def test_frozen_asset_list():
    table = Path(pipeline.__file__).with_name("identity.tsv").read_bytes()
    expected = "eb30a1393ed7369a611ccee6c0454d081d2ebe20d8d9f20b7bfeb120f31f7754"
    assert len(table.splitlines()) == 13
    assert hashlib.sha256(table).hexdigest() == pipeline.IDENTITY == expected


@pytest.mark.parametrize("step", [1, 2])
def test_interrupted_rename(step, tmp_path, monkeypatch):
    source = tmp_path / "input.fa"
    source.write_bytes(b">x\nAA\n")
    original = pipeline.os.rename
    calls = 0

    def stop_at(src, dst):
        nonlocal calls
        calls += 1
        if calls == step:
            raise OSError("rename interrupted")
        original(src, dst)

    with monkeypatch.context() as patch:
        patch.setattr(pipeline.os, "rename", stop_at)
        with pytest.raises(OSError, match="rename interrupted"):
            pipeline.run(source, "direct", tmp_path)
    assert not list(tmp_path.glob("results/*"))
    work, = (tmp_path / ".work").iterdir()
    with pytest.raises(ValueError, match="unpublished"):
        pipeline.verify(work, source)
    fresh = pipeline.run(source, "direct", tmp_path)
    assert fresh["run_id"] != work.name
    assert pipeline.verify(Path(fresh["directory"]), source, Path(fresh["receipt"]))["verified"]
