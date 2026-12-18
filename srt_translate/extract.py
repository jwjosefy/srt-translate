"""srt-translate extract: extrai uma legenda de texto de um .mkv/.mp4 usando ffprobe + ffmpeg.

    srt-translate extract FILME.mkv --list          # só lista as faixas
    srt-translate extract FILME.mkv                 # inglês -> FILME.en.srt
    srt-translate extract FILME.mkv --lang fre -o x.srt
    srt-translate extract FILME.mkv --stream 3      # faixa específica
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from .config import UI_LANGUAGES
from .i18n import LocalizedParser, language_from_argv, set_language, t

# ffprobe usa ISO 639-2; aceita também os códigos curtos
LANG_ALIASES = {"en": "eng", "pt": "por", "fr": "fre", "fra": "fre", "es": "spa", "de": "ger", "deu": "ger"}
SHORT_CODES = {"eng": "en", "por": "pt", "fre": "fr", "spa": "es", "ger": "de"}
FONT_TAG_RE = re.compile(r"</?font\b[^>]*>", re.IGNORECASE)
TEXT_CODECS = {"subrip", "srt", "mov_text", "ass", "ssa", "webvtt"}


def probe(video: Path) -> list[dict]:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "s", "-show_streams", "-of", "json", str(video)],
        capture_output=True, encoding="utf-8", check=True).stdout
    return json.loads(out).get("streams", [])


def describe(s: dict) -> str:
    tags, disp = s.get("tags", {}), s.get("disposition", {})
    flags = [f for f in ("default", "forced", "hearing_impaired") if disp.get(f)]
    return (f"#{s['index']} {s.get('codec_name')} lang={tags.get('language', '?')}"
            f" title={tags.get('title', '')!r} {' '.join(flags)}").rstrip()


def pick(streams: list[dict], lang: str) -> dict | None:
    lang = LANG_ALIASES.get(lang.lower(), lang.lower())
    matches = [s for s in streams if s.get("tags", {}).get("language", "").lower() == lang
               and s.get("codec_name") in TEXT_CODECS]
    # prefere a faixa completa: sem forced e sem SDH; empate fica com a ordem do arquivo
    matches.sort(key=lambda s: (s.get("disposition", {}).get("forced", 0),
                                s.get("disposition", {}).get("hearing_impaired", 0)))
    return matches[0] if matches else None


def default_output(video: Path, stream: dict) -> Path:
    lang = stream.get("tags", {}).get("language", "und")
    return video.with_suffix(f".{SHORT_CODES.get(lang, lang)}.srt")


def build_parser() -> argparse.ArgumentParser:
    p = LocalizedParser(prog="srt-translate extract", description=t("help.extract.description"))
    p.add_argument("video", type=Path, help=t("help.extract.video"))
    p.add_argument("--lang", default="eng", help=t("help.extract.lang"))
    p.add_argument("--stream", type=int, help=t("help.extract.stream"))
    p.add_argument("-o", "--output", type=Path, help=t("help.extract.output"))
    p.add_argument("--list", action="store_true", help=t("help.extract.list"))
    p.add_argument("--overwrite", action="store_true", help=t("help.overwrite"))
    p.add_argument("--keep-style", action="store_true", help=t("help.extract.keep_style"))
    p.add_argument("--ui-language", choices=UI_LANGUAGES, help=t("help.ui_language"))
    return p


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    set_language(language_from_argv(argv))
    args = build_parser().parse_args(argv)
    set_language(args.ui_language)

    for tool in ("ffprobe", "ffmpeg"):
        if not shutil.which(tool):
            print(t("extract.tool_missing", tool=tool), file=sys.stderr)
            return 2
    if not args.video.is_file():
        print(t("extract.video_missing", path=args.video), file=sys.stderr)
        return 2
    try:
        streams = probe(args.video)
    except (subprocess.CalledProcessError, json.JSONDecodeError) as e:
        print(t("extract.probe_failed", path=args.video, e=e), file=sys.stderr)
        return 2
    if args.list or not streams:
        for s in streams:
            print(describe(s))
        if not streams:
            print(t("extract.no_streams"), file=sys.stderr)
        return 0 if streams else 1

    if args.stream is not None:
        stream = next((s for s in streams if s["index"] == args.stream), None)
    else:
        stream = pick(streams, args.lang)
    if stream is None:
        print(t("extract.no_text_stream", which=args.stream if args.stream is not None else args.lang),
              file=sys.stderr)
        for s in streams:
            print("  " + describe(s), file=sys.stderr)
        return 1

    output = args.output or default_output(args.video, stream)
    if output.exists() and not args.overwrite:
        print(t("extract.output_exists", path=output), file=sys.stderr)
        return 2
    # SubRip sai como está; ASS/mov_text/webvtt são convertidos (perde estilo, mantém texto e tempo)
    codec = "copy" if stream.get("codec_name") in ("subrip", "srt") else "srt"
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(args.video), "-map", f"0:{stream['index']}",
                        "-c:s", codec, "-f", "srt", str(output)], check=True)
    except subprocess.CalledProcessError as e:
        print(t("extract.ffmpeg_failed", code=e.returncode, index=stream['index']), file=sys.stderr)
        return 2
    if codec != "copy" and not args.keep_style:
        # a conversão do ASS embrulha tudo em <font face=.. size=..>; o tamanho fica enorme em alguns players
        text = output.read_text(encoding="utf-8")
        output.write_text(FONT_TAG_RE.sub("", text), encoding="utf-8", newline="")
    print(f"{describe(stream)} -> {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
