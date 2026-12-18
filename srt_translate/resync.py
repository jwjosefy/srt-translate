"""srt-translate resync: corrige os tempos de um .srt com uma transformação linear t' = a*t + b.

A transformação vem de uma destas fontes:
  --reference REF.srt   outra legenda já sincronizada com o vídeo (falas iguais servem de âncora)
  --point SRT=VIDEO     pontos medidos no player (1 ponto: só desloca; 2+: desloca e estica)
  --offset S / --fps DE:PARA   deslocamento em segundos e/ou conversão de fps (ex.: 23.976:25)

    srt-translate resync FILME.en.srt --reference Subs/English.srt
    srt-translate resync FILME.en.srt --point 00:00:24,800=00:00:41,900 --point 00:51:01,961=00:53:28,000
    srt-translate resync FILME.en.srt --reference REF.srt --apply-to FILME.pt-BR.srt --in-place

Sem --in-place, cada arquivo vai para <nome>.resync.srt. Com --in-place, o original é
guardado como <nome>.srt.bak antes. Texto, numeração, encoding e EOL são preservados.
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

from . import srtio
from .config import UI_LANGUAGES
from .i18n import LocalizedParser, language_from_argv, set_language, t

TIME_RE = re.compile(r"^\s*(\d+):(\d{1,2}):(\d{1,2})(?:[,.](\d{1,3}))?\s*$")
MIN_ANCHORS = 10
MAX_ANCHOR_ERROR = 2.0  # s; âncoras mais longe que isso do ajuste são casamentos errados
WARN_MEDIAN_ERROR = 0.3  # s; acima disso uma transformação linear não explica a diferença


def parse_time(text: str) -> float:
    m = TIME_RE.match(text)
    if not m:
        try:
            return float(text)
        except ValueError:
            raise argparse.ArgumentTypeError(f"tempo inválido: {text!r} (use HH:MM:SS,mmm ou segundos)")
    h, mi, s, ms = m.groups()
    return int(h) * 3600 + int(mi) * 60 + int(s) + (int(ms.ljust(3, "0")) / 1000 if ms else 0)


def format_time(t: float) -> str:
    ms = round(max(0.0, t) * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def cue_span(cue: srtio.Cue) -> tuple[float, float]:
    start, end = cue.timing_line.split("-->")
    return parse_time(start.strip()), parse_time(end.strip().split()[0])


def normalize(text: str) -> str:
    """Texto comparável entre versões: sem tags, efeitos sonoros (SDH), nome de quem fala e pontuação."""
    text = re.sub(r"<[^>]+>|\{[^}]*\}|\[[^\]]*\]|\([^)]*\)", " ", text)
    text = re.sub(r"^\s*-?\s*[A-Z][A-Z0-9 .'-]*:\s*", "", text, flags=re.M)
    text = text.lower().replace("gonna", "going to").replace("wanna", "want to")
    return re.sub(r"\s+", " ", re.sub(r"[^\w ]+", " ", text)).strip()


def _unique_starts(srt: srtio.SrtFile) -> dict[str, float]:
    seen: dict[str, list[float]] = {}
    for cue in srt.cues:
        key = normalize(cue.text)
        if len(key.split()) >= 4:
            seen.setdefault(key, []).append(cue_span(cue)[0])
    return {k: v[0] for k, v in seen.items() if len(v) == 1}


def anchors(target: srtio.SrtFile, reference: srtio.SrtFile) -> list[tuple[float, float]]:
    """Pares (tempo no alvo, tempo na referência) de falas que aparecem uma única vez em cada arquivo."""
    t, r = _unique_starts(target), _unique_starts(reference)
    return sorted((t[k], r[k]) for k in t.keys() & r.keys())


def fit(points: list[tuple[float, float]]) -> tuple[float, float]:
    """Mínimos quadrados. Um ponto só: deslocamento puro."""
    if len(points) == 1:
        (x, y), = points
        return 1.0, y - x
    n = len(points)
    sx = sum(x for x, _ in points)
    sy = sum(y for _, y in points)
    sxx = sum(x * x for x, _ in points)
    sxy = sum(x * y for x, y in points)
    den = n * sxx - sx * sx
    if den == 0:
        raise ValueError("os pontos precisam ter tempos diferentes")
    a = (n * sxy - sx * sy) / den
    return a, (sy - a * sx) / n


def robust_fit(points: list[tuple[float, float]]) -> tuple[float, float, list[float]]:
    a, b = fit(points)
    good = [(x, y) for x, y in points if abs(y - (a * x + b)) < MAX_ANCHOR_ERROR]
    if len(good) >= 2:
        a, b = fit(good)
    errors = sorted(abs(y - (a * x + b)) for x, y in good)
    return a, b, errors


def retime(srt: srtio.SrtFile, a: float, b: float) -> None:
    for cue in srt.cues:
        start, end = cue_span(cue)
        cue.timing_line = f"{format_time(a * start + b)} --> {format_time(a * end + b)}"


def _output_for(path: Path, in_place: bool) -> Path:
    return path if in_place else path.with_name(path.stem + ".resync.srt")


def build_parser() -> argparse.ArgumentParser:
    p = LocalizedParser(prog="srt-translate resync", description=t("help.resync.description"))
    p.add_argument("input", type=Path, help=t("help.resync.input"))
    src = p.add_argument_group(t("help.resync.source_group"))
    src.add_argument("--reference", type=Path, help=t("help.resync.reference"))
    src.add_argument("--point", action="append", default=[], metavar="SRT=VIDEO",
                     help=t("help.resync.point"))
    src.add_argument("--offset", type=float, help=t("help.resync.offset"))
    src.add_argument("--fps", metavar="DE:PARA", help=t("help.resync.fps"))
    p.add_argument("--apply-to", type=Path, action="append", default=[], metavar="SRT",
                   help=t("help.resync.apply_to"))
    p.add_argument("-o", "--output", type=Path, help=t("help.resync.output"))
    p.add_argument("--in-place", action="store_true", help=t("help.resync.in_place"))
    p.add_argument("--dry-run", action="store_true", help=t("help.resync.dry_run"))
    p.add_argument("--ui-language", choices=UI_LANGUAGES, help=t("help.ui_language"))
    return p


def _err(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    set_language(language_from_argv(argv))
    args = build_parser().parse_args(argv)
    set_language(args.ui_language)
    manual = args.offset is not None or args.fps
    sources = sum(bool(x) for x in (args.reference, args.point, manual))
    if sources != 1:
        _err(t("resync.one_source"))
        return 2
    for path in [args.input, *args.apply_to, *([args.reference] if args.reference else [])]:
        if not path.is_file():
            _err(t("resync.file_missing", path=path))
            return 2
    try:
        target = srtio.read(args.input)
        others = [(path, srtio.read(path)) for path in args.apply_to]
        if args.reference:
            pairs = anchors(target, srtio.read(args.reference))
            if len(pairs) < MIN_ANCHORS:
                _err(t("resync.too_few_anchors", n=len(pairs), min=MIN_ANCHORS))
                return 1
            a, b, errors = robust_fit(pairs)
            median = errors[len(errors) // 2]
            print(t("resync.anchors", errors=len(errors), pairs=len(pairs),
                    median=median * 1000, maximum=errors[-1] * 1000))
            if median > WARN_MEDIAN_ERROR:
                _err(t("resync.nonlinear_warning"))
        elif args.point:
            pts = []
            for item in args.point:
                if "=" not in item:
                    _err(t("resync.bad_point", item=item))
                    return 2
                pts.append(tuple(parse_time(x.strip()) for x in item.split("=", 1)))
            a, b = fit(pts)
        else:
            a, b = 1.0, 0.0
            if args.fps:
                src_fps, dst_fps = (float(x) for x in args.fps.split(":"))
                a = dst_fps / src_fps
            b = args.offset or 0.0
    except (srtio.SrtParseError, ValueError, argparse.ArgumentTypeError) as e:
        _err(t("resync.error", e=e))
        return 2

    print(t("resync.linear_map", a=a, sign="+" if b >= 0 else "-", b=abs(b)))
    first, last = cue_span(target.cues[0])[0], cue_span(target.cues[-1])[0]
    print(t("resync.first_line", before=format_time(first), after=format_time(a * first + b)))
    print(t("resync.last_line", before=format_time(last), after=format_time(a * last + b)))
    if args.dry_run:
        return 0

    jobs = [(args.input, target, args.output or _output_for(args.input, args.in_place))]
    jobs += [(path, srt, _output_for(path, args.in_place)) for path, srt in others]
    for path, srt, out in jobs:
        if out.exists() and out != path and not args.in_place:
            _err(t("resync.output_exists", path=out))
            return 2
    for path, srt, out in jobs:
        retime(srt, a, b)
        if out == path:
            shutil.copy2(path, path.with_name(path.name + ".bak"))
        tmp = out.with_name(out.name + ".tmp")
        tmp.write_bytes(srtio.dumps(srt))  # mesmo encoding, BOM e EOL do arquivo
        tmp.replace(out)
        print(t("resync.written", path=out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
