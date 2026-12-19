import shutil
from pathlib import Path

import pytest

from srt_translate import srtio
from srt_translate.cli import default_output, load_glossary, main


@pytest.mark.parametrize("name,target,expected", [
    ("FILME.srt", "pt-BR", "FILME.pt-BR.srt"),
    ("FILME.en.srt", "pt-BR", "FILME.pt-BR.srt"),
    ("FILME.eng.srt", "es", "FILME.es.srt"),
    ("FILME.en.ass", "pt-BR", "FILME.pt-BR.srt"),
    ("FILME.en.vtt", "pt-BR", "FILME.pt-BR.srt"),
    ("Movie.2023.1080p.srt", "pt-BR", "Movie.2023.1080p.pt-BR.srt"),
    ("Batman.and.the.srt", "pt-BR", "Batman.and.the.pt-BR.srt"),  # "the" não é idioma
])
def test_default_output(name, target, expected):
    assert default_output(Path("C:/x") / name, target).name == expected


def test_load_glossary(tmp_path):
    p = tmp_path / "g.tsv"
    p.write_text("# comentário\nWARDEX\nBlue Book\tLivro Azul\n\n", encoding="utf-8")
    assert load_glossary(p) == {"WARDEX": "WARDEX", "Blue Book": "Livro Azul"}


@pytest.fixture
def movie(tmp_path, fixtures):
    path = tmp_path / "FILME.en.srt"
    shutil.copy(fixtures / "sample.srt", path)
    return path


def cli(fake, movie, tmp_path, *extra):
    return main([str(movie), "--target", "pt-BR", "--claude-cmd", fake.script,
                 "--cache-dir", str(tmp_path / "cache"), *extra])


def test_end_to_end(fake, movie, tmp_path):
    assert cli(fake, movie, tmp_path) == 0
    out = tmp_path / "FILME.pt-BR.srt"
    data = out.read_bytes()
    assert data.startswith(srtio.UTF8_BOM)
    translated = srtio.parse(data)
    original = srtio.read(movie)
    assert [c.timing_line for c in translated.cues] == [c.timing_line for c in original.cues]
    assert translated.cues[0].text == "PT Where's Jane?"
    assert translated.cues[4].text == "♪ ♪"
    report = (tmp_path / "FILME.pt-BR.srt.report.txt").read_text(encoding="utf-8-sig")
    assert "Traduzidas:             7" in report


def test_refuses_to_overwrite(fake, movie, tmp_path):
    (tmp_path / "FILME.pt-BR.srt").write_text("x")
    assert cli(fake, movie, tmp_path) == 2
    assert cli(fake, movie, tmp_path, "--overwrite") == 0


def test_partial_failure_exit_code(fake, movie, tmp_path):
    fake.mode("bad_tags")
    assert cli(fake, movie, tmp_path, "--retries", "0") == 1
    assert (tmp_path / "FILME.pt-BR.srt").exists()
    report = (tmp_path / "FILME.pt-BR.srt.report.txt").read_text(encoding="utf-8-sig")
    assert "CUES QUE FICARAM NO ORIGINAL" in report


def test_strict_does_not_write(fake, movie, tmp_path):
    fake.mode("bad_tags")
    assert cli(fake, movie, tmp_path, "--retries", "0", "--strict") == 1
    assert not (tmp_path / "FILME.pt-BR.srt").exists()
    assert (tmp_path / "FILME.pt-BR.srt.report.txt").exists()


def test_fatal_exit_code(fake, movie, tmp_path):
    fake.mode("auth")
    assert cli(fake, movie, tmp_path) == 3
    assert not (tmp_path / "FILME.pt-BR.srt").exists()


def test_alert_when_file_already_in_target_language(fake, movie, tmp_path, capsys):
    fake.mode("echo")
    assert cli(fake, movie, tmp_path) == 0
    assert "já está em pt-BR" in capsys.readouterr().err
    report = (tmp_path / "FILME.pt-BR.srt.report.txt").read_text(encoding="utf-8-sig")
    assert "já está em pt-BR" in report


def test_dry_run_does_not_call(fake, movie, tmp_path, capsys):
    assert cli(fake, movie, tmp_path, "--dry-run") == 0
    assert fake.calls() == []
    assert "Lotes: 1" in capsys.readouterr().out


def test_bad_input(tmp_path):
    p = tmp_path / "x.srt"
    p.write_text("not a subtitle")
    assert main([str(p), "--target", "pt-BR"]) == 2
    assert main([str(tmp_path / "missing.srt"), "--target", "pt-BR"]) == 2
