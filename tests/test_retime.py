import pytest

from srt_translate import srtio
from srt_translate.retime import (apply, cue_ms, format_ms, plan_cue, split_once, split_text)
from srt_translate.srtio import Cue


def cue(text, start=1.0, end=3.0, index=1, pos=0):
    return Cue(pos=pos, index_line=str(index),
               timing_line=f"{format_ms(start * 1000)} --> {format_ms(end * 1000)}", lines=[text])


def test_ms_round_trip():
    c = cue("x", start=3723.456, end=3725.0)
    assert cue_ms(c) == (3723456, 3725000)
    assert format_ms(3723456) == "01:02:03,456"
    assert format_ms(-10) == "00:00:00,000"


def test_split_once_keeps_html_tags_balanced():
    left, right = split_once("<i>Hello there, my friend.</i>")
    assert left.startswith("<i>") and left.endswith("</i>")
    assert right.startswith("<i>") and right.endswith("</i>")
    assert "Hello there" in left and "my friend" in right


def test_split_once_does_not_cut_inside_ass_tag():
    left, right = split_once("{\\an8}Hello world")
    assert left.startswith("{\\an8}") and right == "world"


def test_split_once_without_boundary():
    assert split_once("Supercalifragilistic") == ("Supercalifragilistic", None)


def test_split_text_reaches_requested_parts():
    original = "One sentence here. Another sentence there. And a third one."
    parts = split_text(original, 3)
    assert len(parts) == 3 and all(parts)
    assert "".join("".join(parts).split()) == "".join(original.split())


def test_plan_cue_none_when_short():
    assert plan_cue(cue("Hi."), "Hi.", None, max_cpl=42, max_cps=21) is None


def test_plan_cue_splits_and_uses_gap():
    text = "word " * 20  # 100 chars, 2 s -> 50 CPS
    plan = plan_cue(cue(text, 1.0, 3.0), text, next_start_ms=5000,
                    max_cpl=42, max_cps=10, min_ms=700, gap_ms=40)
    assert plan is not None and len(plan.parts) > 1
    assert plan.starts[0] == 1000
    assert plan.ends[-1] <= 4960  # nunca invade a próxima cue
    for a, b in zip(plan.starts, plan.ends):
        assert b - a >= 700
    assert all(b <= c for b, c in zip(plan.ends, plan.starts[1:]))


def test_plan_cue_respects_max_parts():
    text = "word " * 200
    plan = plan_cue(cue(text, 1.0, 3.0), text, next_start_ms=None,
                    max_cpl=42, max_cps=10, max_parts=2)
    assert len(plan.parts) == 2


def test_plan_cue_retimes_without_splitting():
    text = "Short line."  # 11 chars, 2 s -> 5.5 CPS
    plan = plan_cue(cue(text, 1.0, 3.0), text, next_start_ms=5000, max_cpl=42, max_cps=5)
    assert plan is not None and len(plan.parts) == 1
    assert plan.ends[0] > 3000  # estendeu dentro do vão


def test_apply_noop_when_nothing_to_do(fixtures):
    srt = srtio.read(fixtures / "sample.srt")
    texts = {c.pos: c.text for c in srt.cues}
    new_srt, new_texts, splits = apply(srt, texts, max_cpl=10_000, max_cps=10_000)
    assert new_srt is srt and new_texts is texts and splits == []


def test_apply_rebuilds_with_sequential_indices(fixtures):
    srt = srtio.read(fixtures / "sample.srt")
    texts = {c.pos: c.text for c in srt.cues}
    new_srt, new_texts, splits = apply(srt, texts, max_cpl=20, max_cps=3, min_ms=300)
    assert splits
    assert len(new_srt.cues) > len(srt.cues)
    assert [c.srt_index for c in new_srt.cues] == [str(i + 1) for i in range(len(new_srt.cues))]
    assert set(new_texts) == {c.pos for c in new_srt.cues}
    assert cue_ms(new_srt.cues[0])[0] == cue_ms(srt.cues[0])[0]
    assert cue_ms(new_srt.cues[-1])[1] == cue_ms(srt.cues[-1])[1]
    spans = [cue_ms(c) for c in new_srt.cues]
    assert all(a[1] <= b[0] for a, b in zip(spans, spans[1:]))  # sem sobreposição
    assert sum(1 for s in splits for _ in range(s.parts - 1)) == len(new_srt.cues) - len(srt.cues)
