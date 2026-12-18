"""Paridade entre as versões traduzidas do README.

Não compara o texto (cada um está no seu idioma), mas o que não pode divergir:
estrutura (títulos, blocos de código, linhas de tabela, bullets), flags citadas,
URLs e o cabeçalho com link para todas as línguas.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
LANGUAGES = {
    "en": "README.md",
    "pt-BR": "README.pt-BR.md",
    "es": "README.es.md",
    "fr": "README.fr.md",
    "de": "README.de.md",
    "hi": "README.hi.md",
    "ar": "README.ar.md",
    "zh-CN": "README.zh-CN.md",
}


def read(lang: str) -> str:
    return (ROOT / LANGUAGES[lang]).read_text(encoding="utf-8")


def prose(text: str) -> str:
    """Remove blocos de código: comandos não mudam entre idiomas."""
    return re.sub(r"```.*?```", "", text, flags=re.S)


def headings(text: str) -> list[int]:
    return [len(m.group(1)) for m in re.finditer(r"^(#{1,6}) ", prose(text), re.M)]


def fences(text: str) -> int:
    return len(re.findall(r"^```", text, re.M)) // 2


def table_rows(text: str) -> int:
    return sum(1 for line in prose(text).splitlines() if line.strip().startswith("|"))


def bullets(text: str) -> int:
    return sum(1 for line in prose(text).splitlines() if re.match(r"^- ", line))


def flags(text: str) -> set[str]:
    return set(re.findall(r"--[a-z][a-z0-9-]+", prose(text)))


def urls(text: str) -> set[str]:
    return set(re.findall(r"https?://[^\s)\]<>]+", prose(text)))


def header_line(text: str) -> str:
    for line in text.splitlines():
        if "](README" in line:
            return line
    return ""


@pytest.mark.parametrize("lang", LANGUAGES)
def test_header_links_every_other_language(lang):
    header = header_line(read(lang))
    assert header, f"{lang}: cabeçalho de idiomas não encontrado"
    for other_lang, filename in LANGUAGES.items():
        if other_lang == lang:
            assert f"]({filename})" not in header, f"{lang}: não deve linkar a si mesmo"
        else:
            assert f"]({filename})" in header, f"{lang}: falta link para {filename}"


@pytest.mark.parametrize("lang", LANGUAGES)
def test_same_structure_as_english(lang):
    base, doc = read("en"), read(lang)
    assert headings(doc) == headings(base), f"{lang}: títulos diferentes"
    assert fences(doc) == fences(base), f"{lang}: nº de blocos de código diferente"
    assert table_rows(doc) == table_rows(base), f"{lang}: nº de linhas de tabela diferente"
    assert bullets(doc) == bullets(base), f"{lang}: nº de bullets diferente"
    assert doc.startswith("# srt-translate\n"), f"{lang}: título H1 ausente"
    assert "[MIT](LICENSE)" in doc, f"{lang}: seção de licença ausente"


@pytest.mark.parametrize("lang", LANGUAGES)
def test_same_flags_and_urls_as_english(lang):
    base, doc = read("en"), read(lang)
    assert flags(doc) == flags(base), f"{lang}: flags citadas diferentes"
    assert urls(doc) == urls(base), f"{lang}: URLs diferentes"


def test_every_readme_is_known():
    found = {p.name for p in ROOT.glob("README*.md")}
    assert found == set(LANGUAGES.values()), "README novo fora do mapa LANGUAGES"
