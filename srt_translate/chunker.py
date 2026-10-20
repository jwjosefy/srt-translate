"""Agrupa as cues traduzíveis em lotes por orçamento de caracteres e nº de cues."""

from __future__ import annotations

import json
from dataclasses import dataclass

from .srtio import Cue


def needs_translation(cue: Cue) -> bool:
    """Cues vazias ou sem nenhuma letra ('♪ ♪', '- 2009 -') passam direto, sem ir ao modelo."""
    return any(ch.isalpha() for ch in cue.text)


def serialized_size(cue: Cue) -> int:
    """Tamanho da cue como vai no payload JSON (com escapes de aspas e quebras)."""
    return len(json.dumps({"id": cue.pos, "text": cue.text}, ensure_ascii=False)) + 1


@dataclass
class Batch:
    number: int
    cues: list[Cue]


class Chunker:
    def __init__(self, cues: list[Cue], batch_chars: int = 8000, batch_max_cues: int = 150,
                 context_cues: int = 4):
        self.translatable = [c for c in cues if needs_translation(c)]
        self._rank = {c.pos: i for i, c in enumerate(self.translatable)}
        self.batch_chars = batch_chars
        self.batch_max_cues = batch_max_cues
        self.context_cues = context_cues

    def batches(self) -> list[Batch]:
        out: list[Batch] = []
        cur: list[Cue] = []
        size = 0
        for cue in self.translatable:
            s = serialized_size(cue)
            if cur and (size + s > self.batch_chars or len(cur) >= self.batch_max_cues):
                out.append(Batch(len(out) + 1, cur))
                cur, size = [], 0
            cur.append(cue)
            size += s
        if cur:
            out.append(Batch(len(out) + 1, cur))
        return out

    def context_for(self, cues: list[Cue]) -> tuple[list[Cue], list[Cue]]:
        """Cues vizinhas (só leitura) antes e depois de um grupo contíguo ou não."""
        if not cues or self.context_cues <= 0:
            return [], []
        first = self._rank[cues[0].pos]
        last = self._rank[cues[-1].pos]
        n = self.context_cues
        return (self.translatable[max(0, first - n):first],
                self.translatable[last + 1:last + 1 + n])
