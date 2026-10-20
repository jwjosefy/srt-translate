import os
from pathlib import Path

import pytest

from srt_translate import srtio

CUE = "1\n00:00:01,000 --> 00:00:02,000\nHello.\n\n2\n00:00:03,000 --> 00:00:04,500\nBye.\n"


@pytest.mark.parametrize("name", ["sample.srt", "edge_cases.srt"])
def test_roundtrip_fixtures(fixtures, name):
    data = (fixtures / name).read_bytes()
    assert srtio.dumps(srtio.parse(data)) == data


@pytest.mark.parametrize("data", [
    CUE.encode(),
    CUE.replace("\n", "\r\n").encode(),
    srtio.UTF8_BOM + CUE.replace("\n", "\r\n").encode(),
    CUE.rstrip("\n").encode(),  # sem \n final
    (CUE + "\n\n\n").encode(),  # brancos extras no fim
    "1\n00:00:01,000 --> 00:00:02,000\nCafé, ação ♪\n".encode("utf-8"),
    "1\n00:00:01,000 --> 00:00:02,000\nCafé, ação\n".encode("cp1252"),
    ("WEBVTT-like preamble\n\n" + CUE).encode(),
])
def test_roundtrip_bytes(data):
    assert srtio.dumps(srtio.parse(data)) == data


def test_detects_format():
    srt = srtio.parse(srtio.UTF8_BOM + CUE.replace("\n", "\r\n").encode())
    assert (srt.encoding, srt.bom, srt.eol) == ("utf-8", True, "\r\n")
    srt = srtio.parse("1\n00:00:01,000 --> 00:00:02,000\nCafé\n".encode("cp1252"))
    assert srt.encoding == "cp1252"
    assert srt.cues[0].text == "Café"


def test_mixed_eol_uses_majority():
    mostly_lf = CUE.replace("Hello.\n", "Hello.\r\n").encode()
    assert srtio.parse(mostly_lf).eol == "\n"
    mostly_crlf = CUE.replace("\n", "\r\n").replace("Bye.\r\n", "Bye.\n").encode()
    assert srtio.parse(mostly_crlf).eol == "\r\n"


def test_edge_cases_structure(fixtures):
    srt = srtio.read(fixtures / "edge_cases.srt")
    assert [c.srt_index for c in srt.cues] == ["1", "1", "7", "?", "4", "5", "6", "7"]
    assert [c.pos for c in srt.cues] == list(range(8))
    empty = srt.cues[4]
    assert empty.lines == [] and len(empty.trailing) == 3
    assert srt.cues[5].text == "After several blank lines."
    assert srt.cues[6].text == "No blank line before this cue."
    assert not srt.final_newline


def test_multiline_text(fixtures):
    srt = srtio.read(fixtures / "sample.srt")
    assert srt.cues[2].text == "<i>We lost contact\nan hour ago.</i>"


def test_dumps_replaces_only_text():
    srt = srtio.parse(CUE.replace("\n", "\r\n").encode())
    out = srtio.dumps(srt, {0: "Olá.\nSegunda linha."}).decode()
    assert out == ("1\r\n00:00:01,000 --> 00:00:02,000\r\nOlá.\r\nSegunda linha.\r\n\r\n"
                   "2\r\n00:00:03,000 --> 00:00:04,500\r\nBye.\r\n")


def test_dumps_drops_blank_lines_inside_translation():
    srt = srtio.parse(CUE.encode())
    out = srtio.dumps(srt, {0: "Olá.\n\nTchau."}).decode()
    assert "Olá.\nTchau.\n\n2\n" in out


def test_write_utf8_bom(tmp_path):
    srt = srtio.parse("1\n00:00:01,000 --> 00:00:02,000\nCafé\n".encode("cp1252"))
    path = tmp_path / "out.srt"
    srtio.write(path, srt, {0: "Café ♪"})
    assert path.read_bytes() == srtio.UTF8_BOM + "1\n00:00:01,000 --> 00:00:02,000\nCafé ♪\n".encode()
    srtio.write(path, srt, {0: "x"}, bom=False)
    assert not path.read_bytes().startswith(srtio.UTF8_BOM)


def test_duration():
    srt = srtio.parse(CUE.encode())
    assert srt.cues[1].duration == pytest.approx(1.5)


def test_rejects_non_srt():
    with pytest.raises(srtio.SrtParseError):
        srtio.parse(b"just some text\nwithout timings\n")


REAL = Path(os.environ.get("SRT_REAL_FILE", ""))


@pytest.mark.skipif(not REAL.is_file(), reason="defina SRT_REAL_FILE=caminho.srt para testar um arquivo real")
def test_roundtrip_real_file():
    data = REAL.read_bytes()
    srt = srtio.parse(data)
    assert len(srt.cues) > 100
    assert srtio.dumps(srt) == data
