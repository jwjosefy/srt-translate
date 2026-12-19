import json
import sys
from pathlib import Path

import pytest

from srt_translate.engines import create_engine, engine_names, extract_translations
from srt_translate.engines.base import (ARGV_LIMIT, AUTH, FATAL, INVALID_OUTPUT, TRANSIENT,
                                       EngineError, split_command)
from srt_translate.engines.generic import GenericEngine

FAKE = Path(__file__).parent / "fake_generic.py"


def prompt(cues):
    return "Translate\n\nINPUT:\n" + json.dumps({"cues": cues})


# ---------- extração tolerante ----------

@pytest.mark.parametrize("text", [
    '{"translations": [{"id": 1, "text": "Oi"}]}',
    '```json\n{"translations": [{"id": 1, "text": "Oi"}]}\n```',
    'Claro! Aqui está:\n{"translations": [{"id": 1, "text": "Oi"}]}\nMais alguma coisa?',
    '[{"id": 1, "text": "Oi"}]',
    '{"translations": [{"id": "1", "text": "Oi", "extra": true}]}',
])
def test_extract_translations(text):
    assert extract_translations(text) == [{"id": 1, "text": "Oi"}]


def test_extract_translations_drops_malformed():
    text = '{"translations": [{"id": 1, "text": "ok"}, {"id": "x", "text": "y"}, "z"]}'
    assert extract_translations(text) == [{"id": 1, "text": "ok"}]


def test_extract_translations_nested_result():
    inner = json.dumps({"translations": [{"id": 2, "text": "Aí"}]})
    assert extract_translations(json.dumps({"result": inner})) == [{"id": 2, "text": "Aí"}]


@pytest.mark.parametrize("text", ["", "nada de json", '{"outra": "coisa"}', '{"translations": []}'])
def test_extract_translations_none(text):
    assert extract_translations(text) is None


def test_split_command_windows_quotes():
    parts = split_command('"C:\\Program Files\\x.exe" run --flag')
    assert parts[0] == "C:\\Program Files\\x.exe" and parts[1:] == ["run", "--flag"]


# ---------- motor genérico ----------

def make_engine(monkeypatch, tmp_path, mode="ok", command=None, model=None):
    monkeypatch.setenv("FAKE_GENERIC_MODE", mode)
    log = tmp_path / "prompt.jsonl"
    monkeypatch.setenv("FAKE_GENERIC_LOG", str(log))
    engine = GenericEngine(command or str(FAKE), model=model, system_prompt="SYS RULES", timeout=5)
    return engine, log


def test_generic_stdin_mode(monkeypatch, tmp_path):
    engine, log = make_engine(monkeypatch, tmp_path)
    try:
        res = engine.run(prompt([{"id": 0, "text": "Hi"}]))
    finally:
        engine.cleanup()
    assert res.translations == [{"id": 0, "text": "GEN Hi"}]
    assert res.cost_usd is None
    sent = json.loads(log.read_text(encoding="utf-8").splitlines()[0])["prompt"]
    assert sent.startswith("SYS RULES") and "INPUT:" in sent


@pytest.mark.parametrize("mode", ["fenced", "chatty"])
def test_generic_tolerates_wrapped_json(monkeypatch, tmp_path, mode):
    engine, _ = make_engine(monkeypatch, tmp_path, mode=mode)
    try:
        assert engine.run(prompt([{"id": 1, "text": "A"}])).translations == [{"id": 1, "text": "GEN A"}]
    finally:
        engine.cleanup()


def test_generic_argv_mode_and_model_placeholder(monkeypatch, tmp_path):
    engine, log = make_engine(monkeypatch, tmp_path,
                              command=f'{FAKE} --model {{model}} {{prompt}}', model="qwen3")
    engine.argv_limit = 100
    try:
        assert engine.fits("x" * 10_000) is False  # argv limit conta o prompt gigante
        engine.argv_limit = ARGV_LIMIT
        assert engine.run(prompt([{"id": 0, "text": "B"}])).translations == [{"id": 0, "text": "GEN B"}]
    finally:
        engine.cleanup()
    sent = json.loads(log.read_text(encoding="utf-8").splitlines()[0])["prompt"]
    assert "SYS RULES" in sent


def test_generic_stdin_mode_always_fits(monkeypatch, tmp_path):
    engine, _ = make_engine(monkeypatch, tmp_path)
    try:
        assert engine.fits("x" * 100_000) is True
    finally:
        engine.cleanup()


def test_generic_garbage_is_invalid_output(monkeypatch, tmp_path):
    engine, _ = make_engine(monkeypatch, tmp_path, mode="garbage")
    try:
        with pytest.raises(EngineError) as e:
            engine.run(prompt([{"id": 0, "text": "C"}]))
    finally:
        engine.cleanup()
    assert e.value.kind == INVALID_OUTPUT


def test_generic_auth_error_is_classified(monkeypatch, tmp_path):
    engine, _ = make_engine(monkeypatch, tmp_path, mode="error")
    try:
        with pytest.raises(EngineError) as e:
            engine.run(prompt([{"id": 0, "text": "D"}]))
    finally:
        engine.cleanup()
    assert e.value.kind == AUTH


