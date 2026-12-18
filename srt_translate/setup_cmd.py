"""Subcomando ``srt-translate setup``: define motor, modelo e idiomas padrão.

Interativo num terminal; com flags (ou ``--yes``) grava sem perguntar, para
agentes e scripts. Os valores viram config do usuário (ou do projeto, com
``--project``) e são usados em toda rodada até serem sobrepostos por flag/env.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from . import engines
from .config import (DEFAULT_UI_LANGUAGE, PROJECT_FILE, UI_LANGUAGES, ConfigError,
                     project_config_path, resolve, update_file, user_config_path)
from .i18n import LocalizedParser, set_language, t


def build_parser() -> argparse.ArgumentParser:
    p = LocalizedParser(prog="srt-translate setup",
                        description=t("help.setup.description"))
    p.add_argument("--engine", help=t("help.setup.engine", names=", ".join(engines.engine_names())))
    p.add_argument("--model", help=t("help.setup.model"))
    p.add_argument("--engine-cmd", help=t("help.setup.engine_cmd"))
    p.add_argument("--target", help=t("help.setup.target"))
    p.add_argument("--ui", choices=UI_LANGUAGES, help=t("help.setup.ui"))
    p.add_argument("--project", action="store_true", help=t("help.setup.project"))
    p.add_argument("--yes", action="store_true", help=t("help.setup.yes"))
    return p


def _ask(prompt: str, default=None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    while True:
        try:
            raw = input(f"{prompt}{suffix}: ").strip()
        except EOFError:
            return default or ""
        if raw:
            return raw
        if default not in (None, ""):
            return str(default)
        print(f"  {t('setup.required')}")


def _ask_choice(prompt: str, choices: list[str], default: str | None) -> str:
    print(f"{prompt}:")
    for i, choice in enumerate(choices, 1):
        mark = f" {t('setup.current_mark')}" if choice == default else ""
        print(f"  {i}. {choice}{mark}")
    while True:
        raw = _ask(t("setup.choice"), default)
        if raw.isdigit() and 1 <= int(raw) <= len(choices):
            return choices[int(raw) - 1]
        if raw in choices:
            return raw
        print(f"  {t('setup.invalid_choice', options=', '.join(choices))}")


def _detected() -> dict[str, str]:
    found = {}
    for name in engines.engine_names():
        command = engines.DEFAULT_COMMANDS.get(name)
        if command and shutil.which(command):
            found[name] = shutil.which(command) or command
    return found


def _interactive(args, cfg) -> dict:
    values: dict = {}
    detected = _detected()
    if detected:
        print(t("setup.detected"))
        for name, path in detected.items():
            print(f"  - {name}: {path}")
    else:
        print(t("setup.none_detected"))
    print()

    current_engine = args.engine or cfg.get("engine") or next(iter(detected), "claude")
    engine = _ask_choice(t("setup.engine"), engines.engine_names(), current_engine)
    values["engine"] = engine

    if engine == "generic":
        values["engine_cmd"] = _ask(t("setup.generic_cmd"),
                                    args.engine_cmd or cfg.get("engine_cmd"))
    elif args.engine_cmd or cfg.get("engine_cmd"):
        values["engine_cmd"] = args.engine_cmd or cfg.get("engine_cmd")

    suggested_model = args.model or cfg.get("model") or engines.default_model(engine)
    model = _ask(t("setup.model"), suggested_model)
    if model:
        values["model"] = model

    ui_default = args.ui or cfg.get("ui_language") or DEFAULT_UI_LANGUAGE
    values["ui_language"] = _ask_choice(t("setup.ui"), list(UI_LANGUAGES), ui_default)
    set_language(values["ui_language"])  # as perguntas seguintes já saem no idioma escolhido

    target_default = args.target or cfg.get("target_language") or values["ui_language"]
    values["target_language"] = _ask(t("setup.target"), target_default)
    return values


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        cfg = resolve({})
    except ConfigError as e:
        print(t("setup.error", e=e), file=sys.stderr)
        return 2
    path = (project_config_path(Path.cwd()) or Path.cwd() / PROJECT_FILE) if args.project \
        else user_config_path()

    interactive = sys.stdin.isatty() and not args.yes
    explicit = {"engine": args.engine, "model": args.model, "engine_cmd": args.engine_cmd,
                "target_language": args.target, "ui_language": args.ui}
    explicit = {k: v for k, v in explicit.items() if v is not None}

    try:
        if interactive:
            values = _interactive(args, cfg)
        elif explicit:
            values = explicit
        else:
            print(t("setup.current"))
            for key in ("engine", "model", "engine_cmd", "target_language", "ui_language"):
                if key in cfg.values:
                    print(f"  {key} = {cfg.values[key]}  [{cfg.describe_origin(key)}]")
            print()
            print(t("setup.user_file", path=user_config_path()))
            print(t("setup.non_interactive_hint"))
            return 0

        if values.get("engine") and values["engine"] not in engines.ENGINES:
            print(t("setup.unknown_engine", engine=values["engine"]), file=sys.stderr)
            return 2
        if values.get("engine") == "generic" and not (values.get("engine_cmd") or cfg.get("engine_cmd")):
            print(t("setup.generic_requires_cmd"), file=sys.stderr)
            return 2
        update_file(path, values)
    except ConfigError as e:
        print(t("setup.error", e=e), file=sys.stderr)
        return 2

    set_language(values.get("ui_language") or cfg.get("ui_language"))
    print()
    print(t("setup.saved", path=path))
    for key, value in values.items():
        print(f"  {key} = {value}")
    print(t("setup.hint"))
    return 0
