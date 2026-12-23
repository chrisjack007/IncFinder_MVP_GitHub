"""No success result on an interrupted or contested publication."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import pytest
from incfinder import pipeline


@pytest.fixture
def sample(tmp_path):
    path = tmp_path / "in"
    path.write_bytes(b">a\nNNN\n")
    return path


@pytest.mark.parametrize("error", [OSError("write failed"), KeyboardInterrupt()])
def test_interrupted(tmp_path, sample, monkeypatch, error):
    original = pipeline.produce
    def broken(*args):
        original(*args)
        raise error
    with monkeypatch.context() as m:
        m.setattr(pipeline, "produce", broken)
        with pytest.raises(type(error)):
            pipeline.run(sample, "weighted", tmp_path)
    assert not list(tmp_path.glob("results/*"))
    assert not list(tmp_path.rglob("run.json"))
    a, b = [Path(pipeline.run(sample, "weighted", tmp_path)["directory"]) for _ in range(2)]
    assert (a/pipeline.TABLE).read_bytes() == (b/pipeline.TABLE).read_bytes()


def test_contention(tmp_path, sample, monkeypatch):
    fixed = pipeline.uuid.uuid4()
    monkeypatch.setattr(pipeline.uuid, "uuid4", lambda: fixed)
    def attempt():
        try:
            return pipeline.run(sample, "weighted", tmp_path)
        except (FileExistsError, ValueError):
            return None
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda _: attempt(), range(2)))
    assert sum(bool(result) for result in outcomes) == 1
    assert len(list(tmp_path.glob("results/*"))) == 1
    assert attempt() is None
    assert pipeline.verify(tmp_path/"results"/fixed.hex, sample)["verified"]


def test_manifest_anchor(tmp_path, sample):
    result = pipeline.run(sample, "direct", tmp_path)
    folder = Path(result["directory"])
    manifest = folder / "run.json"
    manifest.write_text(manifest.read_text() + "\n")
    with pytest.raises(ValueError, match="receipt"):
        pipeline.verify(folder, sample, Path(result["receipt"]))


def test_redigested_csv(tmp_path, sample):
    result = pipeline.run(sample, "direct", tmp_path)
    folder = Path(result["directory"])
    table = folder / pipeline.TABLE
    table.write_bytes(table.read_bytes().replace(b"unscoreable", b"predicted"))
    manifest = folder / "run.json"
    info = json.loads(manifest.read_text())
    info["files"][pipeline.TABLE] = pipeline.digest(table)
    manifest.write_text(json.dumps(info))
    with pytest.raises(ValueError, match="CSV row"):
        pipeline.verify(folder, sample)
