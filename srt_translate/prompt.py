"""Montagem do prompt, JSON Schema de saída e mapa de idiomas."""

from __future__ import annotations

import hashlib
import json
from importlib import resources

from .srtio import Cue

SCHEMA_VERSION = 1
# Incrementar ao mudar build_user_prompt/build_payload (entra na chave do cache).
PROMPT_VERSION = 2
SCHEMA = {
    "type": "object",
    "properties": {
        "translations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "text": {"type": "string"},
                },
                "required": ["id", "text"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["translations"],
    "additionalProperties": False,
}
SCHEMA_JSON = json.dumps(SCHEMA, separators=(",", ":"))

# Marcador que separa a instrução do payload no prompt do usuário (o fake_claude depende dele).
INPUT_MARKER = "INPUT:\n"

LANGUAGES = {
    "en": "English", "en-us": "American English", "en-gb": "British English",
    "pt": "Portuguese", "pt-br": "Brazilian Portuguese", "pt-pt": "European Portuguese",
    "es": "Spanish", "es-es": "Castilian Spanish", "es-419": "Latin American Spanish",
    "es-mx": "Mexican Spanish", "fr": "French", "fr-ca": "Canadian French",
    "de": "German", "it": "Italian", "nl": "Dutch", "pl": "Polish", "ru": "Russian",
    "uk": "Ukrainian", "tr": "Turkish", "ar": "Arabic", "he": "Hebrew", "el": "Greek",
    "sv": "Swedish", "no": "Norwegian", "da": "Danish", "fi": "Finnish", "cs": "Czech",
    "ro": "Romanian", "hu": "Hungarian", "ja": "Japanese", "ko": "Korean",
    "zh": "Chinese", "zh-cn": "Simplified Chinese", "zh-tw": "Traditional Chinese",
    "hi": "Hindi", "id": "Indonesian", "vi": "Vietnamese", "th": "Thai",
}

# Sufixos de idioma reconhecidos em nomes de arquivo (FILME.en.srt, FILME.eng.srt, FILME.pt-BR.srt).
FILENAME_LANG_CODES = set(LANGUAGES) | {
    "eng", "por", "pob", "spa", "fre", "fra", "ger", "deu", "ita", "dut", "nld", "pol",
    "rus", "tur", "ara", "heb", "gre", "ell", "swe", "nor", "dan", "fin", "cze", "ces",
    "rum", "ron", "hun", "jpn", "kor", "chi", "zho", "hin", "ind", "vie", "tha", "ukr",
    "en_us", "en_gb", "pt_br", "pt_pt", "es_es", "es_419", "zh_cn", "zh_tw",
}


def language_name(code_or_name: str) -> str:
    """'pt-BR' -> 'Brazilian Portuguese'; nomes livres passam como estão."""
    return LANGUAGES.get(code_or_name.strip().lower().replace("_", "-"), code_or_name.strip())


def system_prompt() -> str:
    return resources.files("srt_translate").joinpath("prompts/system.txt").read_text(encoding="utf-8")


def system_prompt_hash() -> str:
    return hashlib.sha256(system_prompt().encode("utf-8")).hexdigest()[:16]


def relevant_glossary(glossary: dict[str, str], cues: list[Cue]) -> dict[str, str]:
    """Só os termos que aparecem no lote (economiza tokens)."""
    if not glossary:
        return {}
    blob = "\n".join(c.text for c in cues).lower()
    return {k: v for k, v in glossary.items() if k.lower() in blob}


def build_payload(cues: list[Cue], before: list[Cue], after: list[Cue], source: str,
                  target: str, glossary: dict[str, str], context: str | None) -> dict:
    payload: dict = {
        "source_language": language_name(source),
        "target_language": language_name(target),
    }
    gl = relevant_glossary(glossary, before + cues + after)
    if gl:
        payload["glossary"] = gl
    if context:
        payload["context"] = context
    if before:
        payload["preceding_context"] = [{"text": c.text} for c in before]
    payload["cues"] = [{"id": c.pos, "text": c.text} for c in cues]
    if after:
        payload["following_context"] = [{"text": c.text} for c in after]
    return payload


def build_user_prompt(payload: dict) -> str:
    n = len(payload["cues"])
    src, tgt = payload["source_language"], payload["target_language"]
    return (
        f"Translate the {n} item(s) in \"cues\" from {src} into {tgt}, following your rules. "
        f"Every \"text\" you return must be written in {tgt}. "
        f"Return exactly {n} translation(s), one per id.\n\n"
        + INPUT_MARKER
        + json.dumps(payload, ensure_ascii=False, indent=None)
    )
