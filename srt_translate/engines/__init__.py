"""Registro de motores de tradução e fábrica a partir das opções da CLI."""

from __future__ import annotations

from .base import (ARGV_LIMIT, ARGV_TOO_LONG, AUTH, FATAL, INVALID_OUTPUT, RATE_LIMIT,
                   TRANSIENT, Engine, EngineError, EngineResult, classify_error,
                   extract_translations, resolve_command, split_command)
from .claude import ClaudeEngine
from .codex import CodexEngine
from .generic import GenericEngine
from .opencode import OpenCodeEngine

ENGINES = {
    "claude": ClaudeEngine,
    "codex": CodexEngine,
    "opencode": OpenCodeEngine,
    "generic": GenericEngine,
}

# Comando padrão de cada motor (None = precisa ser informado, ex.: generic).
DEFAULT_COMMANDS = {
    "claude": "claude",
    "codex": "codex",
    "opencode": "opencode",
    "generic": None,
}


def engine_names() -> list[str]:
    return sorted(ENGINES)


def default_model(name: str) -> str | None:
    cls = ENGINES.get(name)
    return getattr(cls, "default_model", None)


def reports_cost(name: str) -> bool:
    cls = ENGINES.get(name)
    return bool(getattr(cls, "reports_cost", False))


def create_engine(name: str, *, command: str | None = None, model: str | None = None,
                  system_prompt: str = "", timeout: float = 300,
                  argv_limit: int | None = None) -> Engine:
    name = (name or "claude").lower()
    cls = ENGINES.get(name)
    if cls is None:
        raise EngineError(FATAL, f"motor desconhecido: {name!r} "
                                 f"(disponíveis: {', '.join(engine_names())})")
    command = command or DEFAULT_COMMANDS.get(name)
    limit = argv_limit or ARGV_LIMIT
    if name == "claude":
        if not command:
            raise EngineError(FATAL, "informe o executável do claude (--engine-cmd)")
        return ClaudeEngine(resolve_command(command), model or cls.default_model or "",
                            system_prompt, timeout, limit)
    if name == "generic":
        if not command:
            raise EngineError(FATAL, "use --engine-cmd com --engine generic "
                                     "(ex.: --engine-cmd \"ollama run qwen3\")")
        return GenericEngine(command, model, system_prompt, timeout, limit)
    if name in ("codex", "opencode"):
        if not command:
            raise EngineError(FATAL, f"informe o executável do {name} (--engine-cmd)")
        # O prompt vai por stdin: um shim .cmd/.bat do npm é aceitável (argv curto).
        exe = resolve_command(command, allow_shim=True)
        return cls(exe, model, system_prompt, timeout, limit)
    raise EngineError(FATAL, f"motor sem fábrica: {name!r}")  # pragma: no cover


__all__ = [
    "ARGV_LIMIT", "ARGV_TOO_LONG", "AUTH", "FATAL", "INVALID_OUTPUT", "RATE_LIMIT",
    "TRANSIENT", "Engine", "EngineError", "EngineResult", "ENGINES", "DEFAULT_COMMANDS",
    "classify_error", "create_engine", "default_model", "engine_names", "extract_translations",
    "reports_cost", "resolve_command", "split_command", "ClaudeEngine", "CodexEngine",
    "GenericEngine", "OpenCodeEngine",
]
