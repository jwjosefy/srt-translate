import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "extract_srt.py"
spec = importlib.util.spec_from_file_location("extract_srt", SCRIPT)
extract_srt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(extract_srt)


def stream(index, codec="subrip", lang="eng", **disposition):
    return {"index": index, "codec_name": codec, "tags": {"language": lang}, "disposition": disposition}


def test_pick_prefers_full_track_over_forced_and_sdh():
    streams = [stream(2, forced=1), stream(3, hearing_impaired=1), stream(4), stream(5, lang="fre")]
    assert extract_srt.pick(streams, "eng")["index"] == 4


def test_pick_keeps_track_order_when_flags_are_equal():
    # faixas sem flags (caso comum): a primeira costuma ser a normal e a segunda a SDH
    assert extract_srt.pick([stream(2), stream(3)], "eng")["index"] == 2


def test_pick_accepts_short_codes_and_ignores_image_subtitles():
    streams = [stream(2, codec="hdmv_pgs_subtitle"), stream(3, codec="mov_text")]
    assert extract_srt.pick(streams, "en")["index"] == 3
    assert extract_srt.pick(streams, "pt") is None


def test_font_tags_from_ass_conversion_are_stripped():
    text = '<font face="sans-serif" size="71">Hello\n<i>friend</i></font>'
    assert extract_srt.FONT_TAG_RE.sub("", text) == "Hello\n<i>friend</i>"


def test_describe():
    s = stream(3, hearing_impaired=1)
    s["tags"]["title"] = "SDH"
    assert extract_srt.describe(s) == "#3 subrip lang=eng title='SDH' hearing_impaired"
