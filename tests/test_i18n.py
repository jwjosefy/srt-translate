import pytest

from srt_translate import i18n
from srt_translate.i18n import CATALOGS, DEFAULT, SUPPORTED, current_language, normalize, set_language, t


def test_all_catalogs_have_same_keys():
    base = set(CATALOGS[DEFAULT])
    for lang in SUPPORTED:
        assert set(CATALOGS[lang]) == base, f"chaves diferentes em {lang}"


def test_every_key_is_translated_everywhere():
    for lang in SUPPORTED:
        for key, value in CATALOGS[lang].items():
            assert value.strip(), f"{lang}:{key} vazio"


@pytest.mark.parametrize("raw,expected", [
    ("pt", "pt-BR"), ("pt_br", "pt-BR"), ("pt-BR", "pt-BR"),
    ("en", "en"), ("en-US", "en"), ("es", "es"), ("es-AR", "es"),
    ("fr", "fr"), ("fr-CA", "fr"), ("de-DE", "de"), ("hi-IN", "hi"), ("ar-EG", "ar"),
    ("zh", "zh-CN"), ("zh-CN", "zh-CN"), ("zh_CN", "zh-CN"), ("zh-Hans", "zh-CN"),
    ("zh-TW", None), ("zh-Hant", None),
    (None, None), ("it", None),
])
def test_normalize(raw, expected):
    assert normalize(raw) == expected


def test_set_language_and_fallback():
    assert set_language("es") == "es"
    assert current_language() == "es"
    assert t("cli.model_default") == "predeterminado"
    assert set_language("it") == "es"  # inválido mantém o atual
    assert t("chave.inexistente") == "chave.inexistente"
    set_language(DEFAULT)


def test_placeholders_match_pt_br():
    from string import Formatter
    def fields(text):
        return {name for _, name, _, _ in Formatter().parse(text) if name}
    for key, base in CATALOGS[DEFAULT].items():
        expected = fields(base)
        for lang in SUPPORTED:
            assert fields(CATALOGS[lang][key]) == expected, f"{lang}:{key}"


def test_format_only_with_kwargs():
    set_language("pt-BR")
    # sem kwargs, chaves literais ({\an8}) não são interpretadas pelo format
    assert "{\\...}" in t("verify.ass_tags")
    assert t("verify.cpl", n=50, max=42) == "CPL 50 > 42"
    set_language(DEFAULT)


def test_supported_matches_config():
    from srt_translate.config import UI_LANGUAGES
    assert tuple(UI_LANGUAGES) == SUPPORTED
    assert i18n.DEFAULT == "pt-BR"
