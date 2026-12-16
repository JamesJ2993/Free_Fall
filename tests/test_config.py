from freefall.config import defaults, load_config


def test_first_run_writes_defaults(tmp_path):
    path = tmp_path / "Freefall" / "config.toml"
    cfg = load_config(path)
    assert path.exists()
    assert cfg["claude"]["model"] == "claude-opus-5-5"
    assert cfg["screen"]["monitor"] == 0


def test_user_values_override_defaults(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text('[claude]\neffort = "low"\n[safety]\nblocked_apps = ["Bank"]\n', encoding="utf-8")
    cfg = load_config(path)
    assert cfg["claude"]["effort"] == "low"
    assert cfg["claude"]["model"] == defaults()["claude"]["model"]
    assert cfg["safety"]["blocked_apps"] == ["Bank"]
