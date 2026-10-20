"""Chamada ao `claude -p` (headless) e leitura do envelope JSON.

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
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .prompt import SCHEMA_JSON

# CreateProcessW aceita ~32.767 chars; deixamos folga.
ARGV_LIMIT = 30_000

RATE_LIMIT, AUTH, FATAL, TRANSIENT, INVALID_OUTPUT, ARGV_TOO_LONG = (
    "rate_limit", "auth", "fatal", "transient", "invalid_output", "argv_too_long")


class ClaudeError(Exception):
    def __init__(self, kind: str, message: str):
        super().__init__(f"[{kind}] {message}")
        self.kind = kind
        self.message = message


@dataclass
class ClaudeResult:
    translations: list[dict]
    cost_usd: float = 0.0
    raw: dict = field(default_factory=dict)


def resolve_command(cmd: str) -> list[str]:
    """'claude' -> [caminho\\claude.exe]; 'x.py' -> [python, x.py]. Nunca via shell."""
    if cmd.lower().endswith(".py"):
        return [sys.executable, str(Path(cmd).resolve())]
    exe = shutil.which(cmd)
    if not exe:
        raise ClaudeError(FATAL, f"executável não encontrado: {cmd!r}")
    if exe.lower().endswith((".cmd", ".bat")):
        # Passaria pelo cmd.exe: limite de 8191 chars e metacaracteres (<i>, >>, &) quebram.
        raise ClaudeError(FATAL, f"{exe} é um shim .cmd/.bat; use a instalação nativa (claude.exe)")
    return [exe]


def _classify(status, message: str) -> str:
    text = (message or "").lower()
    if status in (429, 529) or any(s in text for s in ("rate limit", "rate_limit", "overloaded",
                                                       "usage limit", "too many requests")):
        return RATE_LIMIT
    if status in (401, 403) or any(s in text for s in ("not logged in", "/login", "authenticat",
                                                       "invalid api key", "oauth")):
        return AUTH
    if status in (400, 404):
        return FATAL
    return TRANSIENT


def parse_envelope(stdout: str, stderr: str = "", returncode: int = 0) -> ClaudeResult:
    try:
        env = json.loads(stdout)
    except ValueError:
        detail = (stderr or stdout or "").strip()[:500]
        kind = _classify(None, detail)
        raise ClaudeError(kind, f"saída não-JSON (rc={returncode}): {detail}") from None
    if not isinstance(env, dict):
        raise ClaudeError(TRANSIENT, "envelope inesperado")

    cost = float(env.get("total_cost_usd") or 0.0)
    if env.get("is_error") or env.get("subtype") not in (None, "success"):
        status = env.get("api_error_status")
        msg = str(env.get("result") or env.get("subtype") or stderr).strip()
        raise ClaudeError(_classify(status, msg), f"status={status}: {msg[:500]}")

    out = env.get("structured_output")
    if out is None and isinstance(env.get("result"), str):
        try:
            out = json.loads(env["result"])
        except ValueError:
            out = None
    if not isinstance(out, dict) or not isinstance(out.get("translations"), list):
        raise ClaudeError(INVALID_OUTPUT, "structured_output ausente ou fora do schema")
    items = [t for t in out["translations"]
             if isinstance(t, dict) and isinstance(t.get("id"), int) and isinstance(t.get("text"), str)]
    return ClaudeResult(items, cost, env)


class ClaudeRunner:
    def __init__(self, command: list[str], model: str, system_prompt: str, timeout: float = 300,
                 argv_limit: int = ARGV_LIMIT):
        self.command = command
        self.model = model
        self.system_prompt = system_prompt
        self.timeout = timeout
        self.argv_limit = argv_limit
        # cwd neutro: nada de CLAUDE.md do projeto, nada gravado na pasta do usuário.
        self.cwd = tempfile.mkdtemp(prefix="srt-translate-")

    def build_args(self, prompt: str) -> list[str]:
        return [*self.command, "-p", "--tools", "", "--safe-mode", "--no-session-persistence",
                "--model", self.model, "--system-prompt", self.system_prompt,
                "--output-format", "json", "--json-schema", SCHEMA_JSON, prompt]

    def fits(self, prompt: str) -> bool:
        return len(subprocess.list2cmdline(self.build_args(prompt))) <= self.argv_limit

    def run(self, prompt: str) -> ClaudeResult:
        args = self.build_args(prompt)
        size = len(subprocess.list2cmdline(args))
        if size > self.argv_limit:
            raise ClaudeError(ARGV_TOO_LONG, f"linha de comando com {size} chars (> {self.argv_limit})")
        try:
            proc = subprocess.run(args, capture_output=True, encoding="utf-8", errors="strict",
                                  timeout=self.timeout, cwd=self.cwd, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            # subprocess.run já mata o processo (claude.exe nativo, sem shell intermediário).
            raise ClaudeError(TRANSIENT, f"timeout após {self.timeout}s") from None
        except UnicodeDecodeError as e:
            raise ClaudeError(TRANSIENT, f"saída não é UTF-8 válido: {e}") from None
        except OSError as e:
            raise ClaudeError(FATAL, f"falha ao executar {args[0]}: {e}") from None
        return parse_envelope(proc.stdout, proc.stderr, proc.returncode)

    def cleanup(self) -> None:
        shutil.rmtree(self.cwd, ignore_errors=True)
