import pytest


@pytest.fixture(autouse=True)
def isolate_configured_data_root(monkeypatch, tmp_path_factory):
    """Keep offline CLI and default-root API tests away from the user's logbook."""
    monkeypatch.setenv("UAS_DATA_DIR", str(tmp_path_factory.getbasetemp() / "cli-data"))
