import pytest


@pytest.fixture(autouse=True)
def isolated_state(tmp_path, monkeypatch):
    """Cada teste usa a sua própria memória (nunca o data/state.db real)."""
    monkeypatch.setenv("STATE_DB_PATH", str(tmp_path / "state.db"))


@pytest.fixture(autouse=True)
def test_site(monkeypatch):
    """Registros de teste (IMP-001) usam um centro fictício."""
    from integracao_impact.mappings import site_maps

    monkeypatch.setitem(site_maps.SITE_CODE_MAPPING, "IMP", "3")
