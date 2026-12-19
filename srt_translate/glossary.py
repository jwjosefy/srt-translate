"""Glossário automático: extrai termos recorrentes com uma chamada extra ao motor."""

from __future__ import annotations

from pathlib import Path

from .cache import Cache, make_key
from .engines.base import INVALID_OUTPUT, Engine, EngineError, extract_terms
from .i18n import t
from .prompt import (GLOSSARY_PROMPT_VERSION, GLOSSARY_SCHEMA_JSON, build_glossary_payload,
                     build_glossary_prompt, sample_cues)
from .srtio import Cue


def extract_glossary(runner: Engine, cache: Cache, *, engine: str, model: str | None,
                     source: str, target: str, cues: list[Cue],
                     log=lambda msg: None) -> dict[str, str]:
    """Uma chamada ao motor (cacheada) devolvendo {termo_origem: tradução_preferida}."""
    sample = sample_cues(cues)
    payload = build_glossary_payload(sample, source, target)
    prompt = build_glossary_prompt(payload)
    key = make_key(kind="glossary", prompt=GLOSSARY_PROMPT_VERSION, engine=engine, model=model,
                   source=source, target=target, sample=[c.text for c in sample])

    cached = cache.get_json(key)
    if isinstance(cached, dict) and cached:
        log(t("cli.auto_glossary_cached", n=len(cached)))
        return cached

    result = runner.run(prompt, GLOSSARY_SCHEMA_JSON)
    terms = extract_terms(result.data)
    if not terms:
        raise EngineError(INVALID_OUTPUT, "o modelo não devolveu termos de glossário")
    cache.put_json(key, terms)
    log(t("cli.auto_glossary", n=len(terms)))
    return terms


def write_glossary(path: Path, terms: dict[str, str]) -> Path:
    """Grava em TSV (uma coluna = manter como está), reutilizável com --glossary."""
    lines = [f"{source}\t{target}" if target else source for source, target in terms.items()]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
