"""Exercise vendor loading using four synthetic files and a stand-in for torch."""
import hashlib
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

from incfinder import models


@pytest.fixture
def vendor(tmp_path, monkeypatch):
    folder = tmp_path / "vendor"
    folder.mkdir()
    scripts = {
        "__init__.py": "",
        "configuration_ntv3_pretrained.py": (
            "class Ntv3PreTrainedConfig:\n"
            "    @classmethod\n"
            "    def from_json_file(cls, path): return cls()\n"
        ),
        "modeling_ntv3_pretrained.py": (
            "class NTv3PreTrained:\n"
            "    @classmethod\n"
            "    def from_pretrained(cls, *args, **kwargs): return cls()\n"
            "    def eval(self): return self\n"
            "    def to(self, device): return self\n"
            "    def peer(self):\n"
            "        from .configuration_ntv3_pretrained import Ntv3PreTrainedConfig\n"
            "        return Ntv3PreTrainedConfig.__module__\n"
        ),
        "tokenization_ntv3.py": (
            "class NTv3Tokenizer:\n"
            "    def __init__(self, vocab_file): pass\n"
        ),
    }
    files = {}
    identity = []
    for name, text in scripts.items():
        data = text.encode()
        file = folder / name
        file.write_bytes(data)
        files[name] = file
        identity.append((hashlib.sha256(data).hexdigest(), str(len(data)), name))
    files.update({name: tmp_path / name for name in ("config.json", "vocab.json", "model.safetensors")})
    monkeypatch.setattr(models, "asset_identity", lambda: identity)
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(float32=object()))
    monkeypatch.setattr(sys, "dont_write_bytecode", False)
    return folder, files


def test_verified_vendor_isolated_on_repeated_load(vendor):
    folder, files = vendor
    before = {p.name: p.read_bytes() for p in folder.iterdir()}
    namespaces = []
    for _ in range(2):
        with models.load_encoder(files, "cpu") as (_, model):
            peer = sys.modules[model.peer()]
            location = Path(peer.__file__).parent
            assert location != folder and location.is_dir()
            namespace = peer.__package__
            namespaces.append(namespace)
            assert all((location / name).read_bytes() == data for name, data in before.items())
        assert not location.exists()
        assert not any(name == namespace or name.startswith(namespace + ".") for name in sys.modules)
        assert {p.name: p.read_bytes() for p in folder.iterdir()} == before
    assert namespaces[0] != namespaces[1]


def test_changed_vendor_rejected_before_import(vendor):
    _, files = vendor
    files["tokenization_ntv3.py"].write_text("raise AssertionError('unverified module executed')\n")
    with pytest.raises(ValueError, match="vendor source hash mismatch: tokenization_ntv3.py"):
        with models.load_encoder(files, "cpu"):
            pytest.fail("changed source accepted")
