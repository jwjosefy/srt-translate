"""Motor OpenCode CLI (`opencode run`, não interativo).

Contrato verificado com opencode v2.5.1 (2026-12-18):
- ``opencode run --format json`` emite eventos JSONL; o texto da resposta vem
  em partes de texto dentro dos eventos;
- o prompt pode ir por stdin;
- ``--model`` usa o formato ``provider/model`` e ``--agent`` escolhe o agente
  (um agente sem permissão de escrita é o ideal);
- ``--archived`` cria a sessão arquivada, fora das listas (bom para automação).
Custo não é reportado de forma padronizada -> ``cost_usd = None``.
"""

from __future__ import annotations

import json
import shutil
import tempfile

from .base import (ARGV_LIMIT, INVALID_OUTPUT, EngineError, EngineResult, classify_error,
                   extract_json, extract_translations, run_process)


def _texts(obj):
    """Coleta strings de campos 'text'/'content' em eventos de formatos variados."""
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key in ("text", "content") and isinstance(value, str):
                yield value
            else:
                yield from _texts(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from _texts(value)


def parse_opencode_events(stdout: str) -> str:
    parts: list[str] = []
    for line in (stdout or "").splitlines():
        line = line.strip()
        if not line.startswith(("{", "[")):
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        parts.extend(_texts(event))
    # eventos podem repetir o mesmo trecho (delta + snapshot); remove repetições seguidas
    deduped: list[str] = []
    for part in parts:
        if not deduped or deduped[-1] != part:
            deduped.append(part)
    return "".join(deduped)


class OpenCodeEngine:
    name = "opencode"
    default_model = None
    reports_cost = False

    def __init__(self, command: list[str], model: str | None = None, system_prompt: str = "",
                 timeout: float = 300, argv_limit: int = ARGV_LIMIT, agent: str | None = None):
        self.command = command
        self.model = model
        self.system_prompt = system_prompt
        self.timeout = timeout
        self.argv_limit = argv_limit
        self.agent = agent
        self.cwd = tempfile.mkdtemp(prefix="srt-translate-")

    def build_args(self) -> list[str]:
        args = [*self.command, "run", "--format", "json", "--archived"]
        if self.model:
            args += ["--model", self.model]
        if self.agent:
            args += ["--agent", self.agent]
        return args

    def fits(self, prompt: str) -> bool:
        return True  # prompt vai por stdin

    def run(self, prompt: str, schema: str | None = None) -> EngineResult:
        full = f"{self.system_prompt}\n\n{prompt}" if self.system_prompt else prompt
        proc = run_process(self.build_args(), prompt=full, timeout=self.timeout, cwd=self.cwd)
        text = parse_opencode_events(proc.stdout or "")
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
