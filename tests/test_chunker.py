from srt_translate import srtio
from srt_translate.chunker import Chunker, needs_translation, serialized_size


def make_srt(texts):
    blocks = [f"{i + 1}\n00:00:{i:02d},000 --> 00:00:{i:02d},900\n{t}\n" for i, t in enumerate(texts)]
    return srtio.parse("\n".join(blocks).encode())


def test_needs_translation(fixtures):
    srt = srtio.read(fixtures / "sample.srt")
    flags = [needs_translation(c) for c in srt.cues]
    assert flags == [True, True, True, True, False, True, True, True]  # "♪ ♪" passa direto


def test_serialized_size_counts_escapes():
    srt = make_srt(['He said "hi"'])
    cue = srt.cues[0]
    assert serialized_size(cue) > len(cue.text) + len('{"id": 0, "text": ""}')


def test_batches_respect_char_budget():
    srt = make_srt([f"Line number {i} " + "x" * 50 for i in range(40)])
    ch = Chunker(srt.cues, batch_chars=500, batch_max_cues=1000)
    batches = ch.batches()
    assert len(batches) > 1
    assert [c.pos for b in batches for c in b.cues] == list(range(40))
    for b in batches:
        assert sum(serialized_size(c) for c in b.cues) <= 500


def test_batches_respect_max_cues():
    srt = make_srt([f"Line {i}" for i in range(25)])
    batches = Chunker(srt.cues, batch_chars=10**6, batch_max_cues=10).batches()
    assert [len(b.cues) for b in batches] == [10, 10, 5]
    assert [b.number for b in batches] == [1, 2, 3]


def test_oversized_cue_gets_own_batch():
    srt = make_srt(["short", "y" * 1000, "short again"])
    batches = Chunker(srt.cues, batch_chars=100).batches()
    assert [[c.pos for c in b.cues] for b in batches] == [[0], [1], [2]]


def test_context_window_at_boundaries():
    srt = make_srt([f"Line {i}" for i in range(10)])
    ch = Chunker(srt.cues, batch_chars=10**6, batch_max_cues=4, context_cues=2)
    b1, b2, b3 = ch.batches()
    before, after = ch.context_for(b1.cues)
    assert before == [] and [c.pos for c in after] == [4, 5]
    before, after = ch.context_for(b2.cues)
    assert [c.pos for c in before] == [2, 3] and [c.pos for c in after] == [8, 9]
    before, after = ch.context_for(b3.cues)
    assert [c.pos for c in before] == [6, 7] and after == []


def test_context_skips_untranslatable_cues():
    srt = make_srt(["One", "♪ ♪", "Two", "Three"])
    ch = Chunker(srt.cues, batch_max_cues=1, context_cues=1)
    two = [b for b in ch.batches() if b.cues[0].text == "Two"][0]
    before, after = ch.context_for(two.cues)
    assert [c.text for c in before] == ["One"] and [c.text for c in after] == ["Three"]


def test_context_disabled():
    srt = make_srt(["One", "Two"])
    ch = Chunker(srt.cues, batch_max_cues=1, context_cues=0)
    assert ch.context_for(ch.batches()[1].cues) == ([], [])
