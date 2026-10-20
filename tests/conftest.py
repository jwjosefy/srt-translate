import json
import sys
from pathlib import Path

import pytest

from srt_translate.claude import ClaudeRunner
from srt_translate.prompt import system_prompt

TESTS = Path(__file__).parent
FIXTURES = TESTS / "fixtures"
FAKE_CLAUDE = TESTS / "fake_claude.py"


@pytest.fixture
def fixtures() -> Path:
    return FIXTURES


@pytest.fixture
def envelope():
    def load(name: str) -> str:
        return (FIXTURES / "envelopes" / name).read_text(encoding="utf-8")
    return load


@pytest.fixture
def fake(monkeypatch, tmp_path):
    """Configura o fake_claude e devolve um helper com o log das chamadas."""
    log = tmp_path / "calls.jsonl"
    monkeypatch.setenv("FAKE_CLAUDE_LOG", str(log))
    for var in ("FAKE_CLAUDE_MODE", "FAKE_CLAUDE_CALLS", "FAKE_CLAUDE_COST"):
        monkeypatch.delenv(var, raising=False)

    class Fake:
        command = [sys.executable, str(FAKE_CLAUDE)]
        script = str(FAKE_CLAUDE)

        def mode(self, mode: str, calls: str | None = None, cost: float | None = None):
            monkeypatch.setenv("FAKE_CLAUDE_MODE", mode)
            if calls:
                monkeypatch.setenv("FAKE_CLAUDE_CALLS", calls)
            if cost is not None:
                monkeypatch.setenv("FAKE_CLAUDE_COST", str(cost))

        def calls(self) -> list[dict]:
            if not log.exists():
                return []
            return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]

        def runner(self, timeout: float = 30, argv_limit: int | None = None) -> ClaudeRunner:
            r = ClaudeRunner(self.command, "claude-haiku-5-5", system_prompt(), timeout)
            if argv_limit:
                r.argv_limit = argv_limit
            return r

    return Fake()
