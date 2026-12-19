"""Interface de linha de comando: python -m srt_translate FILME.srt --target pt-BR"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import __version__, config_cmd, extract, resync, retime, setup_cmd, srtio
from .cache import Cache
from .chunker import Chunker, serialized_size
from .config import DEFAULT_UI_LANGUAGE, UI_LANGUAGES, ConfigError
from .config import resolve as resolve_config
from .engines import AUTH, FATAL, EngineError, create_engine, default_model, engine_names
from .glossary import extract_glossary, write_glossary
from .i18n import LocalizedParser, language_from_argv, set_language, t
from .pipeline import FatalError, Options, Pipeline
from .prompt import FILENAME_LANG_CODES, build_payload, build_user_prompt, system_prompt
from .verify import build_report, structural_check, untranslated_alert

EXIT_OK, EXIT_PARTIAL, EXIT_USAGE, EXIT_FATAL, EXIT_INTERRUPTED = 0, 1, 2, 3, 130
SUBCOMMANDS = {"extract": extract.main, "resync": resync.main,
               "config": config_cmd.main, "setup": setup_cmd.main}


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
    p = LocalizedParser(
        prog="srt-translate",
        description=t("help.main.description"),
        epilog=t("help.main.epilog"))
    p.add_argument("input", type=Path, help=t("help.input"))
    p.add_argument("--target", help=t("help.target"))
    p.add_argument("--source", default="en", help=t("help.source"))
    p.add_argument("-o", "--output", type=Path, help=t("help.output"))
    p.add_argument("--engine", help=t("help.engine", names=", ".join(engine_names())))
    p.add_argument("--engine-cmd", help=t("help.engine_cmd"))
    p.add_argument("--claude-cmd", help=argparse.SUPPRESS)  # compatibilidade
    p.add_argument("--model", help=t("help.model"))
    p.add_argument("--jobs", type=int, help=t("help.jobs"))
    p.add_argument("--batch-chars", type=int, default=8000, help=t("help.batch_chars"))
    p.add_argument("--batch-max-cues", type=int, default=150, help=t("help.batch_max_cues"))
    p.add_argument("--context-cues", type=int, default=4, help=t("help.context_cues"))
    p.add_argument("--context", type=Path, help=t("help.context"))
    p.add_argument("--glossary", type=Path, help=t("help.glossary"))
    p.add_argument("--auto-glossary", action="store_true", help=t("help.auto_glossary"))
    p.add_argument("--timeout", type=float, default=300, help=t("help.timeout"))
    p.add_argument("--retries", type=int, default=3, help=t("help.retries"))
    p.add_argument("--max-budget-usd", type=float, help=t("help.max_budget"))
    p.add_argument("--strict", action="store_true", help=t("help.strict"))
    p.add_argument("--max-cpl", type=int, default=42, help=t("help.max_cpl"))
    p.add_argument("--no-wrap", dest="wrap", action="store_false", help=t("help.no_wrap"))
    p.add_argument("--split-long", action="store_true", help=t("help.split_long"))
    p.add_argument("--split-min-duration", type=float, default=0.7, metavar="S",
                   help=t("help.split_min_duration"))
    p.add_argument("--max-cps", type=float, default=21, help=t("help.max_cps"))
    bom = p.add_mutually_exclusive_group()
    bom.add_argument("--out-bom", dest="bom", action="store_true", default=True, help=t("help.out_bom"))
    bom.add_argument("--no-out-bom", dest="bom", action="store_false", help=t("help.no_out_bom"))
    p.add_argument("--cache-dir", type=Path, help=t("help.cache_dir", path=default_cache_dir()))
    cache = p.add_mutually_exclusive_group()
    cache.add_argument("--no-cache", action="store_true", help=t("help.no_cache"))
    cache.add_argument("--clear-cache", action="store_true", help=t("help.clear_cache"))
    p.add_argument("--config", type=Path, help=t("help.config"))
    p.add_argument("--no-config", action="store_true", help=t("help.no_config"))
    p.add_argument("--ui-language", choices=UI_LANGUAGES, help=t("help.ui_language"))
    p.add_argument("--dry-run", action="store_true", help=t("help.dry_run"))
    p.add_argument("--stats", action="store_true", help=t("help.stats"))
    p.add_argument("--overwrite", action="store_true", help=t("help.overwrite"))
    p.add_argument("-v", "--verbose", action="store_true", help=t("help.verbose"))
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}",
                   help=t("help.version"))
    return p


def _err(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    argv = sys.argv[1:] if argv is None else argv
    set_language(language_from_argv(argv))  # --help sai no idioma configurado
    if argv and argv[0] in SUBCOMMANDS:
        return SUBCOMMANDS[argv[0]](argv[1:])
    args = build_parser().parse_args(argv)

    try:
        cfg = resolve_config(
            {"engine": args.engine, "model": args.model, "target_language": args.target,
             "ui_language": args.ui_language, "jobs": args.jobs,
             "engine_cmd": args.engine_cmd or args.claude_cmd,
             "cache_dir": str(args.cache_dir) if args.cache_dir else None,
             "glossary": str(args.glossary) if args.glossary else None,
             "context": str(args.context) if args.context else None},
            explicit=args.config, no_config=args.no_config)
    except ConfigError as e:
        _err(t("cli.config_error", e=e))
        return EXIT_USAGE

    set_language(cfg.get("ui_language"))
    target = cfg.get("target_language")
    if not target:
        _err(t("cli.target_required"))
        return EXIT_USAGE
    engine_name = (cfg.get("engine") or "claude").lower()
    model = cfg.get("model") or default_model(engine_name)
    jobs = int(cfg.get("jobs") or 3)
    ui_language = cfg.get("ui_language") or DEFAULT_UI_LANGUAGE

    if not args.input.is_file():
        _err(t("cli.input_missing", path=args.input))
        return EXIT_USAGE
    try:
        srt = srtio.read(args.input)
    except srtio.SrtParseError as e:
        _err(t("cli.invalid_srt", path=args.input, e=e))
        return EXIT_USAGE

    output = args.output or default_output(args.input, target)
    if output.resolve() == args.input.resolve():
        _err(t("cli.output_is_input", path=output))
        return EXIT_USAGE
    if output.exists() and not args.overwrite and not args.dry_run:
        _err(t("cli.output_exists", path=output))
        return EXIT_USAGE

    glossary_path = Path(cfg.get("glossary")) if cfg.get("glossary") else None
    context_path = Path(cfg.get("context")) if cfg.get("context") else None
    try:
        glossary = load_glossary(glossary_path) if glossary_path else {}
        context = context_path.read_text(encoding="utf-8-sig").strip() if context_path else None
    except OSError as e:
        _err(t("cli.os_error", e=e))
        return EXIT_USAGE

    try:
        runner = create_engine(engine_name, command=cfg.get("engine_cmd"), model=model,
                               system_prompt=system_prompt(), timeout=args.timeout)
    except EngineError as e:
        _err(t("cli.os_error", e=e.message))
        return EXIT_USAGE

    if args.dry_run:
        opts = _options(args, target=target, engine_name=engine_name, model=model, jobs=jobs,
                        glossary=glossary, context=context)
        chunker = Chunker(srt.cues, opts.batch_chars, opts.batch_max_cues, opts.context_cues)
        try:
            return _dry_run(args, srt, chunker, opts, output, runner, cfg, ui_language)
        finally:
            runner.cleanup()

    cache_dir = Path(cfg.get("cache_dir")) if cfg.get("cache_dir") else default_cache_dir()
    cache = Cache(None if args.no_cache else cache_dir)
    if args.clear_cache:
        cache.clear()

    if args.auto_glossary:
        try:
            auto = extract_glossary(runner, cache, engine=engine_name, model=model,
                                    source=args.source, target=target, cues=srt.cues,
                                    log=_err)
        except EngineError as e:
            if e.kind in (AUTH, FATAL):
                runner.cleanup()
                _err(t("cli.fatal", e=e.message))
                return EXIT_FATAL
            _err(t("cli.auto_glossary_failed", e=e.message))
            auto = {}
        if auto:
            glossary = {**auto, **glossary}  # o glossário manual vence
            write_glossary(output.with_name(output.stem + ".glossary.tsv"), auto)

    opts = _options(args, target=target, engine_name=engine_name, model=model, jobs=jobs,
                    glossary=glossary, context=context)
    chunker = Chunker(srt.cues, opts.batch_chars, opts.batch_max_cues, opts.context_cues)

    _err(t("cli.run_header", name=args.input.name, cues=len(srt.cues),
           translatable=len(chunker.translatable), batches=len(chunker.batches()),
           source=opts.source, target=opts.target, engine=engine_name,
           model=opts.model or t("cli.model_default"), jobs=opts.jobs))
    try:
        outcome = Pipeline(srt, runner, cache, opts).run()
    except FatalError as e:
        _err(t("cli.fatal", e=e))
        return EXIT_FATAL
    except KeyboardInterrupt:
        _err(t("cli.interrupted"))
        return EXIT_INTERRUPTED
    finally:
        runner.cleanup()

    out_srt, out_texts = srt, outcome.texts
    if args.split_long:
        out_srt, out_texts, outcome.splits = retime.apply(
            srt, outcome.texts, max_cpl=args.max_cpl, max_cps=args.max_cps,
            min_ms=max(100, round(args.split_min_duration * 1000)))
    data = srtio.dumps(out_srt, out_texts, encoding="utf-8", bom=args.bom)
    structural = structural_check(out_srt, data)
    write = not structural and not (args.strict and outcome.failures)
    if write:
        srtio.write(output, out_srt, out_texts, bom=args.bom)

    report = build_report(input_path=args.input, output_path=output, opts=opts, srt=srt,
                          translatable=len(chunker.translatable), outcome=outcome,
                          structural=structural, written=write)
    report_path = output.with_name(output.name + ".report.txt")
    report_path.write_text(report, encoding="utf-8-sig")

    if args.stats:
        print(report)
    s = outcome.stats
    cost = t("cli.cost_reported", cost=s.cost_usd) if s.cost_reported else t("cli.cost_unreported")
    _err("\n" + t("cli.summary", done=len(outcome.texts), total=len(chunker.translatable),
                  failures=len(outcome.failures), warnings=len(outcome.warnings),
                  calls=s.calls, cost=cost, elapsed=f"{s.elapsed:.0f}"))
    alert = untranslated_alert(outcome, opts.target)
    if alert:
        _err(alert)
    _err(t("cli.output_written", path=output) if write else t("cli.output_not_written"))
    _err(t("cli.report_path", path=report_path))

    if structural:
        return EXIT_FATAL
    return EXIT_PARTIAL if outcome.failures else EXIT_OK


def _options(args, *, target, engine_name, model, jobs, glossary, context) -> Options:
    return Options(
        source=args.source, target=target, engine=engine_name, model=model, jobs=jobs,
        batch_chars=args.batch_chars, batch_max_cues=args.batch_max_cues,
        context_cues=args.context_cues, retries=args.retries,
        max_budget_usd=args.max_budget_usd, max_cpl=args.max_cpl, max_cps=args.max_cps,
        wrap=args.wrap, glossary=glossary, context=context, verbose=args.verbose)


def _dry_run(args, srt, chunker, opts, output, runner, cfg, ui_language) -> int:
    batches = chunker.batches()
    eol = "CRLF" if srt.eol == "\r\n" else "LF"
    print(t("dry.input", path=args.input, encoding=srt.encoding,
            bom=", BOM" if srt.bom else "", eol=eol))
    print(t("dry.output", path=output))
    print(t("dry.engine", engine=opts.engine, model=opts.model or t("cli.model_default"),
            origin=cfg.describe_origin("engine")))
    print(t("dry.languages", source=opts.source, target=opts.target, ui=ui_language))
    print(t("dry.cues", cues=len(srt.cues), translatable=len(chunker.translatable),
            passthrough=len(srt.cues) - len(chunker.translatable)))
    print(t("dry.batches", n=len(batches), chars=opts.batch_chars, max=opts.batch_max_cues))
    for b in batches:
        before, after = chunker.context_for(b.cues)
        prompt = build_user_prompt(build_payload(b.cues, before, after, opts.source, opts.target,
                                                 opts.glossary, opts.context))
        size = sum(serialized_size(c) for c in b.cues)
        fits = "" if runner.fits(prompt) else t("dry.too_long")
        print(t("dry.batch", number=b.number, first=b.cues[0].srt_index, last=b.cues[-1].srt_index,
                cues=len(b.cues), size=size, prompt=len(prompt), fits=fits))
    return EXIT_OK
