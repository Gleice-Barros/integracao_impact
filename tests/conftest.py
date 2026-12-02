import pytest


@pytest.fixture(autouse=True)
def isolated_state(tmp_path, monkeypatch):
    """Cada teste usa a sua própria memória (nunca o data/state.db real)."""
    monkeypatch.setenv("STATE_DB_PATH", str(tmp_path / "state.db"))
