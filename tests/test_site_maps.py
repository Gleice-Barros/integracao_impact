import pytest

from integracao_impact.mappings import site_maps
from integracao_impact.mappings.site_maps import site_code_for


@pytest.fixture
def mapping(monkeypatch):
    monkeypatch.setattr(site_maps, "SITE_CODE_MAPPING", {"367": "3"})


def test_site_comes_from_record_id_prefix(mapping):
    assert site_code_for("367-5") == "3"


@pytest.mark.parametrize("record_id", ["999-1", "3675", ""])
def test_unmapped_site_stops_with_alert(caplog, mapping, record_id):
    with pytest.raises(RuntimeError, match="Site not mapped"):
        site_code_for(record_id)
    assert "SITE NOT MAPPED" in caplog.text
