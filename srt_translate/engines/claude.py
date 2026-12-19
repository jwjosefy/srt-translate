"""Motor Claude Code (`claude -p`, headless) e leitura do envelope JSON.

Fatos verificados nesta máquina (claude 2.1.303):
- `--system-prompt` substitui o prompt padrão e funciona junto com `--json-schema`
  (overhead ~1.2k tokens em vez de ~3.5k).
- Em erro, o envelope vem com `is_error: true` e `api_error_status` (ex.: 404),
  mas `subtype` continua "success" — não dá para classificar só pelo subtype.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile

from ..prompt import SCHEMA_JSON
from .base import (ARGV_LIMIT, ARGV_TOO_LONG, FATAL, INVALID_OUTPUT, TRANSIENT,
                   EngineError, EngineResult, argv_size, classify_error, resolve_command)


class ClaudeEngine:
    name = "claude"
    default_model = "claude-haiku-5-5"
    reports_cost = True

    def __init__(self, command: list[str], model: str, system_prompt: str, timeout: float = 300,
                 argv_limit: int = ARGV_LIMIT):
        self.command = command
        self.model = model
        self.system_prompt = system_prompt
        self.timeout = timeout
        self.argv_limit = argv_limit
        # cwd neutro: nada de CLAUDE.md do projeto, nada gravado na pasta do usuário.
        self.cwd = tempfile.mkdtemp(prefix="srt-translate-")

    def build_args(self, prompt: str, schema: str | None = None) -> list[str]:
        return [*self.command, "-p", "--tools", "", "--safe-mode", "--no-session-persistence",
                "--model", self.model, "--system-prompt", self.system_prompt,
                "--output-format", "json", "--json-schema", schema or SCHEMA_JSON, prompt]

    def fits(self, prompt: str) -> bool:
        return argv_size(self.build_args(prompt)) <= self.argv_limit

    def run(self, prompt: str, schema: str | None = None) -> EngineResult:
        args = self.build_args(prompt, schema)
        size = argv_size(args)
        if size > self.argv_limit:
            raise EngineError(ARGV_TOO_LONG, f"linha de comando com {size} chars (> {self.argv_limit})")
        try:
            proc = subprocess.run(args, capture_output=True, encoding="utf-8", errors="strict",
                                  timeout=self.timeout, cwd=self.cwd, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            # subprocess.run já mata o processo (claude.exe nativo, sem shell intermediário).
            raise EngineError(TRANSIENT, f"timeout após {self.timeout}s") from None
        except UnicodeDecodeError as e:
            raise EngineError(TRANSIENT, f"saída não é UTF-8 válido: {e}") from None
        except OSError as e:
            raise EngineError(FATAL, f"falha ao executar {args[0]}: {e}") from None
        return parse_envelope(proc.stdout, proc.stderr, proc.returncode,
                              require_translations=schema is None)

    def cleanup(self) -> None:
        shutil.rmtree(self.cwd, ignore_errors=True)


def parse_envelope(stdout: str, stderr: str = "", returncode: int = 0,
                   require_translations: bool = True) -> EngineResult:
    try:
        env = json.loads(stdout)
    except ValueError:
        detail = (stderr or stdout or "").strip()[:500]
        kind = classify_error(None, detail)
        raise EngineError(kind, f"saída não-JSON (rc={returncode}): {detail}") from None
    if not isinstance(env, dict):
        raise EngineError(TRANSIENT, "envelope inesperado")

    cost = float(env.get("total_cost_usd") or 0.0)
    if env.get("is_error") or env.get("subtype") not in (None, "success"):
        status = env.get("api_error_status")
        msg = str(env.get("result") or env.get("subtype") or stderr).strip()
        raise EngineError(classify_error(status, msg), f"status={status}: {msg[:500]}")

    out = env.get("structured_output")
    if out is None and isinstance(env.get("result"), str):
        try:
            out = json.loads(env["result"])
        except ValueError:
            out = None
    if out is not None and not isinstance(out, (dict, list)):
        out = None
    if require_translations:
        if not isinstance(out, dict) or not isinstance(out.get("translations"), list):
            raise EngineError(INVALID_OUTPUT, "structured_output ausente ou fora do schema")
        items = [t for t in out["translations"]
                 if isinstance(t, dict) and isinstance(t.get("id"), int) and isinstance(t.get("text"), str)]
    else:
        if out is None:
            raise EngineError(INVALID_OUTPUT, "structured_output ausente")
        items = []
    return EngineResult(items, cost, env, out)


# Compatibilidade com o nome antigo.
ClaudeRunner = ClaudeEngine


__all__ = ["ClaudeEngine", "ClaudeRunner", "parse_envelope", "resolve_command"]
