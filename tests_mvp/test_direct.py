import pytest

from incfinder.models import assets, compute
from incfinder.table import labels, render, THRESHOLDS


def test_exact_thresholds():
    assert labels(list(THRESHOLDS.values())) == list(THRESHOLDS)
    assert labels([.39, .24] + [0] * 19) == ["Inc18"]


@pytest.mark.parametrize("first,expected", [(0.5, "Inc18"), (.49, "Inc Unclassified")])
def test_direct(first, expected):
    row = dict(row_index=0, header="a", reason="", length_bp=200, parts=[[1,200,0]])
    fields = render(row, "direct", [[first, .4] + [0] * 20])
    assert fields["result"] == expected
    assert fields["Inc18"] == "NA"


def test_no_substitution(tmp_path):
    with pytest.raises(ValueError, match="configuration required"):
        compute(None, None, "direct", tmp_path, 1)
    with pytest.raises(ValueError, match="missing model"):
        assets(dict.fromkeys(("rf_dir", "nt_dir", "vendor_dir"), str(tmp_path)))


def test_peer_imports(tmp_path):
    from incfinder.models import upstream
    files = {}
    for name, text in [
        ("__init__.py", ""),
        ("configuration_ntv3_pretrained.py", "marker = 123"),
        ("modeling_ntv3_pretrained.py", "from .configuration_ntv3_pretrained import marker"),
        ("tokenization_ntv3.py", ""),
    ]:
        files[name] = tmp_path / name
        files[name].write_text(text)
    assert upstream(files)[1].marker == 123
