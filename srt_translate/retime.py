"""Divisão e re-temporização de cues longas (opt-in: --split-long).

Quando uma cue traduzida passa do limite de leitura (CPS) ou de linha (CPL),
o texto é dividido em fronteiras naturais (fim de frase, quebra de linha,
vírgula, espaço) e o tempo é redistribuído pelas partes, aproveitando o vão
até a cue seguinte sem invadir o início dela. Tags HTML abertas são fechadas
e reabertas em cada parte.

A estrutura de saída muda (mais cues e/ou timings ajustados), então é opt-in:
sem --split-long a saída continua idêntica ao original em numeração e timings.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, replace

from .srtio import TIMING_RE, Cue, SrtFile
from .verify import plain

MIN_DURATION_MS = 700
GAP_MS = 40
MAX_PARTS = 4

TAG_SPAN_RE = re.compile(r"\{\\[^}]*\}|</?[a-zA-Z][a-zA-Z0-9]*(?:\s[^<>]*)?>")
TAG_NAME_RE = re.compile(r"</?([a-zA-Z][a-zA-Z0-9]*)")


def cue_ms(cue: Cue) -> tuple[int, int]:
    """(início, fim) em milissegundos."""
    m = TIMING_RE.match(cue.timing_line)
    if not m:
        return 0, 0

    def ms(offset: int) -> int:
        h, mi, s, frac = (int(m.group(offset)), int(m.group(offset + 1)),
                          int(m.group(offset + 2)), m.group(offset + 3))
        return ((h * 60 + mi) * 60 + s) * 1000 + int(frac.ljust(3, "0"))

    return ms(1), ms(5)


def format_ms(ms: float) -> str:
    ms = max(0, int(round(ms)))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


# ---------- divisão do texto ----------

def _is_open(tag: str) -> bool:
    return bool(TAG_NAME_RE.match(tag)) and not tag.startswith("</") and not tag.endswith("/>")


def _is_close(tag: str) -> bool:
    return tag.startswith("</")


def _tag_name(tag: str) -> str:
    m = TAG_NAME_RE.match(tag)
    return m.group(1) if m else ""


def _boundary_score(text: str, i: int) -> int | None:
    prev = text[i - 1] if i > 0 else ""
    nxt = text[i] if i < len(text) else ""
    if prev == "\n" or nxt == "\n":
        return 90
    if prev in ".!?…" and (nxt.isspace() or not nxt):
        return 100
    if prev in ",;:" and nxt.isspace():
        return 60
    if prev.isspace() and not nxt.isspace():
        return 10
    return None


def split_once(text: str) -> tuple[str, str | None]:
    """Divide no melhor ponto, fechando/reabrindo tags HTML abertas no corte."""
    spans = {m.start(): m for m in TAG_SPAN_RE.finditer(text)}
    total = len(plain(text))
    if total < 2:
        return text, None

    stack: list[str] = []
    plain_before = 0
    best: tuple[float, int, list[str]] | None = None
    i = 0
    while i < len(text):
        span = spans.get(i)
        if span:
            tag = span.group(0)
            if _is_open(tag):
                stack.append(tag)
            elif _is_close(tag) and stack:
                stack.pop()
            i = span.end()
            continue
        score = _boundary_score(text, i)
        if score is not None and 0 < i < len(text):
            balance = 1 - abs(plain_before - total / 2) / (total / 2)
            candidate = (score + 30 * balance, i, list(stack))
            if best is None or candidate[0] > best[0]:
                best = candidate
        plain_before += 1
        i += 1

    if best is None:
        return text, None
    _, pos, open_tags = best
    left, right = text[:pos].rstrip(), text[pos:].lstrip()
    if not left or not right:
        return text, None
    if open_tags:
        close = "".join(f"</{_tag_name(tag)}>" for tag in reversed(open_tags))
        left += close
        right = "".join(open_tags) + right
    return left, right


def split_text(text: str, parts: int) -> list[str]:
    chunks = [text]
    while len(chunks) < parts:
        i = max(range(len(chunks)), key=lambda j: len(plain(chunks[j])))
        left, right = split_once(chunks[i])
        if right is None:
            break
        chunks[i:i + 1] = [left, right]
    return chunks


# ---------- plano por cue ----------

@dataclass
class CuePlan:
    cue: Cue
    parts: list[str]
    starts: list[int]
    ends: list[int]


@dataclass
class SplitRecord:
    cue: Cue
    parts: int
    extended_ms: int


def _distribute(total_ms: int, weights: list[int], min_ms: int) -> list[int]:
    k = len(weights)
    floors = min(min_ms, total_ms // k)
    base = [floors] * k
    remaining = total_ms - sum(base)
    total_weight = sum(weights) or 1
    exact = [b + remaining * w / total_weight for b, w in zip(base, weights)]
    out = [int(v) for v in exact]
    leftover = total_ms - sum(out)
    order = sorted(range(k), key=lambda i: exact[i] - out[i], reverse=True)
    for i in order[:leftover]:
        out[i] += 1
    return out


def plan_cue(cue: Cue, text: str, next_start_ms: int | None, *, max_cpl: int,
             max_cps: float, min_ms: int = MIN_DURATION_MS, gap_ms: int = GAP_MS,
             max_parts: int = MAX_PARTS) -> CuePlan | None:
    start, end = cue_ms(cue)
    duration = max(1, end - start) / 1000
    body = plain(text).strip()
    if not body:
        return None
    longest = max((len(plain(ln)) for ln in text.split("\n")), default=0)
    cps = len(body) / duration
    if (not max_cps or cps <= max_cps) and (not max_cpl or longest <= max_cpl):
        return None

    needed_ms = round(len(body) / max_cps * 1000) if max_cps else 0
    limit_ms = next_start_ms - gap_ms if next_start_ms is not None else end
    usable_end = max(end, min(limit_ms, start + needed_ms)) if needed_ms else end
    usable = max(1, usable_end - start)

    parts = 1
    if max_cps:
        parts = max(parts, math.ceil(len(body) / (max_cps * usable / 1000)))
    if max_cpl:
        parts = max(parts, math.ceil(longest / (2 * max_cpl)))
    parts = min(parts, max_parts, max(1, usable // min_ms))
    if parts < 1:
        parts = 1

    chunks = split_text(text, parts) if parts > 1 else [text]
    if len(chunks) == 1 and usable_end == end:
        return None

    durations = _distribute(usable_end - start, [max(1, len(plain(c))) for c in chunks], min_ms)
    starts, ends, cursor = [], [], start
    for d in durations:
        starts.append(cursor)
        ends.append(min(usable_end, cursor + d))
        cursor += d
    return CuePlan(cue, chunks, starts, ends)


def apply(srt: SrtFile, texts: dict[int, str], *, max_cpl: int, max_cps: float,
          min_ms: int = MIN_DURATION_MS, gap_ms: int = GAP_MS,
          max_parts: int = MAX_PARTS) -> tuple[SrtFile, dict[int, str], list[SplitRecord]]:
    """Aplica o plano a todas as cues. Sem nenhum plano, devolve tudo como estava."""
    plans = []
    for i, cue in enumerate(srt.cues):
        next_start = cue_ms(srt.cues[i + 1])[0] if i + 1 < len(srt.cues) else None
        plans.append(plan_cue(cue, texts.get(cue.pos, cue.text), next_start,
                              max_cpl=max_cpl, max_cps=max_cps, min_ms=min_ms,
                              gap_ms=gap_ms, max_parts=max_parts))
    if not any(plans):
        return srt, texts, []

    new_cues: list[Cue] = []
    new_texts: dict[int, str] = {}
    records: list[SplitRecord] = []
    for cue, plan in zip(srt.cues, plans):
        if plan is None:
            pos = len(new_cues)
            new_cues.append(replace(cue, pos=pos, index_line=str(pos + 1)))
            new_texts[pos] = texts.get(cue.pos, cue.text)
            continue
        for chunk, start, end in zip(plan.parts, plan.starts, plan.ends):
            pos = len(new_cues)
            new_cues.append(Cue(pos=pos, index_line=str(pos + 1),
                                timing_line=f"{format_ms(start)} --> {format_ms(end)}",
                                lines=chunk.split("\n"), trailing=[""]))
            new_texts[pos] = chunk
        records.append(SplitRecord(cue, len(plan.parts), plan.ends[-1] - cue_ms(cue)[1]))
    new_cues[-1].trailing = []
    return replace(srt, cues=new_cues), new_texts, records
