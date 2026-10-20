import pytest

from srt_translate import srtio
from srt_translate.verify import check_cue, looks_untranslated, quality_warnings, structural_check


@pytest.mark.parametrize("orig,trans", [
    ("Where's Jane?", "Cadê a Jane?"),
    ("<i>We lost contact\nan hour ago.</i>", "<i>Perdemos contato\nhá uma hora.</i>"),
    ("<i>Hi</i> there <i>you</i>", "Oi <i>você</i> <i>aí</i>"),  # posição das tags pode mudar
    ("{\\an8}WARDEX FACILITY", "{\\an8}INSTALAÇÃO WARDEX"),
    ("♪ Fly me to the moon ♪", "♪ Leve-me até a lua ♪"),
    (">> Hello.\n>> Hi.", ">> Olá.\n>> Oi."),
    ('<font color="#ffff00">Hey</font>', '<font color="#ffff00">Ei</font>'),
    ("x < y and y > z", "x < y e y > z"),  # não são tags
])
def test_accepts(orig, trans):
    assert check_cue(orig, trans) is None


@pytest.mark.parametrize("orig,trans,reason", [
    ("Hello", "   ", "vazia"),
    ("{\\an8}Hello", "Olá", "posicionamento"),
    ("♪ La la ♪", "Lá lá ♪", "♪"),
    (">> Hello", "Olá", ">>"),
    ("<i>Hello</i>", "Olá", "HTML"),
    ("<i>Hello</i> <b>you</b>", "<i>Olá</b> <b>você</i>", "desbalanceadas"),
])
def test_rejects(orig, trans, reason):
    assert reason in check_cue(orig, trans)


def test_looks_untranslated():
    assert looks_untranslated("We need to go now.", "We need to go now.", {})
    assert not looks_untranslated("Daniel Kellner.", "Daniel Kellner.", {})
    assert not looks_untranslated("OK.", "OK.", {})
    assert not looks_untranslated("We need to go.", "Precisamos ir.", {})
    assert not looks_untranslated("Project Blue Book Archive", "Project Blue Book Archive",
                                  {"Project Blue Book Archive": "Project Blue Book Archive"})


def cue(text, start="00:00:01,000", end="00:00:02,000"):
    return srtio.parse(f"1\n{start} --> {end}\n{text}\n".encode()).cues[0]


def test_quality_warnings_cpl_and_cps():
    c = cue("Short.")
    assert quality_warnings(c, "Curto.", {}, 42, 21) == []
    w = quality_warnings(c, "<i>" + "a" * 50 + "</i>", {}, 42, 21)
    assert any(x.startswith("CPL 50") for x in w)  # tags não contam
    assert any(x.startswith("CPS 50") for x in w)
    assert quality_warnings(c, "a" * 50, {}, 0, 0) == []  # desligado


def test_cps_only_warns_when_translation_is_worse():
    fast = cue("b" * 30)  # original já tem 30 CPS
    assert quality_warnings(fast, "a" * 32, {}, 0, 21) == []  # +7%: não avisa
    assert quality_warnings(fast, "a" * 36, {}, 0, 21) == ["CPS 36.0 > 21 (original 30.0)"]


def test_structural_check(fixtures):
    data = (fixtures / "sample.srt").read_bytes()
    srt = srtio.parse(data)
    assert structural_check(srt, srtio.dumps(srt, {0: "Cadê a Jane?"})) == []
    broken = data.replace(b"00:00:04,000", b"00:00:04,111")
    assert structural_check(srt, broken)
