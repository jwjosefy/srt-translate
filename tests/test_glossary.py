import json
from pathlib import Path

import pytest

from srt_translate.cache import Cache, make_key
from srt_translate.cli import load_glossary
from srt_translate.engines.base import extract_json, extract_terms
from srt_translate.engines.generic import GenericEngine
from srt_translate.glossary import extract_glossary, write_glossary
from srt_translate.prompt import build_glossary_payload, sample_cues
from srt_translate.srtio import read

FAKE = Path(__file__).parent / "fake_generic.py"


def test_extract_terms_shapes():
    assert extract_terms({"terms": [{"source": "A", "target": "B"}, {"source": "C"}]}) == \
        {"A": "B", "C": ""}
    assert extract_terms({"A": "B", "C": "D"}) == {"A": "B", "C": "D"}
    assert extract_terms([["A", "B"], ("C", "D"), ["E"]]) == {"A": "B", "C": "D"}
    assert extract_terms({"translations": []}) == {}
    assert extract_terms(None) == {}


def test_extract_json_embedded():
    assert extract_json('bla ```json\n{"terms": []}\n``` bla') == {"terms": []}
    assert extract_json("sem json") is None


def test_sample_cues_respects_budget(fixtures):
    srt = read(fixtures / "sample.srt")
    sample = sample_cues(srt.cues, max_chars=1000, max_cues=4)
    assert 0 < len(sample) <= 4
    assert sum(len(c.text) for c in sample) <= 1000
    assert sample[0].pos < sample[-1].pos if len(sample) > 1 else True


def test_glossary_prompt_payload(fixtures):
    srt = read(fixtures / "sample.srt")
    payload = build_glossary_payload(srt.cues[:3], "en", "pt-BR")
    assert payload["task"] == "glossary"
    assert payload["target_language"] == "Brazilian Portuguese"
    assert [c["id"] for c in payload["cues"]] == [0, 1, 2]


def test_extract_glossary_and_cache(monkeypatch, tmp_path, fixtures):
    log = tmp_path / "calls.jsonl"
    monkeypatch.setenv("FAKE_GENERIC_LOG", str(log))
    engine = GenericEngine(str(FAKE), system_prompt="SYS")
    cache = Cache(tmp_path / "cache")
    srt = read(fixtures / "sample.srt")
    try:
        terms = extract_glossary(engine, cache, engine="generic", model=None, source="en",
                                 target="pt-BR", cues=srt.cues)
        assert terms == {"WARDEX": "WARDEX", "Jane": "Jane"}
        calls = len(log.read_text(encoding="utf-8").splitlines())
        # 2ª vez: cache, sem nova chamada
        assert extract_glossary(engine, cache, engine="generic", model=None, source="en",
                                target="pt-BR", cues=srt.cues) == terms
        assert len(log.read_text(encoding="utf-8").splitlines()) == calls == 1
    finally:
        engine.cleanup()


def test_extract_glossary_without_cache_still_works(monkeypatch, fixtures):
    monkeypatch.delenv("FAKE_GENERIC_LOG", raising=False)
    engine = GenericEngine(str(FAKE), system_prompt="SYS")
    try:
        terms = extract_glossary(engine, Cache(None), engine="generic", model=None,
                                 source="en", target="pt-BR",
                                 cues=read(fixtures / "sample.srt").cues)
    finally:
        engine.cleanup()
    assert "WARDEX" in terms


def test_write_glossary_round_trip(tmp_path):
    path = write_glossary(tmp_path / "g.tsv", {"Delos": "", "host": "anfitrião"})
    assert load_glossary(path) == {"Delos": "Delos", "host": "anfitrião"}


def test_cache_json_entries(tmp_path):
    cache = Cache(tmp_path / "cache")
    key = make_key(kind="glossary", x=1)
    assert cache.get_json(key) is None
    cache.put_json(key, {"A": "B"})
    assert cache.get_json(key) == {"A": "B"}
    # a leitura tipada de traduções ignora a entrada genérica sem quebrar
    assert cache.get(key) == {}
