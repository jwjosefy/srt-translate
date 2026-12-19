"""Motor Codex CLI (`codex exec`, não interativo).

Contrato verificado com codex-cli 0.172.0 (2026-12-18):
- o prompt vai por stdin (`-`) e o comando roda em modo read-only, sem repo git;
- ``--output-schema`` recebe um arquivo com o JSON Schema;
- a mensagem final sai no stdout (e também em ``-o <arquivo>``);
- ``--ephemeral`` não persiste a sessão em disco.
Custo não é reportado de forma padronizada -> ``cost_usd = None``.
"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from ..prompt import SCHEMA_JSON
from .base import (ARGV_LIMIT, INVALID_OUTPUT, EngineError, EngineResult,
                   classify_error, extract_json, extract_translations, run_process)


class CodexEngine:
    name = "codex"
    default_model = None
    reports_cost = False

    def __init__(self, command: list[str], model: str | None = None, system_prompt: str = "",
                 timeout: float = 300, argv_limit: int = ARGV_LIMIT):
        self.command = command
        self.model = model
        self.system_prompt = system_prompt
        self.timeout = timeout
        self.argv_limit = argv_limit
        self.cwd = tempfile.mkdtemp(prefix="srt-translate-")
        self.schema_path = Path(self.cwd) / "schema.json"
        self.schema_path.write_text(SCHEMA_JSON, encoding="utf-8")
        self.last_message_path = Path(self.cwd) / "last-message.txt"

    def build_args(self) -> list[str]:
        args = [*self.command, "exec", "--skip-git-repo-check", "--sandbox", "read-only",
                "--ephemeral"]
        if self.model:
            args += ["--model", self.model]
        args += ["--output-schema", str(self.schema_path),
                 "-o", str(self.last_message_path), "-"]
        return args

    def fits(self, prompt: str) -> bool:
        return True  # prompt vai por stdin, sem limite de argv

    def run(self, prompt: str, schema: str | None = None) -> EngineResult:
        self.schema_path.write_text(schema or SCHEMA_JSON, encoding="utf-8")
        full = f"{self.system_prompt}\n\n{prompt}" if self.system_prompt else prompt
        proc = run_process(self.build_args(), prompt=full, timeout=self.timeout, cwd=self.cwd)
        text = ""
        if self.last_message_path.is_file():
            text = self.last_message_path.read_text(encoding="utf-8", errors="replace")
        items = extract_translations(text) or extract_translations(proc.stdout or "")
        data = extract_json(text) or extract_json(proc.stdout or "")
        missing = items is None if schema is None else data is None
        if missing:
            detail = (proc.stderr or proc.stdout or "").strip()[:500]
            kind = classify_error(None, detail) if proc.returncode else INVALID_OUTPUT
            raise EngineError(kind, f"saída sem traduções (rc={proc.returncode}): {detail}")
        return EngineResult(items or [], None, {}, data)

    def cleanup(self) -> None:
        shutil.rmtree(self.cwd, ignore_errors=True)
