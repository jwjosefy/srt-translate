"""--help (e erros do argparse) no idioma da interface."""

import pytest

from srt_translate import extract, resync
from srt_translate.cli import main
from srt_translate.config import update_file, user_config_path


def help_text(capsys, fn, argv) -> str:
    with pytest.raises(SystemExit) as exc:
        fn(argv)
    assert exc.value.code == 0
    return capsys.readouterr().out


def test_help_default_is_pt_br(capsys, isolated_config):
    out = help_text(capsys, main, ["--help"])
    assert "uso: srt-translate" in out
    assert "opções:" in out and "argumentos posicionais:" in out
    assert "mostra esta ajuda e sai" in out


def test_help_follows_ui_language_flag(capsys, isolated_config):
    out = help_text(capsys, main, ["--ui-language", "es", "--help"])
    assert "uso: srt-translate" in out
    assert "opciones:" in out and "argumentos posicionales:" in out
    assert "muestra esta ayuda y sale" in out


def test_help_follows_ui_language_equals_form(capsys, isolated_config):
    out = help_text(capsys, main, ["--ui-language=en", "--help"])
    assert "usage: srt-translate" in out
    assert "options:" in out and "show this help message and exit" in out


def test_help_follows_saved_config(capsys, isolated_config):
    update_file(user_config_path(), {"ui_language": "en"})
    out = help_text(capsys, main, ["--help"])
    assert "usage: srt-translate" in out


def test_help_follows_env(capsys, isolated_config, monkeypatch):
    monkeypatch.setenv("SRT_TRANSLATE_UI_LANGUAGE", "es")
    out = help_text(capsys, main, ["--help"])
    assert "opciones:" in out


def test_help_follows_explicit_config(capsys, isolated_config, tmp_path):
    path = tmp_path / "custom.toml"
    update_file(path, {"ui_language": "en"})
    out = help_text(capsys, main, ["--config", str(path), "--help"])
    assert "usage: srt-translate" in out


def test_subcommand_help_is_localized(capsys, isolated_config):
    for fn in (extract.main, resync.main):
        out = help_text(capsys, fn, ["--ui-language", "es", "--help"])
        assert "uso: srt-translate" in out and "opciones:" in out


def test_config_and_setup_help_use_config_language(capsys, isolated_config):
    update_file(user_config_path(), {"ui_language": "en"})
    for argv in (["config", "--help"], ["setup", "--help"], ["config", "set", "--help"]):
        out = help_text(capsys, main, argv)
        assert "usage: srt-translate" in out and "options:" in out


def test_argparse_error_is_localized(capsys, isolated_config):
    with pytest.raises(SystemExit) as exc:
        main(["--ui-language", "en", "--nope"])
    assert exc.value.code == 2
    err = capsys.readouterr().err
    assert "usage: srt-translate" in err and "error:" in err
