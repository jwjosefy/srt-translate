"""Leitura/escrita de .srt preservando o arquivo original.

O parser guarda as linhas cruas (índice, timing, separadores), de modo que
serializar sem traduções reproduz o arquivo byte a byte (para EOL consistente).
Na saída, só as linhas de texto de cada cue são substituídas.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

TIMING_RE = re.compile(
    r"^\s*(\d+):(\d{1,2}):(\d{1,2})[,.](\d{1,3})\s*-->\s*(\d+):(\d{1,2}):(\d{1,2})[,.](\d{1,3})"
)
INPUT_ENCODINGS = ("utf-8", "cp1252", "latin-1")
UTF8_BOM = b"\xef\xbb\xbf"


@dataclass
class Cue:
    pos: int  # posição interna 0..N-1 (o "id" enviado ao modelo)
    index_line: str | None  # linha de numeração crua, ou None se ausente
    timing_line: str
    lines: list[str]  # linhas de texto
    trailing: list[str] = field(default_factory=list)  # linhas em branco depois do texto

    @property
    def text(self) -> str:
        return "\n".join(self.lines)

    @property
    def srt_index(self) -> str:
        return self.index_line.strip() if self.index_line is not None else "?"

    @property
    def duration(self) -> float:
        m = TIMING_RE.match(self.timing_line)
        if not m:
            return 0.0
        g = [int(x) for x in m.groups()]
        start = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 10 ** len(m.group(4))
        end = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 10 ** len(m.group(8))
        return max(0.0, end - start)


@dataclass
class SrtFile:
    cues: list[Cue]
    preamble: list[str]
    encoding: str
    bom: bool
    eol: str
    final_newline: bool


class SrtParseError(ValueError):
    pass


def decode(data: bytes) -> tuple[str, str, bool]:
    """Retorna (texto, encoding, tinha_bom)."""
    bom = data.startswith(UTF8_BOM)
    if bom:
        return data[len(UTF8_BOM):].decode("utf-8"), "utf-8", True
    for enc in INPUT_ENCODINGS:
        try:
            return data.decode(enc), enc, False
        except UnicodeDecodeError:
            continue
    raise SrtParseError("encoding não reconhecido")  # inalcançável: latin-1 decodifica tudo


def parse(data: bytes) -> SrtFile:
    text, encoding, bom = decode(data)
    # EOL misto: vale o majoritário (round-trip byte a byte só para EOL consistente).
    crlf = text.count("\r\n")
    eol = "\r\n" if crlf > text.count("\n") - crlf else "\n"
    final_newline = text.endswith("\n")
    lines = re.split(r"\r?\n", text)
    if final_newline:
        lines.pop()

    timing_idx = [i for i, ln in enumerate(lines) if TIMING_RE.match(ln)]
    if not timing_idx:
        raise SrtParseError("nenhuma cue encontrada (nenhuma linha de timing)")

    # Início de cada bloco: a linha de índice (só dígitos) logo antes do timing, se houver.
    starts = []
    prev_t = -1
    for t in timing_idx:
        has_index = t - 1 > prev_t and lines[t - 1].strip().isdigit()
        starts.append((t - 1 if has_index else t, t))
        prev_t = t

    cues = []
    for n, (start, t) in enumerate(starts):
        end = starts[n + 1][0] if n + 1 < len(starts) else len(lines)
        body = lines[t + 1:end]
        k = len(body)
        while k > 0 and not body[k - 1].strip():
            k -= 1
        cues.append(Cue(
            pos=n,
            index_line=lines[start] if start != t else None,
            timing_line=lines[t],
            lines=body[:k],
            trailing=body[k:],
        ))
    return SrtFile(cues, lines[:starts[0][0]], encoding, bom, eol, final_newline)


def read(path: str | Path) -> SrtFile:
    return parse(Path(path).read_bytes())


def _clean_translation(text: str) -> list[str]:
    # Linha em branco no meio do texto encerraria a cue para os players.
    return [ln.rstrip() for ln in text.replace("\r\n", "\n").split("\n") if ln.strip()]


def dumps(srt: SrtFile, texts: dict[int, str] | None = None,
          encoding: str | None = None, bom: bool | None = None) -> bytes:
    """Serializa. `texts` mapeia pos -> texto traduzido; cues ausentes ficam com o original.

    Sem argumentos, reproduz o arquivo de entrada (mesmo encoding/BOM/EOL).
    """
    texts = texts or {}
    out = list(srt.preamble)
    for cue in srt.cues:
        if cue.index_line is not None:
            out.append(cue.index_line)
        out.append(cue.timing_line)
        out.extend(_clean_translation(texts[cue.pos]) if cue.pos in texts else cue.lines)
        out.extend(cue.trailing)
    body = srt.eol.join(out) + (srt.eol if srt.final_newline else "")
    enc = encoding or srt.encoding
    use_bom = srt.bom if bom is None else bom
    data = body.encode(enc)
    if use_bom and enc.lower().replace("-", "") == "utf8":
        data = UTF8_BOM + data
    return data


def write(path: str | Path, srt: SrtFile, texts: dict[int, str], bom: bool = True) -> None:
    """Grava a saída traduzida sempre em UTF-8 (com BOM por padrão), EOL do original."""
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(dumps(srt, texts, encoding="utf-8", bom=bom))
    tmp.replace(path)
