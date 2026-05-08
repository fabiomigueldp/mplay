from pathlib import Path

from mplay import paths


def test_paths_are_under_expected_env_dirs(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("MPLAY_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv("MPLAY_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("MPLAY_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("MPLAY_MUSIC_DIR", str(tmp_path / "music"))

    paths.ensure_app_dirs()

    assert paths.config_dir().is_dir()
    assert paths.data_dir().is_dir()
    assert paths.state_dir().is_dir()
    assert paths.tracks_dir().is_dir()
    assert paths.db_file() == tmp_path / "data" / "mplay.db"

