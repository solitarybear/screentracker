import json

from screentracker.config.manager import ConfigManager


def test_defaults_created_and_loaded(isolated_home):
    cfg = ConfigManager().load()
    assert cfg["idle_timeout"] == 300
    assert "Development" in cfg["categories"]
    assert (isolated_home / "config" / "settings.json").exists()


def test_invalid_values_are_coerced(isolated_home):
    mgr = ConfigManager()
    mgr.path.write_text(json.dumps({
        "idle_timeout": "abc", "sample_interval": 0.0001, "daily_limits": {"YouTube": "30", "x": -1},
        "track_interval": 2.0,
    }))
    cfg = mgr.load()
    assert cfg["idle_timeout"] == 300
    assert cfg["sample_interval"] == 0.5
    assert cfg["daily_limits"] == {"YouTube": 30}


def test_legacy_key_migrated(isolated_home):
    mgr = ConfigManager()
    mgr.path.write_text(json.dumps({"track_interval": 2.0}))
    assert mgr.load()["sample_interval"] == 2.0


def test_corrupt_file_falls_back_to_defaults(isolated_home):
    mgr = ConfigManager()
    mgr.path.write_text("{not json")
    assert mgr.load()["idle_timeout"] == 300


def test_update_roundtrip(isolated_home):
    mgr = ConfigManager()
    mgr.update(idle_timeout=120, excluded_apps=["KeePassXC"])
    cfg = ConfigManager().load()
    assert cfg["idle_timeout"] == 120
    assert cfg["excluded_apps"] == ["KeePassXC"]


def test_old_default_colours_move_to_new_palette(isolated_home):
    mgr = ConfigManager()
    mgr.path.write_text(json.dumps({"categories": {
        "Development": {"type": "productive", "color": "#4f8cff"},
        "Mine": {"type": "neutral", "color": "#123456"},
    }}))
    cats = mgr.load()["categories"]
    assert cats["Development"]["color"] == "#6C8CFF"
    assert cats["Mine"]["color"] == "#123456"  # custom colours are left alone
