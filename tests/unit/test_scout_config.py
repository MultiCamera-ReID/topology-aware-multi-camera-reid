from app.core.config import load_settings


def test_scout_configuration(tmp_path, monkeypatch):
    monkeypatch.setenv("SCOUT_ROOT", "")
    settings = load_settings()
    assert settings.scout_root is None
    assert settings.model_config["reid"]["name"] == "clip_reid"
    monkeypatch.setenv("SCOUT_ROOT", str(tmp_path))
    assert load_settings().scout_root == tmp_path
