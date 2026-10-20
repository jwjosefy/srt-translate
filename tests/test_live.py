"""Smoke test com o claude REAL (gasta API). Rode com: pytest -m live"""

import shutil

import pytest

from srt_translate import srtio
from srt_translate.cli import main

pytestmark = pytest.mark.live


def test_live_translate_sample(tmp_path, fixtures):
    if not shutil.which("claude"):
        pytest.skip("claude não está no PATH")
    src = tmp_path / "SAMPLE.en.srt"
    shutil.copy(fixtures / "sample.srt", src)
    assert main([str(src), "--target", "pt-BR", "--no-cache"]) == 0
    out = srtio.read(tmp_path / "SAMPLE.pt-BR.srt")
    orig = srtio.read(src)
    assert [c.timing_line for c in out.cues] == [c.timing_line for c in orig.cues]
    assert out.cues[0].text != orig.cues[0].text
    assert out.cues[3].text.startswith("{\\an8}")
    assert out.cues[2].text.startswith("<i>") and out.cues[2].text.endswith("</i>")
