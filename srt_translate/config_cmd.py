"""Subcomando ``srt-translate config``: lê e altera a configuração."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from .config import (KEYS, PROJECT_FILE, ConfigError, Resolved, project_config_path, resolve,
                     update_file, user_config_path, validate)
from .i18n import t


from .i18n import LocalizedParser, t


def build_parser() -> argparse.ArgumentParser:
    p = LocalizedParser(prog="srt-translate config",
                        description=t("help.config.description"))
    sub = p.add_subparsers(dest="cmd", required=True, title=t("arg.commands"))

    g = sub.add_parser("get", help=t("help.config.get"))
    g.add_argument("key", help=t("help.config.key"))

    s = sub.add_parser("set", help=t("help.config.set"))
    s.add_argument("key", help=t("help.config.key"))
    s.add_argument("value", help=t("help.config.value"))
    s.add_argument("--project", action="store_true", help=t("help.config.project"))

    u = sub.add_parser("unset", help=t("help.config.unset"))
    u.add_argument("key", help=t("help.config.key"))
    u.add_argument("--project", action="store_true", help=t("help.config.project"))

    sh = sub.add_parser("show", help=t("help.config.show"))
    sh.add_argument("--json", action="store_true", help=t("help.config.json"))
    sh.add_argument("--origins", action="store_true", help=t("help.config.origins"))

    pa = sub.add_parser("path", help=t("help.config.path"))
    pa.add_argument("--project", action="store_true", help=t("help.config.project"))

    ed = sub.add_parser("edit", help=t("help.config.edit"))
    ed.add_argument("--project", action="store_true", help=t("help.config.project"))
    return p


def _target_file(project: bool) -> Path:
    if not project:
        return user_config_path()
    return project_config_path(Path.cwd()) or (Path.cwd() / PROJECT_FILE)


def _effective() -> Resolved:
    return resolve({})


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.cmd == "get":
            cfg = _effective()
            value = cfg.get(args.key)
            if value is None:
                print(t("config.key_unset", key=args.key), file=sys.stderr)
                return 1
            print(value)
            return 0

        if args.cmd == "set":
            path = _target_file(args.project)
            update_file(path, {args.key: args.value})
            print(t("config.set_ok", key=args.key, value=validate(args.key, args.value), path=path))
            return 0

        if args.cmd == "unset":
            path = _target_file(args.project)
            update_file(path, {args.key: None})
            print(t("config.unset_ok", key=args.key, path=path))
            return 0

        if args.cmd == "show":
            cfg = _effective()
            if args.json:
                print(json.dumps({"values": cfg.values, "origins": cfg.origins,
                                  "files": {k: str(v) for k, v in cfg.files.items()}},
                                 ensure_ascii=False, indent=2))
                return 0
            for key in KEYS:
                if key not in cfg.values:
                    continue
                origin = f"  [{cfg.describe_origin(key)}]" if args.origins else ""
                print(f"{key} = {cfg.values[key]}{origin}")
            return 0

        if args.cmd == "path":
            print(_target_file(args.project))
            return 0

        if args.cmd == "edit":
            path = _target_file(args.project)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch(exist_ok=True)
            editor = os.environ.get("EDITOR") or ("notepad" if os.name == "nt" else "vi")
            subprocess.run([*editor.split(), str(path)], check=False)
            return 0
    except ConfigError as e:
        print(t("common.error", e=e), file=sys.stderr)
        return 2
    return 2  # pragma: no cover
