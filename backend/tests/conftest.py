import os

# Tests never touch the network or the developer's .env
os.environ.update(
    DATA_MODE="seeded",
    SMTP_USER="",
    SMTP_PASSWORD="",
    EMAIL_FROM="",
    ADMIN_TOKEN="",
    UPSTOX_ACCESS_TOKEN="",
    BRIEF_ENABLED="true",
    BRIEF_TIME="08:00",
    BRIEF_DAYS="daily",
)

import pytest  # noqa: E402

from app import clock  # noqa: E402
from app.settings import Settings, get_settings  # noqa: E402

Settings.model_config["env_file"] = None


@pytest.fixture(autouse=True)
def settings(tmp_path, monkeypatch):
    """Fresh settings per test with a private data folder."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    (tmp_path / "data").mkdir()
    get_settings.cache_clear()
    clock.load_holidays()
    yield get_settings()
    get_settings.cache_clear()
