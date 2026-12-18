import os
from pathlib import Path

import pytest

from srt_translate.config import (ConfigError, PROJECT_FILE, Resolved, env_name, project_config_path,
                                  resolve, update_file, user_config_path, validate)


@pytest.fixture
def config_home(tmp_path, monkeypatch):
    """Isola a config do usuário numa pasta temporária (Windows e POSIX)."""
    home = tmp_path / "config-home"
    monkeypatch.setenv("APPDATA", str(home))
    monkeypatch.setenv("LOCALAPPDATA", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home))
    for key in ("engine", "model", "target_language", "ui_language", "engine_cmd", "jobs",
                "cache_dir", "glossary", "context"):
        monkeypatch.delenv(env_name(key), raising=False)
    monkeypatch.chdir(tmp_path)
    return home


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_user_config_path(config_home):
    path = user_config_path()
    assert path.parent.parent == config_home


def test_precedence_user_project_env_flag(config_home, tmp_path):
    user = write(user_config_path(), 'engine = "claude"\ntarget_language = "pt-BR"\n')
    project = write(tmp_path / PROJECT_FILE, 'target_language = "es"\nmodel = "m-project"\n')
    os.environ["SRT_TRANSLATE_MODEL"] = "m-env"

    cfg = resolve({"jobs": 8})
    assert cfg.get("engine") == "claude" and cfg.origin("engine") == "user"
    assert cfg.get("target_language") == "es" and cfg.origin("target_language") == "project"
    assert cfg.get("model") == "m-env" and cfg.origin("model") == "env"
    assert cfg.get("jobs") == 8 and cfg.origin("jobs") == "flag"
    assert cfg.files == {"user": user, "project": project}


def test_no_config_ignores_files(config_home, tmp_path):
    write(user_config_path(), 'target_language = "pt-BR"\n')
    write(tmp_path / PROJECT_FILE, 'target_language = "es"\n')
    assert resolve({}, no_config=True).values == {}


def test_explicit_config_replaces_user(config_home, tmp_path):
    write(user_config_path(), 'target_language = "pt-BR"\n')
    explicit = write(tmp_path / "custom.toml", 'target_language = "ja"\n')
    cfg = resolve({}, explicit=explicit)
    assert cfg.get("target_language") == "ja" and cfg.origin("target_language") == "user"
    assert cfg.files["user"] == explicit


def test_project_config_found_upwards(config_home, tmp_path):
    root = tmp_path / "series"
    write(root / PROJECT_FILE, 'glossary = "terms.tsv"\n')
    nested = root / "season1" / "ep1"
    nested.mkdir(parents=True)
    assert project_config_path(nested) == root / PROJECT_FILE
    cfg = resolve({}, cwd=nested)
    # caminho relativo é resolvido a partir da pasta do arquivo de config
    assert cfg.get("glossary") == str((root / "terms.tsv").resolve())


def test_update_file_set_and_unset(config_home):
    path = user_config_path()
    update_file(path, {"engine": "generic", "target_language": "es"})
    assert 'engine = "generic"' in path.read_text(encoding="utf-8")
    update_file(path, {"engine": None, "ui_language": "es"})
    text = path.read_text(encoding="utf-8")
    assert "engine" not in text and "target_language" in text and 'ui_language = "es"' in text


def test_update_file_preserves_unknown_keys(config_home):
    path = write(user_config_path(), 'custom = "keep"\nengine = "claude"\n')
    update_file(path, {"engine": "generic"})
    text = path.read_text(encoding="utf-8")
    assert "custom" in text and 'engine = "generic"' in text


def test_validate():
    assert validate("jobs", "4") == 4
    assert validate("ui_language", "es") == "es"
    with pytest.raises(ConfigError):
        validate("ui_language", "it")
    with pytest.raises(ConfigError):
        validate("jobs", "many")
    with pytest.raises(ConfigError):
        validate("nope", "x")


def test_invalid_toml_is_reported(config_home):
    write(user_config_path(), "engine = [unclosed\n")
    with pytest.raises(ConfigError, match="TOML"):
        resolve({})
