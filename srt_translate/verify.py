"""Validação por cue (bloqueante → reenvio) e avisos de qualidade (só relatório)."""

from __future__ import annotations

import re
from collections import Counter

from . import srtio
from .srtio import Cue, SrtFile

ASS_TAG_RE = re.compile(r"\{\\[^}]*\}")  # {\an8}, {\i1}...
HTML_TAG_RE = re.compile(r"</?([a-zA-Z][a-zA-Z0-9]*)(?:\s[^<>]*)?>")
TAG_STRIP_RE = re.compile(r"\{\\[^}]*\}|</?[a-zA-Z][a-zA-Z0-9]*(?:\s[^<>]*)?>")
NOTES = ("♪", "♫")


def _html_tags(text: str) -> Counter:
    return Counter(re.sub(r"\s+", " ", m.group(0).lower()) for m in HTML_TAG_RE.finditer(text))


def _balanced(text: str) -> bool:
    stack = []
    for m in HTML_TAG_RE.finditer(text):
        tag = m.group(1).lower()
        if m.group(0).startswith("</"):
            if not stack or stack[-1] != tag:
                return False
            stack.pop()
        else:
            stack.append(tag)
    return not stack


def check_cue(original: str, translated: str) -> str | None:
    """Retorna o motivo da rejeição, ou None se a tradução é aceitável."""
    if not translated.strip():
        return "tradução vazia"
    if Counter(ASS_TAG_RE.findall(original)) != Counter(ASS_TAG_RE.findall(translated)):
        return "tags de posicionamento ({\\...}) diferentes"
    for note in NOTES:
        if original.count(note) != translated.count(note):
            return f"quantidade de {note} diferente"
    if original.count(">>") != translated.count(">>"):
        return "quantidade de >> diferente"
    if _html_tags(original) != _html_tags(translated):
        return "tags HTML (<i>, <b>, <font>) diferentes"
    if _balanced(original) and not _balanced(translated):
        return "tags HTML desbalanceadas"
    return None


def plain(text: str) -> str:
    return TAG_STRIP_RE.sub("", text)


CPS_WORSE_RATIO = 1.15


def _chars(text: str) -> int:
    return sum(len(plain(ln)) for ln in text.split("\n"))


def quality_warnings(cue: Cue, translated: str, glossary: dict[str, str],
                     max_cpl: int, max_cps: float) -> list[str]:
    warnings = []
    lines = [plain(ln) for ln in translated.split("\n")]
    longest = max((len(ln) for ln in lines), default=0)
    if max_cpl and longest > max_cpl:
        warnings.append(f"CPL {longest} > {max_cpl}")
    if max_cps and cue.duration > 0:
        # Muitas legendas originais já passam do limite; só avisa se a tradução piorou.
        cps = _chars(translated) / cue.duration
        orig_cps = _chars(cue.text) / cue.duration
        if cps > max_cps and cps > orig_cps * CPS_WORSE_RATIO:
            warnings.append(f"CPS {cps:.1f} > {max_cps:g} (original {orig_cps:.1f})")
    if looks_untranslated(cue.text, translated, glossary):
        warnings.append("possivelmente não traduzida (texto igual ao original)")
    return warnings


def looks_untranslated(original: str, translated: str, glossary: dict[str, str]) -> bool:
    if original.strip() != translated.strip():
        return False
    body = plain(original).strip()
    words = re.findall(r"[^\W\d_]+", body)
    if len(words) <= 2:  # "OK.", "Daniel Kellner."
        return False
    terms = {k.lower() for k in glossary}
    return body.lower().strip(" .!?-") not in terms


UNTRANSLATED_ALERT_RATIO = 0.3


def untranslated_alert(outcome, target: str) -> str | None:
    """Alerta quando muitas cues saem iguais ao original (arquivo já no idioma de destino?)."""
    n = sum(1 for _, _, msgs in outcome.warnings if any("não traduzida" in m for m in msgs))
    total = len(outcome.texts)
    if total and n / total > UNTRANSLATED_ALERT_RATIO:
        return (f"ATENÇÃO: {n} de {total} cues ({n / total:.0%}) saíram iguais ao original. "
                f"O arquivo já está em {target}? Confira --source.")
    return None


def structural_check(original: SrtFile, output: bytes) -> list[str]:
    """Relê a saída e confere que numeração, timings e nº de cues batem com o original."""
    try:
        out = srtio.parse(output)
    except srtio.SrtParseError as e:
        return [f"saída ilegível: {e}"]
    problems = []
    if len(out.cues) != len(original.cues):
        problems.append(f"nº de cues mudou: {len(original.cues)} -> {len(out.cues)}")
    for a, b in zip(original.cues, out.cues):
        if a.timing_line != b.timing_line or a.index_line != b.index_line:
            problems.append(f"cue #{a.srt_index}: numeração/timing alterados")
            if len(problems) > 10:
                break
    return problems


def build_report(*, input_path, output_path, opts, srt: SrtFile, translatable: int, outcome,
                 structural: list[str], written: bool) -> str:
    s = outcome.stats
    eol = "CRLF" if srt.eol == "\r\n" else "LF"
    lines = [
        "Relatório srt-translate",
        "=" * 60,
        f"Entrada:  {input_path}  ({srt.encoding}{', BOM' if srt.bom else ''}, EOL {eol})",
        f"Saída:    {output_path}{'' if written else '  (NÃO gravada)'}",
        f"Idiomas:  {opts.source} -> {opts.target}    Modelo: {opts.model}",
        "",
        f"Cues no arquivo:        {len(srt.cues)}",
        f"Cues traduzíveis:       {translatable}",
        f"Traduzidas:             {len(outcome.texts)}",
        f"Falharam (original):    {len(outcome.failures)}",
        f"Avisos de qualidade:    {len(outcome.warnings)}",
        "",
        f"Lotes: {s.batches} ({s.batches_from_cache} inteiros do cache)   "
        f"Chamadas: {s.calls} ({s.failed_calls} com erro, {s.rate_limits} rate limit)",
        f"Custo nominal: US$ {s.cost_usd:.4f}   Tempo: {s.elapsed:.0f}s",
    ]
    if outcome.budget_hit:
        lines.append("ATENÇÃO: teto de custo (--max-budget-usd) atingido; parte ficou sem tradução.")
    alert = untranslated_alert(outcome, opts.target)
    if alert:
        lines.append(alert)
    if structural:
        lines += ["", "ERROS ESTRUTURAIS", "-" * 60, *structural]
    if outcome.failures:
        lines += ["", "CUES QUE FICARAM NO ORIGINAL", "-" * 60]
        for f in outcome.failures:
            lines.append(f"#{f.cue.srt_index} [{f.cue.timing_line.strip()}] {f.reason}")
            lines.append(f"    {f.cue.text!r}")
    if outcome.warnings:
        lines += ["", "AVISOS", "-" * 60]
        for cue, text, msgs in outcome.warnings:
            lines.append(f"#{cue.srt_index} [{cue.timing_line.strip()}] " + "; ".join(msgs))
            lines.append(f"    {text!r}")
    return "\n".join(lines) + "\n"
