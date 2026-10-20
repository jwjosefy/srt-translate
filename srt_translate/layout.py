"""Quebra de linhas: rebalanceia a cue em 2 linhas quando alguma passa de max_cpl.

Aplicada na montagem da saída (o cache guarda a tradução crua do modelo).
"""

from __future__ import annotations

from .verify import TAG_STRIP_RE, plain


def _width(text: str) -> int:
    return len(plain(text))


def _break_points(text: str):
    """Espaços fora de tags (não quebra dentro de <font color="...">)."""
    tags = [m.span() for m in TAG_STRIP_RE.finditer(text)]
    for i, ch in enumerate(text):
        if ch == " " and not any(a <= i < b for a, b in tags):
            yield i


def rewrap(text: str, max_cpl: int) -> str:
    if not max_cpl:
        return text
    lines = text.split("\n")
    widest = max(_width(ln) for ln in lines)
    if widest <= max_cpl:
        return text
    if sum(1 for ln in lines if ln.lstrip().startswith("-")) >= 2:
        return text  # diálogo "- A\n- B": cada fala fica na sua linha

    joined = " ".join(ln.strip() for ln in lines)
    best = None
    for i in _break_points(joined):
        top, bottom = joined[:i].rstrip(), joined[i + 1:].lstrip()
        if not plain(top).strip() or not plain(bottom).strip():
            continue
        # Menor linha mais larga; no empate, prefere a de cima mais curta (pirâmide).
        score = (max(_width(top), _width(bottom)), _width(top) > _width(bottom))
        if best is None or score < best[0]:
            best = (score, f"{top}\n{bottom}")
    if best is None or best[0][0] >= widest:
        return text
    return best[1]