def test_generic_timeout(monkeypatch, tmp_path):
    engine, _ = make_engine(monkeypatch, tmp_path, mode="sleep")
    engine.timeout = 1
    try:
        with pytest.raises(EngineError) as e:
            engine.run(prompt([{"id": 0, "text": "E"}]))
    finally:
        engine.cleanup()
    assert e.value.kind == TRANSIENT and "timeout" in e.value.message


def test_generic_missing_command():
    with pytest.raises(EngineError) as e:
        create_engine("generic")
    assert e.value.kind == FATAL


def test_registry(tmp_path):
    assert {"claude", "codex", "opencode", "generic"} <= set(engine_names())
    with pytest.raises(EngineError):
        create_engine("nope")
    engine = create_engine("generic", command=str(FAKE), system_prompt="S")
    try:
        assert engine.name == "generic" and engine.reports_cost is False
    finally:
        engine.cleanup()


# ---------- adapters Codex / OpenCode ----------

def test_codex_build_args():
    from srt_translate.engines.codex import CodexEngine
    engine = CodexEngine([sys.executable], model="gpt-5.4", system_prompt="SYS")
    try:
        args = engine.build_args()
        assert args[1:3] == ["exec", "--skip-git-repo-check"]
        assert args[args.index("--sandbox") + 1] == "read-only"
        assert "--ephemeral" in args
        assert args[args.index("--model") + 1] == "gpt-5.4"
        assert args[-1] == "-"
        assert engine.fits("x" * 100_000) is True
    finally:
        engine.cleanup()


def test_codex_run_parses_last_message(monkeypatch):
    import subprocess
    from srt_translate.engines.codex import CodexEngine
    engine = CodexEngine([sys.executable], system_prompt="SYS")
    captured = {}

    def fake_run(args, **kwargs):
        captured.update(kwargs)
        engine.last_message_path.write_text(
            '{"translations": [{"id": 0, "text": "Oi"}]}', encoding="utf-8")
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    monkeypatch.setattr("srt_translate.engines.codex.run_process", fake_run)
    try:
        assert engine.run("PROMPT").translations == [{"id": 0, "text": "Oi"}]
    finally:
        engine.cleanup()
    assert captured["prompt"].startswith("SYS") and "PROMPT" in captured["prompt"]


def test_opencode_parse_events():
    from srt_translate.engines.opencode import parse_opencode_events
    stdout = "\n".join([
        json.dumps({"type": "step_start", "sessionID": "s"}),
        json.dumps({"type": "text", "part": {"text": "Claro! "}}),
        json.dumps({"type": "text", "part": {"text": '{"translations": [{"id": 1, "text": "Oi"}]}'}}),
        "linha que não é json",
    ])
    text = parse_opencode_events(stdout)
    assert text.startswith("Claro!") and "translations" in text


def test_opencode_run(monkeypatch):
    import subprocess
    from srt_translate.engines.opencode import OpenCodeEngine
    engine = OpenCodeEngine([sys.executable], model="subq/savant", system_prompt="SYS")
    captured = {}

    def fake_run(args, **kwargs):
        captured["args"] = args
        captured.update(kwargs)
        line = json.dumps({"type": "text", "part": {"text": '{"translations": [{"id": 2, "text": "Aí"}]}'}})
        return subprocess.CompletedProcess(args, 0, stdout=line + "\n", stderr="")

    monkeypatch.setattr("srt_translate.engines.opencode.run_process", fake_run)
    try:
        result = engine.run("PROMPT")
    finally:
        engine.cleanup()
    assert result.translations == [{"id": 2, "text": "Aí"}]
    assert captured["args"][1:4] == ["run", "--format", "json"]
    assert "--archived" in captured["args"]
    assert captured["args"][captured["args"].index("--model") + 1] == "subq/savant"


def test_claude_engine_shim_keeps_old_names():
    from srt_translate import claude as old
    assert old.ClaudeRunner is not None and old.ClaudeError is EngineError
    assert old.ARGV_LIMIT == ARGV_LIMIT


def test_claude_custom_schema():
    from srt_translate.engines.claude import ClaudeEngine
    engine = ClaudeEngine(["claude.exe"], "m", "SYS")
    try:
        args = engine.build_args("P", '{"type": "object"}')
        assert json.loads(args[args.index("--json-schema") + 1]) == {"type": "object"}
    finally:
        engine.cleanup()


def test_parse_envelope_custom_schema():
    from srt_translate.engines.claude import parse_envelope
    env = {"is_error": False, "subtype": "success",
           "structured_output": {"terms": [{"source": "A", "target": "B"}]}}
    result = parse_envelope(json.dumps(env), require_translations=False)
    assert result.data == {"terms": [{"source": "A", "target": "B"}]}
    assert result.translations == []
    with pytest.raises(EngineError):
        parse_envelope(json.dumps(env))
