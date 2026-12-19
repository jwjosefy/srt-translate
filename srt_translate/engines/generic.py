"""Motor genérico: qualquer executável que receba um prompt e imprima texto/JSON.

É a porta de entrada para harnesses sem adapter dedicado (ollama, gemini,
copilot, aider, um script próprio...). O comando vem de ``--engine-cmd``:

- ``{prompt}`` no comando -> o prompt vai por argv (nesse argumento);
- sem ``{prompt}``        -> o prompt vai por stdin;
- ``{model}``            -> substituído pelo modelo configurado.

O stdout é interpretado por :func:`extract_translations` (JSON puro, cercado ou
embutido em prosa); a validação por cue do pipeline continua sendo a garantia.
"""

from __future__ import annotations

import subprocess
import tempfile
import shutil

from .base import (ARGV_LIMIT, ARGV_TOO_LONG, FATAL, INVALID_OUTPUT, TRANSIENT,
                   EngineError, EngineResult, argv_size, classify_error, extract_json,
                   extract_translations, resolve_command, split_command)


class GenericEngine:
    name = "generic"
    default_model = None
    reports_cost = False

    def __init__(self, command: str, model: str | None = None, system_prompt: str = "",
                 timeout: float = 300, argv_limit: int = ARGV_LIMIT):
        parts = split_command(command)
        if not parts:
            raise EngineError(FATAL, "comando vazio em --engine-cmd")
        stdin_mode = not any("{prompt}" in a for a in parts[1:])
        self.command = resolve_command(parts[0], allow_shim=stdin_mode) + parts[1:]
        self.model = model
        self.system_prompt = system_prompt
        self.timeout = timeout
        self.argv_limit = argv_limit
        self.cwd = tempfile.mkdtemp(prefix="srt-translate-")

    def _prepare(self, prompt: str) -> tuple[list[str], str | None]:
        full = f"{self.system_prompt}\n\n{prompt}" if self.system_prompt else prompt
        args = [a.replace("{model}", self.model or "") for a in self.command]
        if any("{prompt}" in a for a in args):
            return [a.replace("{prompt}", full) for a in args], None
        return args, full

    def build_args(self, prompt: str) -> list[str]:
        return self._prepare(prompt)[0]

    def fits(self, prompt: str) -> bool:
        args, stdin_text = self._prepare(prompt)
        return stdin_text is not None or argv_size(args) <= self.argv_limit

    def run(self, prompt: str, schema: str | None = None) -> EngineResult:
        args, stdin_text = self._prepare(prompt)
        if stdin_text is None and argv_size(args) > self.argv_limit:
            raise EngineError(ARGV_TOO_LONG, f"linha de comando com {argv_size(args)} chars "
                                             f"(> {self.argv_limit}); use stdin (sem {{prompt}})")
        kwargs = {"input": stdin_text} if stdin_text is not None else {"stdin": subprocess.DEVNULL}
        try:
            proc = subprocess.run(args, capture_output=True, encoding="utf-8", errors="replace",
                                  timeout=self.timeout, cwd=self.cwd, **kwargs)
        except subprocess.TimeoutExpired:
            raise EngineError(TRANSIENT, f"timeout após {self.timeout}s") from None
        except OSError as e:
            raise EngineError(FATAL, f"falha ao executar {args[0]}: {e}") from None

        items = extract_translations(proc.stdout or "")
        data = extract_json(proc.stdout or "")
        missing = items is None if schema is None else data is None
        if missing:
            detail = (proc.stderr or proc.stdout or "").strip()[:500]
            kind = classify_error(None, detail) if proc.returncode else INVALID_OUTPUT
            raise EngineError(kind, f"saída sem traduções (rc={proc.returncode}): {detail}")
        return EngineResult(items or [], None, {}, data)

    def cleanup(self) -> None:
        shutil.rmtree(self.cwd, ignore_errors=True)
