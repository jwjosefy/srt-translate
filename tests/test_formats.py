from pathlib import Path

import pytest

from srt_translate import srtio

ASS = r"""[Script Info]
Title: Sample
ScriptType: v4.00+

[V4+ Styles]
Format: Name, Fontname, Fontsize
Style: Default,Arial,20

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:01.00,0:00:03.50,Default,,0,0,0,,{\i1}Hello, world{\i0}\NSecond line
Dialogue: 0,0:00:04.00,0:00:06.00,Default,,0,0,0,,{\an8}SIGN
Comment: 0,0:00:07.00,0:00:08.00,Default,,0,0,0,,ignored
Dialogue: 0,0:00:09.00,0:00:10.00,Default,,0,0,0,,{\p1}m 0 0 l 10 10
Dialogue: 0,0:00:11.00,0:00:12.00,Default,,0,0,0,,   {\b1}
"""

VTT = """WEBVTT

NOTE este bloco não é cue

STYLE
::cue { color: red }

1
00:00:01.000 --> 00:00:03.500 align:start position:0%
<v Roger>Hello &amp; welcome

00:04.000 --> 00:06.000
<i>Second</i> <00:00:02.000>cue
"""


def test_ass_parses_dialogues_only():
    srt = srtio.parse_ass(ASS.encode("utf-8"))
    assert [c.text for c in srt.cues] == ["Hello, world\nSecond line", "SIGN"]
    assert srt.cues[0].timing_line == "00:00:01,000 --> 00:00:03,500"
    assert srt.cues[1].timing_line == "00:00:04,000 --> 00:00:06,000"


def test_ass_bom_and_srt_round_trip():
    srt = srtio.parse_ass(("\ufeff" + ASS).encode("utf-8"))
    assert srt.bom is True
    back = srtio.parse(srtio.dumps(srt))
    assert [c.text for c in back.cues] == [c.text for c in srt.cues]
    assert [c.timing_line for c in back.cues] == [c.timing_line for c in srt.cues]


def test_ass_without_dialogues_raises():
    with pytest.raises(srtio.SrtParseError):
        srtio.parse_ass(b"[Script Info]\nTitle: x\n")


def test_vtt_parses_cues():
    srt = srtio.parse_vtt(VTT.encode("utf-8"))
    assert [c.text for c in srt.cues] == ["Hello & welcome", "<i>Second</i> cue"]
    assert srt.cues[0].timing_line == "00:00:01,000 --> 00:00:03,500"
    assert srt.cues[1].timing_line == "00:00:04,000 --> 00:00:06,000"


def test_vtt_without_cues_raises():
    with pytest.raises(srtio.SrtParseError):
        srtio.parse_vtt(b"WEBVTT\n\nNOTE nada\n")


def test_read_dispatches_by_extension(tmp_path):
    (tmp_path / "a.ass").write_text(ASS, encoding="utf-8")
    (tmp_path / "a.vtt").write_text(VTT, encoding="utf-8")
    assert len(srtio.read(tmp_path / "a.ass").cues) == 2
    assert len(srtio.read(tmp_path / "a.vtt").cues) == 2


def strict_blocks(data: bytes) -> list[str]:
    """Blocos separados por linha em branco, como players estritos esperam."""
    import re
    text = data.decode("utf-8-sig")
    return [b for b in re.split(r"\r?\n\r?\n", text.strip()) if b.strip()]


@pytest.mark.parametrize("parse,payload", [
    (srtio.parse_ass, ASS.encode("utf-8")),
    (srtio.parse_vtt, VTT.encode("utf-8")),
])
def test_non_srt_input_dumps_strict_srt(parse, payload):
    srt = parse(payload)
    blocks = strict_blocks(srtio.dumps(srt))
    assert len(blocks) == len(srt.cues)
    for block in blocks:
        lines = block.splitlines()
        assert lines[0].isdigit()
        assert "-->" in lines[1]
        assert len(lines) > 2


def test_ass_multiline_cue_has_no_blank_line_inside():
    ass = ("[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
           "Dialogue: 0,0:00:01.00,0:00:03.00,Default,,0,0,0,,First\\N\\NSecond\n")
    srt = srtio.parse_ass(ass.encode("utf-8"))
    assert srt.cues[0].text == "First\nSecond"
    assert len(strict_blocks(srtio.dumps(srt))) == 1
