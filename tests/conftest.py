import pytest

from screentracker.config.manager import ConfigManager
from screentracker.database import Database
from screentracker.tracker.backends import WindowInfo


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    """Every test gets its own data directory."""
    monkeypatch.setenv("SCREENTRACKER_HOME", str(tmp_path / "home"))
    return tmp_path / "home"


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "test.db")
    yield database
    database.close()


@pytest.fixture
def config():
    return ConfigManager()


class FakeClock:
    def __init__(self, start: float):
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class FakeProbe:
    name = "fake"
    detail = "fake"

    def __init__(self):
        self.window = WindowInfo("Code", "code", "main.py - Visual Studio Code")
        self.idle = 0.0
        self.locked = False
        self.inhibited = False
        self.apps = ["Code", "Firefox"]

    def focused_window(self):
        return self.window

    def open_apps(self):
        return list(self.apps)

    def idle_seconds(self):
        return self.idle

    def is_locked(self):
        return self.locked

    def idle_inhibited(self):
        return self.inhibited


class FakeNotifier:
    def __init__(self):
        self.sent = []
        self.enabled = True

    def send(self, title, body, urgency="normal"):
        self.sent.append((title, body))
