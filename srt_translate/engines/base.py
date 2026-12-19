"""Contrato de motor de tradução e utilitários comuns aos adapters.

Um *engine* é o harness/CLI que executa o modelo (claude, codex, opencode, um
comando qualquer...). O pipeline só conhece esta interface; cada adapter
normaliza a entrada (prompt) e a saída (texto) do seu harness.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, runtime_checkable

# CreateProcessW aceita ~32.767 chars; deixamos folga.
ARGV_LIMIT = 30_000

RATE_LIMIT, AUTH, FATAL, TRANSIENT, INVALID_OUTPUT, ARGV_TOO_LONG = (
    "rate_limit", "auth", "fatal", "transient", "invalid_output", "argv_too_long")


class EngineError(Exception):
    def __init__(self, kind: str, message: str):
        super().__init__(f"[{kind}] {message}")
        self.kind = kind
        self.message = message


@dataclass
class EngineResult:
    translations: list[dict]
    cost_usd: float | None = None   # None quando o harness não reporta custo
    raw: dict = field(default_factory=dict)
    data: dict | list | None = None  # saída estruturada crua (schema alternativo)


@runtime_checkable
class Engine(Protocol):
    name: str
    default_model: str | None
    reports_cost: bool

    def run(self, prompt: str, schema: str | None = None) -> EngineResult: ...
    def fits(self, prompt: str) -> bool: ...
    def cleanup(self) -> None: ...


def resolve_command(cmd: str, allow_shim: bool = False) -> list[str]:
    """'claude' -> [caminho\\claude.exe]; 'x.py' -> [python, x.py]. Nunca via shell.

    `allow_shim` aceita .cmd/.bat (o SO então usa o cmd.exe por baixo): só é seguro
    quando o prompt não vai por argv, pois o shim limita a linha a 8191 chars.
    """
    if cmd.lower().endswith(".py"):
        return [sys.executable, str(Path(cmd).resolve())]
    exe = shutil.which(cmd)
    if not exe:
        raise EngineError(FATAL, f"executável não encontrado: {cmd!r}")
    if exe.lower().endswith((".cmd", ".bat")) and not allow_shim:
        # Passaria pelo cmd.exe: limite de 8191 chars e metacaracteres (<i>, >>, &) quebram.
        raise EngineError(FATAL, f"{exe} é um shim .cmd/.bat; use a instalação nativa")
    return [exe]


def split_command(cmd: str) -> list[str]:
    """Divide um comando em argv sem passar por shell (aspas do Windows incluídas)."""
    if os.name == "nt":
        parts = shlex.split(cmd, posix=False)
        return [p[1:-1] if len(p) >= 2 and p[0] == p[-1] and p[0] in "\"'" else p
                for p in parts]
    return shlex.split(cmd)


def classify_error(status, message: str) -> str:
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


# ---------- extração tolerante da saída ----------

_FENCE_RE = re.compile(r"```(?:json|JSON)?\s*(.+?)```", re.S)


def _valid_items(obj) -> list[dict] | None:
    if isinstance(obj, dict):
        obj = obj.get("translations")
    if not isinstance(obj, list):
        return None
    items = []
    for t in obj:
        if not isinstance(t, dict):
            continue
        i, text = t.get("id"), t.get("text")
        if isinstance(i, str) and i.strip().lstrip("-").isdigit():
            i = int(i)
        if isinstance(i, int) and not isinstance(i, bool) and isinstance(text, str):
            items.append({"id": i, "text": text})
    return items or None


def _json_slices(text: str):
    """Objetos/arrays JSON balanceados embutidos em texto (modelos 'conversadores')."""
    for i, ch in enumerate(text):
        if ch not in "{[":
            continue
        depth = 0
        in_string = escaped = False
        for j in range(i, len(text)):
            c = text[j]
            if in_string:
                if escaped:
                    escaped = False
                elif c == "\\":
                    escaped = True
                elif c == '"':
                    in_string = False
            elif c == '"':
                in_string = True
            elif c in "{[":
                depth += 1
            elif c in "}]":
                depth -= 1
                if depth == 0:
                    yield text[i:j + 1]
                    break


def extract_translations(text: str) -> list[dict] | None:
    """Aceita JSON puro, cercado por ``` ou embutido em prosa; devolve [{id,text}]."""
    if not text:
        return None
    seen = set()
    candidates = [text]
    candidates += [m.group(1) for m in _FENCE_RE.finditer(text)]
    if len(text) <= 500_000:
        candidates += list(_json_slices(text))
    for candidate in candidates:
        candidate = candidate.strip()
        if not candidate or candidate in seen:
            continue
        seen.add(candidate)
        try:
            obj = json.loads(candidate)
        except ValueError:
            continue
        items = _valid_items(obj)
        if items:
            return items
        if isinstance(obj, dict) and isinstance(obj.get("result"), str):
            nested = extract_translations(obj["result"])
            if nested:
                return nested
    return None


def extract_json(text: str):
    """Primeiro objeto/array JSON válido encontrado no texto (puro, cercado ou embutido)."""
    if not text:
        return None
    seen = set()
    candidates = [text]
    candidates += [m.group(1) for m in _FENCE_RE.finditer(text)]
    if len(text) <= 500_000:
        candidates += list(_json_slices(text))
    for candidate in candidates:
        candidate = candidate.strip()
        if not candidate or candidate in seen:
            continue
        seen.add(candidate)
        try:
            return json.loads(candidate)
        except ValueError:
            continue
    return None


def extract_terms(obj) -> dict[str, str]:
    """Normaliza a saída do glossário: {"terms":[{source,target}]}, {src: tgt} ou [[src,tgt]]."""
    terms: dict[str, str] = {}
    if isinstance(obj, dict) and isinstance(obj.get("terms"), list):
        for item in obj["terms"]:
            if isinstance(item, dict) and isinstance(item.get("source"), str) and item["source"].strip():
                target = item.get("target")
                terms[item["source"].strip()] = target.strip() if isinstance(target, str) else ""
    elif isinstance(obj, dict) and obj and all(isinstance(k, str) and isinstance(v, str)
                                               for k, v in obj.items()):
        terms = {k.strip(): v.strip() for k, v in obj.items() if k.strip()}
    elif isinstance(obj, list):
        for item in obj:
            if isinstance(item, (list, tuple)) and len(item) == 2 \
                    and all(isinstance(x, str) for x in item) and item[0].strip():
                terms[item[0].strip()] = item[1].strip()
    return terms


def argv_size(args: list[str]) -> int:
    return len(subprocess.list2cmdline(args))


def run_process(args: list[str], *, prompt: str | None = None, timeout: float = 300,
                cwd: str | None = None) -> subprocess.CompletedProcess:
    """Executa sem shell; prompt por stdin quando dado, senão stdin fechado."""
    kwargs = {"input": prompt} if prompt is not None else {"stdin": subprocess.DEVNULL}
    try:
        return subprocess.run(args, capture_output=True, encoding="utf-8", errors="replace",
                              timeout=timeout, cwd=cwd, **kwargs)
    except subprocess.TimeoutExpired:
        raise EngineError(TRANSIENT, f"timeout após {timeout}s") from None
    except OSError as e:
        raise EngineError(FATAL, f"falha ao executar {args[0]}: {e}") from None

