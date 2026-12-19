"""Validação por cue (bloqueante → reenvio) e avisos de qualidade (só relatório)."""

from __future__ import annotations

import re
from collections import Counter

from . import srtio
from .i18n import CATALOGS, t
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
        return t("verify.empty")
    if Counter(ASS_TAG_RE.findall(original)) != Counter(ASS_TAG_RE.findall(translated)):
        return t("verify.ass_tags")
    for note in NOTES:
        if original.count(note) != translated.count(note):
            return t("verify.note_count", note=note)
    if original.count(">>") != translated.count(">>"):
        return t("verify.speaker_count")
    if _html_tags(original) != _html_tags(translated):
        return t("verify.html_tags")
    if _balanced(original) and not _balanced(translated):
        return t("verify.html_unbalanced")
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
        warnings.append(t("verify.cpl", n=longest, max=max_cpl))
    if max_cps and cue.duration > 0:
        # Muitas legendas originais já passam do limite; só avisa se a tradução piorou.
        cps = _chars(translated) / cue.duration
        orig_cps = _chars(cue.text) / cue.duration
        if cps > max_cps and cps > orig_cps * CPS_WORSE_RATIO:
            warnings.append(t("verify.cps", cps=cps, max=max_cps, orig=orig_cps))
    if looks_untranslated(cue.text, translated, glossary):
        warnings.append(t("verify.untranslated"))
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
_UNTRANSLATED_WARNINGS = {catalog["verify.untranslated"] for catalog in CATALOGS.values()}


def untranslated_alert(outcome, target: str) -> str | None:
    """Alerta quando muitas cues saem iguais ao original (arquivo já no idioma de destino?)."""
    n = sum(1 for _, _, msgs in outcome.warnings
            if any(m in _UNTRANSLATED_WARNINGS for m in msgs))
    total = len(outcome.texts)
    if total and n / total > UNTRANSLATED_ALERT_RATIO:
        return t("verify.untranslated_alert", n=n, total=total, pct=f"{n / total:.0%}", target=target)
    return None


def structural_check(original: SrtFile, output: bytes) -> list[str]:
    """Relê a saída e confere que numeração, timings e nº de cues batem com o original."""
    try:
        out = srtio.parse(output)
    except srtio.SrtParseError as e:
        return [t("verify.unreadable", e=e)]
    problems = []
    if len(out.cues) != len(original.cues):
        problems.append(t("verify.cue_count", before=len(original.cues), after=len(out.cues)))
    for a, b in zip(original.cues, out.cues):
        if a.timing_line != b.timing_line or a.index_line != b.index_line:
            problems.append(t("verify.cue_changed", n=a.srt_index))
            if len(problems) > 10:
                break
    return problems


def build_report(*, input_path, output_path, opts, srt: SrtFile, translatable: int, outcome,
                 structural: list[str], written: bool) -> str:
    s = outcome.stats
    eol = "CRLF" if srt.eol == "\r\n" else "LF"
    lines = [
        t("report.title"),
        "=" * 60,
        t("report.input", path=input_path, encoding=srt.encoding,
          bom=", BOM" if srt.bom else "", eol=eol),
        t("report.output", path=output_path,
          not_written="" if written else t("report.not_written")),
        t("report.languages", source=opts.source, target=opts.target,
          model=opts.model or t("report.model_default")),
        "",
        t("report.cues_file", n=len(srt.cues)),
        t("report.cues_translatable", n=translatable),
        t("report.translated", n=len(outcome.texts)),
        t("report.failed", n=len(outcome.failures)),
        t("report.warnings", n=len(outcome.warnings)),
        "",
        t("report.batches", batches=s.batches, cached=s.batches_from_cache, calls=s.calls,
          failed=s.failed_calls, rate_limits=s.rate_limits),
        t("report.cost", cost=s.cost_usd, elapsed=s.elapsed) if s.cost_reported
        else t("report.cost_unreported", elapsed=s.elapsed),
    ]
    if outcome.budget_hit:
        lines.append(t("report.budget_hit"))
    if outcome.splits:
        lines += ["", t("report.splits_section"), "-" * 60]
        for split in outcome.splits:
            lines.append(t("report.split_line", n=split.cue.srt_index, parts=split.parts,
                           extra=f"{split.extended_ms / 1000:+.1f}"))
    alert = untranslated_alert(outcome, opts.target)
    if alert:
        lines.append(alert)
    if structural:
        lines += ["", t("report.structural"), "-" * 60, *structural]
    if outcome.failures:
        lines += ["", t("report.failures"), "-" * 60]
        for f in outcome.failures:
            lines.append(f"#{f.cue.srt_index} [{f.cue.timing_line.strip()}] {f.reason}")
            lines.append(f"    {f.cue.text!r}")
    if outcome.warnings:
        lines += ["", t("report.warnings_section"), "-" * 60]
        for cue, text, msgs in outcome.warnings:
            lines.append(f"#{cue.srt_index} [{cue.timing_line.strip()}] " + "; ".join(msgs))
            lines.append(f"    {text!r}")
    return "\n".join(lines) + "\n"
