"""Leitura/escrita de .srt preservando o arquivo original.

O parser guarda as linhas cruas (índice, timing, separadores), de modo que
serializar sem traduções reproduz o arquivo byte a byte (para EOL consistente).
Na saída, só as linhas de texto de cada cue são substituídas.
"""

from __future__ import annotations

import html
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
    path = Path(path)
    data = path.read_bytes()
    suffix = path.suffix.lower()
    if suffix in (".ass", ".ssa"):
        return parse_ass(data)
    if suffix == ".vtt":
        return parse_vtt(data)
    return parse(data)


# ---------- outros formatos de entrada (.ass/.ssa, .vtt) ----------

ASS_OVERRIDE_RE = re.compile(r"\{[^}]*\}")
VTT_KARAOKE_RE = re.compile(r"<(?:\d+:)?\d{1,2}:\d{1,2}(?:\.\d+)?>")
ASS_TIME_RE = re.compile(r"^\s*(\d+):(\d{1,2}):(\d{1,2})[.,](\d{1,3})\s*$")


def _timing_line(start_ms: int, end_ms: int) -> str:
    def fmt(ms: int) -> str:
        ms = max(0, int(ms))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    return f"{fmt(start_ms)} --> {fmt(end_ms)}"


def _eol_of(text: str) -> str:
    crlf = text.count("\r\n")
    return "\r\n" if crlf > text.count("\n") - crlf else "\n"


def _ass_ms(value: str) -> int:
    m = ASS_TIME_RE.match(value)
    if not m:
        raise ValueError(f"tempo ASS inválido: {value!r}")
    h, mi, s, frac = m.groups()
    return ((int(h) * 60 + int(mi)) * 60 + int(s)) * 1000 + int(frac.ljust(3, "0")[:3])


def _ass_clean(text: str) -> str:
    text = ASS_OVERRIDE_RE.sub("", text)
    text = text.replace("\\N", "\n").replace("\\n", "\n").replace("\\h", " ")
    # linha vazia dentro da cue encerraria o bloco para players estritos
    return "\n".join(line for line in (ln.strip() for ln in text.split("\n")) if line).strip()


def parse_ass(data: bytes) -> SrtFile:
    """Lê .ass/.ssa: só as falas dos Dialogue (ignora estilos, desenhos e Comments).

    O formato é perdido de propósito: só texto e tempo sobrevivem, e a saída do
    tradutor é sempre .srt.
    """
    text, encoding, bom = decode(data)
    eol = _eol_of(text)
    fields = ["layer", "start", "end", "style", "name", "marginl", "marginr",
              "marginv", "effect", "text"]
    in_events = False
    cues: list[Cue] = []
    for line in re.split(r"\r?\n", text):
        stripped = line.strip()
        if stripped.startswith("["):
            in_events = stripped.lower() == "[events]"
            continue
        if not in_events:
            continue
        if stripped.lower().startswith("format:"):
            fields = [f.strip().lower() for f in stripped.split(":", 1)[1].split(",")]
            continue
        if not stripped.lower().startswith("dialogue:"):
            continue
        record = stripped.split(":", 1)[1].lstrip().split(",", len(fields) - 1)
        if len(record) < len(fields):
            continue
        values = dict(zip(fields, record))
        raw = values.get("text", "")
        if re.search(r"\{\\p[1-9]", raw):  # desenho vetorial, não é fala
            continue
        body = _ass_clean(raw)
        if not body:
            continue
        try:
            start, end = _ass_ms(values.get("start", "")), _ass_ms(values.get("end", ""))
        except ValueError:
            continue
        cues.append(Cue(pos=len(cues), index_line=str(len(cues) + 1),
                        timing_line=_timing_line(start, end), lines=body.split("\n"),
                        trailing=[""]))
    if not cues:
        raise SrtParseError("nenhuma fala encontrada no .ass")
    cues[-1].trailing = []
    return SrtFile(cues, [], encoding, bom, eol, text.endswith("\n"))


def _vtt_ms(value: str) -> int:
    parts = value.strip().split(":")
    if len(parts) == 3:
        h, mi, s = parts
    elif len(parts) == 2:
        h, mi, s = "0", *parts
    else:
        raise ValueError(f"tempo WebVTT inválido: {value!r}")
    return int(h) * 3600000 + int(mi) * 60000 + round(float(s.replace(",", ".")) * 1000)


def _vtt_clean(text: str) -> str:
    text = VTT_KARAOKE_RE.sub("", text)                      # timestamps de karaokê
    text = re.sub(r"<v[^>]*>", "", text)                     # <v Nome>
    text = re.sub(r"</?(?:c|ruby|rt|lang)[^>]*>", "", text)  # classes/rubi
    text = re.sub(r"<(?!/?(?:i|b|u)\b)[^>]+>", "", text)     # mantém <i>, <b>, <u>
    return html.unescape(text).strip()


def parse_vtt(data: bytes) -> SrtFile:
    """Lê WebVTT: só cues com tempo; NOTE/STYLE/REGION e identificadores são pulados."""
    text, encoding, bom = decode(data)
    eol = _eol_of(text)
    lines = re.split(r"\r?\n", text)
    cues: list[Cue] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if "-->" not in line:
            i += 1
            continue
        start_raw, rest = line.split("-->", 1)
        end_raw = rest.strip().split()[0] if rest.strip() else ""
        try:
            start, end = _vtt_ms(start_raw), _vtt_ms(end_raw)
        except ValueError:
            i += 1
            continue
        i += 1
        body = []
        while i < len(lines) and lines[i].strip():
            body.append(_vtt_clean(lines[i]))
            i += 1
        body = [b for b in body if b]
        if body:
            cues.append(Cue(pos=len(cues), index_line=str(len(cues) + 1),
                            timing_line=_timing_line(start, end), lines=body, trailing=[""]))
    if not cues:
        raise SrtParseError("nenhuma cue encontrada no .vtt")
    cues[-1].trailing = []
    return SrtFile(cues, [], encoding, bom, eol, text.endswith("\n"))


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
