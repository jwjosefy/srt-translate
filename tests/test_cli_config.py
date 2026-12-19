import json
import shutil
from pathlib import Path

import pytest

from srt_translate import srtio
from srt_translate.cli import main
from srt_translate.config import user_config_path

FAKE = Path(__file__).parent / "fake_generic.py"


@pytest.fixture
def movie(tmp_path, fixtures):
    path = tmp_path / "FILME.en.srt"
    shutil.copy(fixtures / "sample.srt", path)
    return path


def translate(movie, tmp_path, *extra):
    return main([str(movie), "--cache-dir", str(tmp_path / "cache"), *extra])


def test_config_set_get_show(isolated_config, capsys):
    assert main(["config", "set", "target_language", "es"]) == 0
    assert main(["config", "set", "ui_language", "es"]) == 0
    capsys.readouterr()
    assert main(["config", "get", "target_language"]) == 0
    assert capsys.readouterr().out.strip() == "es"
    assert main(["config", "show", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["values"]["ui_language"] == "es"


def test_config_get_missing(isolated_config, capsys):
    assert main(["config", "get", "model"]) == 1
    assert "não está definida" in capsys.readouterr().err


def test_config_path(isolated_config, capsys):
    assert main(["config", "path"]) == 0
    assert Path(capsys.readouterr().out.strip()) == user_config_path()


def test_setup_non_interactive(isolated_config, capsys):
    rc = main(["setup", "--engine", "generic", "--engine-cmd", "ollama run qwen3",
               "--target", "es", "--ui", "es", "--yes"])
    assert rc == 0
    text = user_config_path().read_text(encoding="utf-8")
    assert 'engine = "generic"' in text and 'target_language = "es"' in text
    assert 'engine_cmd = "ollama run qwen3"' in text and 'ui_language = "es"' in text


def test_setup_generic_requires_command(isolated_config, capsys):
    assert main(["setup", "--engine", "generic", "--target", "es", "--yes"]) == 2
    assert "engine-cmd" in capsys.readouterr().err


def test_translate_with_generic_engine(isolated_config, movie, tmp_path):
    rc = translate(movie, tmp_path, "--target", "pt-BR", "--engine", "generic",
                   "--engine-cmd", str(FAKE))
    assert rc == 0
    out = tmp_path / "FILME.pt-BR.srt"
    assert out.exists()
    assert "GEN Where's Jane?" in out.read_text(encoding="utf-8-sig")


def test_target_comes_from_config(isolated_config, movie, tmp_path):
    assert main(["config", "set", "target_language", "es"]) == 0
    assert main(["config", "set", "engine", "generic"]) == 0
    assert main(["config", "set", "engine_cmd", str(FAKE)]) == 0
    assert translate(movie, tmp_path) == 0
    assert (tmp_path / "FILME.es.srt").exists()


def test_flag_overrides_config(isolated_config, movie, tmp_path):
    assert main(["config", "set", "target_language", "es"]) == 0
    assert translate(movie, tmp_path, "--target", "pt-BR", "--engine", "generic",
                     "--engine-cmd", str(FAKE)) == 0
    assert (tmp_path / "FILME.pt-BR.srt").exists()


def test_no_config_ignores_saved_target(isolated_config, movie, tmp_path, capsys):
    assert main(["config", "set", "target_language", "es"]) == 0
    capsys.readouterr()
    assert translate(movie, tmp_path, "--no-config") == 2
    assert "setup" in capsys.readouterr().err


def test_missing_target_is_usage_error(isolated_config, movie, tmp_path, capsys):
    assert translate(movie, tmp_path) == 2
    assert "setup" in capsys.readouterr().err


def test_ui_language_flag_changes_report(isolated_config, movie, tmp_path):
    assert translate(movie, tmp_path, "--target", "pt-BR", "--engine", "generic",
                     "--engine-cmd", str(FAKE), "--ui-language", "en") == 0
    report = (tmp_path / "FILME.pt-BR.srt.report.txt").read_text(encoding="utf-8-sig")
    assert "srt-translate report" in report and "Translated:" in report


def test_ui_language_from_config(isolated_config, movie, tmp_path):
    assert main(["config", "set", "ui_language", "es"]) == 0
    assert translate(movie, tmp_path, "--target", "pt-BR", "--engine", "generic",
                     "--engine-cmd", str(FAKE)) == 0
    report = (tmp_path / "FILME.pt-BR.srt.report.txt").read_text(encoding="utf-8-sig")
    assert "Informe de srt-translate" in report and "Traducidas:" in report


def test_split_long_end_to_end(isolated_config, movie, tmp_path):
    assert translate(movie, tmp_path, "--target", "pt-BR", "--engine", "generic",
                     "--engine-cmd", str(FAKE), "--split-long", "--max-cps", "5") == 0
    out = srtio.read(tmp_path / "FILME.pt-BR.srt")
    orig = srtio.read(movie)
    assert len(out.cues) > len(orig.cues)
    assert [c.srt_index for c in out.cues] == [str(i + 1) for i in range(len(out.cues))]
    report = (tmp_path / "FILME.pt-BR.srt.report.txt").read_text(encoding="utf-8-sig")
    assert "CUES DIVIDIDAS" in report


def _run_calls(log):
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]


def test_auto_glossary_end_to_end(isolated_config, movie, tmp_path, monkeypatch):
    log = tmp_path / "calls.jsonl"
    monkeypatch.setenv("FAKE_GENERIC_LOG", str(log))
    cmd = ("--target", "pt-BR", "--engine", "generic", "--engine-cmd", str(FAKE),
           "--auto-glossary")
    assert translate(movie, tmp_path, *cmd) == 0

    sidecar = tmp_path / "FILME.pt-BR.glossary.tsv"
    terms = dict(line.split("\t") for line in sidecar.read_text(encoding="utf-8").splitlines())
    assert terms == {"WARDEX": "WARDEX", "Jane": "Jane"}

    calls = _run_calls(log)
    assert calls[0]["payload"]["task"] == "glossary"
    translation = next(c for c in calls if c["payload"].get("task") != "glossary")
    assert translation["payload"]["glossary"]["WARDEX"] == "WARDEX"

    # 2ª rodada: glossário e tradução vêm do cache, sem chamadas novas
    assert translate(movie, tmp_path, *cmd, "--overwrite") == 0
    assert len(_run_calls(log)) == len(calls)


def test_auto_glossary_manual_wins(isolated_config, movie, tmp_path, monkeypatch):
    log = tmp_path / "calls.jsonl"
    monkeypatch.setenv("FAKE_GENERIC_LOG", str(log))
    manual = tmp_path / "manual.tsv"
    manual.write_text("Jane\tJoana\n", encoding="utf-8")
    assert translate(movie, tmp_path, "--target", "pt-BR", "--engine", "generic",
                     "--engine-cmd", str(FAKE), "--auto-glossary",
                     "--glossary", str(manual)) == 0
    translation = next(c for c in _run_calls(log) if c["payload"].get("task") != "glossary")
    assert translation["payload"]["glossary"]["Jane"] == "Joana"


def test_ass_input_end_to_end(isolated_config, tmp_path):
    src = tmp_path / "FILME.en.ass"
    src.write_text(
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        "Dialogue: 0,0:00:01.00,0:00:03.00,Default,,0,0,0,,Hello there\n"
        "Dialogue: 0,0:00:04.00,0:00:06.00,Default,,0,0,0,,{\\an8}SIGN\n",
        encoding="utf-8")
    assert translate(src, tmp_path, "--target", "pt-BR", "--engine", "generic",
                     "--engine-cmd", str(FAKE)) == 0
    out = tmp_path / "FILME.pt-BR.srt"
    text = out.read_text(encoding="utf-8-sig")
    assert "GEN Hello there" in text and "GEN SIGN" in text
