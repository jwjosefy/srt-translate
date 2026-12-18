"""Compatibilidade: o motor Claude agora vive em srt_translate.engines.claude."""

from .engines.base import (ARGV_LIMIT, ARGV_TOO_LONG, AUTH, FATAL, INVALID_OUTPUT,
                           RATE_LIMIT, TRANSIENT, EngineError as ClaudeError,
                           EngineResult as ClaudeResult, classify_error as _classify,
                           resolve_command)
from .engines.claude import ClaudeEngine as ClaudeRunner, parse_envelope

__all__ = ["ARGV_LIMIT", "ARGV_TOO_LONG", "AUTH", "FATAL", "INVALID_OUTPUT", "RATE_LIMIT",
           "TRANSIENT", "ClaudeError", "ClaudeResult", "ClaudeRunner", "_classify",
           "parse_envelope", "resolve_command"]
