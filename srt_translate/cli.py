"""Interface de linha de comando: python -m srt_translate FILME.srt --target pt-BR"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import __version__, extract, resync, srtio
from .cache import Cache
from .chunker import Chunker, serialized_size
from .claude import ClaudeError, ClaudeRunner, resolve_command
from .pipeline import FatalError, Options, Pipeline
from .prompt import FILENAME_LANG_CODES, build_payload, build_user_prompt, system_prompt
from .verify import build_report, structural_check, untranslated_alert

EXIT_OK, EXIT_PARTIAL, EXIT_USAGE, EXIT_FATAL, EXIT_INTERRUPTED = 0, 1, 2, 3, 130
SUBCOMMANDS = {"extract": extract.main, "resync": resync.main}


def default_cache_dir() -> Path:
    project = Path(__file__).resolve().parent.parent
    if (project / "pyproject.toml").exists():  # rodando do checkout (C:\dev\srt)
        return project / ".cache"
    base = os.environ.get("LOCALAPPDATA") or Path.home() / ".cache"
    return Path(base) / "srt-translate" / "cache"


def default_output(input_path: Path, target: str) -> Path:
    """FILME.en.srt -> FILME.pt-BR.srt (não FILME.en.pt-BR.srt)."""
    stem = input_path.stem
    base, _, suffix = stem.rpartition(".")
    if base and suffix.lower() in FILENAME_LANG_CODES:
        stem = base
    return input_path.with_name(f"{stem}.{target}.srt")


def load_glossary(path: Path) -> dict[str, str]:
    """TSV: origem<TAB>destino. Linhas vazias e iniciadas por # são ignoradas.
    Uma coluna só = manter o termo como está."""
    glossary = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        src, _, dst = line.partition("\t")
        if src.strip():
            glossary[src.strip()] = dst.strip() or src.strip()
    return glossary


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="srt-translate",
        description="Traduz um .srt para qualquer idioma usando o claude CLI (headless).",
        epilog="outros comandos: 'srt-translate extract VIDEO' (legenda embutida em mkv/mp4) e "
               "'srt-translate resync SRT' (corrige tempos). Use --help em cada um.")
    p.add_argument("input", type=Path, help="arquivo .srt de entrada")
    p.add_argument("--target", required=True, help="idioma de destino: código (pt-BR, es, ja) ou nome livre")
    p.add_argument("--source", default="en", help="idioma de origem (default: en)")
    p.add_argument("-o", "--output", type=Path, help="arquivo de saída (default: FILME.<target>.srt ao lado)")
    p.add_argument("--model", default="claude-haiku-5-5", help="modelo (default: claude-haiku-5-5)")
    p.add_argument("--jobs", type=int, default=3, help="chamadas paralelas iniciais (default: 3)")
    p.add_argument("--batch-chars", type=int, default=8000, help="orçamento de chars por lote (default: 8000)")
    p.add_argument("--batch-max-cues", type=int, default=150, help="máximo de cues por lote (default: 150)")
    p.add_argument("--context-cues", type=int, default=4, help="cues vizinhas enviadas como contexto (default: 4)")
    p.add_argument("--context", type=Path, help="arquivo com contexto (sinopse, personagens, tom)")
    p.add_argument("--glossary", type=Path, help="glossário TSV: origem<TAB>destino")
    p.add_argument("--claude-cmd", default="claude", help="executável do claude (ou um .py, p/ testes)")
    p.add_argument("--timeout", type=float, default=300, help="timeout por chamada, em s (default: 300)")
    p.add_argument("--retries", type=int, default=3, help="tentativas extras por grupo de cues (default: 3)")
    p.add_argument("--max-budget-usd", type=float, help="teto de custo nominal; ao atingir, para de chamar")
    p.add_argument("--strict", action="store_true", help="não grava a saída se alguma cue ficar sem tradução")
    p.add_argument("--max-cpl", type=int, default=42,
                   help="chars por linha: rebalanceia em 2 linhas e avisa acima disso (default: 42)")
    p.add_argument("--no-wrap", dest="wrap", action="store_false",
                   help="não rebalanceia linhas longas (só avisa)")
    p.add_argument("--max-cps", type=float, default=21, help="aviso: chars por segundo (default: 21)")
    bom = p.add_mutually_exclusive_group()
    bom.add_argument("--out-bom", dest="bom", action="store_true", default=True, help="saída UTF-8 com BOM (default)")
    bom.add_argument("--no-out-bom", dest="bom", action="store_false", help="saída UTF-8 sem BOM")
    p.add_argument("--cache-dir", type=Path, default=None, help=f"pasta do cache (default: {default_cache_dir()})")
    cache = p.add_mutually_exclusive_group()
    cache.add_argument("--no-cache", action="store_true", help="não lê nem grava cache")
    cache.add_argument("--clear-cache", action="store_true", help="apaga o cache antes de rodar")
    p.add_argument("--dry-run", action="store_true", help="só mostra os lotes que seriam enviados; não chama o claude")
    p.add_argument("--stats", action="store_true", help="imprime o relatório completo no terminal ao final")
    p.add_argument("--overwrite", action="store_true", help="sobrescreve a saída se já existir")
    p.add_argument("-v", "--verbose", action="store_true")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def _err(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in SUBCOMMANDS:
        return SUBCOMMANDS[argv[0]](argv[1:])
    args = build_parser().parse_args(argv)

    if not args.input.is_file():
        _err(f"erro: arquivo não encontrado: {args.input}")
        return EXIT_USAGE
    try:
        srt = srtio.read(args.input)
    except srtio.SrtParseError as e:
        _err(f"erro: {args.input} não parece um .srt válido: {e}")
        return EXIT_USAGE

    output = args.output or default_output(args.input, args.target)
    if output.resolve() == args.input.resolve():
        _err(f"erro: a saída seria o próprio arquivo de entrada ({output}); use -o")
        return EXIT_USAGE
    if output.exists() and not args.overwrite and not args.dry_run:
        _err(f"erro: {output} já existe (use --overwrite)")
        return EXIT_USAGE

    try:
        glossary = load_glossary(args.glossary) if args.glossary else {}
        context = args.context.read_text(encoding="utf-8-sig").strip() if args.context else None
    except OSError as e:
        _err(f"erro: {e}")
        return EXIT_USAGE

    opts = Options(
        source=args.source, target=args.target, model=args.model, jobs=args.jobs,
        batch_chars=args.batch_chars, batch_max_cues=args.batch_max_cues,
        context_cues=args.context_cues, retries=args.retries, max_budget_usd=args.max_budget_usd,
        max_cpl=args.max_cpl, max_cps=args.max_cps, wrap=args.wrap, glossary=glossary, context=context,
        verbose=args.verbose,
    )
    chunker = Chunker(srt.cues, opts.batch_chars, opts.batch_max_cues, opts.context_cues)

    if args.dry_run:
        return _dry_run(args, srt, chunker, opts, output)

    cache = Cache(None if args.no_cache else (args.cache_dir or default_cache_dir()))
    if args.clear_cache:
        cache.clear()
    try:
        runner = ClaudeRunner(resolve_command(args.claude_cmd), opts.model, system_prompt(), args.timeout)
    except ClaudeError as e:
        _err(f"erro: {e.message}")
        return EXIT_USAGE

    _err(f"{args.input.name}: {len(srt.cues)} cues, {len(chunker.translatable)} a traduzir, "
         f"{len(chunker.batches())} lote(s); {opts.source} -> {opts.target} ({opts.model}, jobs={opts.jobs})")
    try:
        outcome = Pipeline(srt, runner, cache, opts).run()
    except FatalError as e:
        _err(f"erro fatal: {e}")
        return EXIT_FATAL
    except KeyboardInterrupt:
        _err("interrompido; o progresso já traduzido está no cache.")
        return EXIT_INTERRUPTED
    finally:
        runner.cleanup()

    data = srtio.dumps(srt, outcome.texts, encoding="utf-8", bom=args.bom)
    structural = structural_check(srt, data)
    write = not structural and not (args.strict and outcome.failures)
    if write:
        srtio.write(output, srt, outcome.texts, bom=args.bom)

    report = build_report(input_path=args.input, output_path=output, opts=opts, srt=srt,
                          translatable=len(chunker.translatable), outcome=outcome,
                          structural=structural, written=write)
    report_path = output.with_name(output.name + ".report.txt")
    report_path.write_text(report, encoding="utf-8-sig")

    if args.stats:
        print(report)
    s = outcome.stats
    _err(f"\n{len(outcome.texts)}/{len(chunker.translatable)} traduzidas, {len(outcome.failures)} falha(s), "
         f"{len(outcome.warnings)} aviso(s); {s.calls} chamada(s), US$ {s.cost_usd:.4f} nominal, {s.elapsed:.0f}s")
    alert = untranslated_alert(outcome, opts.target)
    if alert:
        _err(alert)
    _err(f"saída:     {output}" if write else "saída NÃO gravada (ver relatório)")
    _err(f"relatório: {report_path}")

    if structural:
        return EXIT_FATAL
    return EXIT_PARTIAL if outcome.failures else EXIT_OK


def _dry_run(args, srt, chunker, opts, output) -> int:
    batches = chunker.batches()
    eol = "CRLF" if srt.eol == "\r\n" else "LF"
    print(f"Entrada: {args.input} ({srt.encoding}{', BOM' if srt.bom else ''}, {eol})")
    print(f"Saída:   {output}")
    print(f"Cues: {len(srt.cues)} no arquivo, {len(chunker.translatable)} a traduzir "
          f"({len(srt.cues) - len(chunker.translatable)} passam direto)")
    print(f"Lotes: {len(batches)}  (--batch-chars {opts.batch_chars}, --batch-max-cues {opts.batch_max_cues})")
    runner = ClaudeRunner(["claude"], opts.model, system_prompt())
    try:
        for b in batches:
            before, after = chunker.context_for(b.cues)
            prompt = build_user_prompt(build_payload(b.cues, before, after, opts.source, opts.target,
                                                     opts.glossary, opts.context))
            size = sum(serialized_size(c) for c in b.cues)
            fits = "" if runner.fits(prompt) else "  ** excede o limite de argv; será dividido **"
            print(f"  lote {b.number:>3}: cues #{b.cues[0].srt_index}..#{b.cues[-1].srt_index} "
                  f"({len(b.cues)} cues, {size} chars, prompt {len(prompt)} chars){fits}")
    finally:
        runner.cleanup()
    return EXIT_OK
