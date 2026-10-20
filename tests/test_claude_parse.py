import json
import subprocess

import pytest

from srt_translate import claude as cl
from srt_translate.prompt import SCHEMA


def test_real_success_envelope(envelope):
    res = cl.parse_envelope(envelope("ok.json"))
    assert res.translations == [
        {"id": 0, "text": "<i>Cadê a Jane?</i>"},
        {"id": 1, "text": '♪ Daniel & "Kellner" >> 50% ♪\nSegunda linha.'},
    ]
    assert res.cost_usd == pytest.approx(0.0004759)


def test_real_error_envelope_is_fatal(envelope):
    # Envelope real: is_error=true, mas subtype="success" — a classificação usa api_error_status.
    with pytest.raises(cl.ClaudeError) as e:
        cl.parse_envelope(envelope("error_model_404.json"), returncode=1)
    assert e.value.kind == cl.FATAL


def test_rate_limit_envelope(envelope):
    with pytest.raises(cl.ClaudeError) as e:
        cl.parse_envelope(envelope("synthetic_rate_limit_429.json"), returncode=1)
    assert e.value.kind == cl.RATE_LIMIT


def test_missing_structured_output(envelope):
    with pytest.raises(cl.ClaudeError) as e:
        cl.parse_envelope(envelope("synthetic_missing_structured.json"))
    assert e.value.kind == cl.INVALID_OUTPUT


def test_falls_back_to_result_json():
    env = {"type": "result", "subtype": "success", "is_error": False,
           "result": json.dumps({"translations": [{"id": 5, "text": "Oi"}]})}
    assert cl.parse_envelope(json.dumps(env)).translations == [{"id": 5, "text": "Oi"}]


def test_drops_malformed_items():
    out = {"translations": [{"id": 1, "text": "ok"}, {"id": "2", "text": "x"}, {"text": "y"}, "z"]}
    env = {"is_error": False, "subtype": "success", "structured_output": out}
    assert cl.parse_envelope(json.dumps(env)).translations == [{"id": 1, "text": "ok"}]


@pytest.mark.parametrize("stdout,stderr,kind", [
    ("", "Error: Not logged in · Please run /login", cl.AUTH),
    ("garbage", "", cl.TRANSIENT),
    ("", "Rate limit exceeded", cl.RATE_LIMIT),
])
def test_non_json_output(stdout, stderr, kind):
    with pytest.raises(cl.ClaudeError) as e:
        cl.parse_envelope(stdout, stderr, returncode=1)
    assert e.value.kind == kind


@pytest.mark.parametrize("status,kind", [
    (401, cl.AUTH), (403, cl.AUTH), (429, cl.RATE_LIMIT), (529, cl.RATE_LIMIT),
    (400, cl.FATAL), (404, cl.FATAL), (500, cl.TRANSIENT), (None, cl.TRANSIENT),
])
def test_status_classification(status, kind):
    env = {"is_error": True, "subtype": "success", "api_error_status": status, "result": "boom"}
    with pytest.raises(cl.ClaudeError) as e:
        cl.parse_envelope(json.dumps(env))
    assert e.value.kind == kind


def test_build_args_has_validated_flags():
    r = cl.ClaudeRunner(["claude.exe"], "claude-haiku-5-5", "SYS")
    args = r.build_args("PROMPT")
    r.cleanup()
    assert args[0] == "claude.exe" and args[-1] == "PROMPT"
    for flag in ("-p", "--safe-mode", "--no-session-persistence"):
        assert flag in args
    assert args[args.index("--tools") + 1] == ""
    assert args[args.index("--model") + 1] == "claude-haiku-5-5"
    assert args[args.index("--system-prompt") + 1] == "SYS"
    assert args[args.index("--output-format") + 1] == "json"
    assert json.loads(args[args.index("--json-schema") + 1]) == SCHEMA
    assert "--bare" not in args


def test_argv_too_long_is_refused_before_running():
    r = cl.ClaudeRunner(["does-not-exist.exe"], "m", "SYS", argv_limit=1000)
    with pytest.raises(cl.ClaudeError) as e:
        r.run("x" * 2000)
    r.cleanup()
    assert e.value.kind == cl.ARGV_TOO_LONG
    assert len(subprocess.list2cmdline(r.build_args("x"))) < 1000


def test_resolve_command():
    assert cl.resolve_command("fake.py")[1].endswith("fake.py")
    with pytest.raises(cl.ClaudeError) as e:
        cl.resolve_command("definitely-not-a-real-command-xyz")
    assert e.value.kind == cl.FATAL


def test_runner_end_to_end_with_fake(fake):
    r = fake.runner()
    res = r.run('Translate\n\nINPUT:\n{"cues": [{"id": 3, "text": "<i>Hi & \\"bye\\" >> 100%</i>"}]}')
    r.cleanup()
    assert res.translations == [{"id": 3, "text": 'PT <i>Hi & "bye" >> 100%</i>'}]


def test_runner_timeout(fake):
    fake.mode("sleep")
    r = fake.runner(timeout=1)
    with pytest.raises(cl.ClaudeError) as e:
        r.run('INPUT:\n{"cues": []}')
    r.cleanup()
    assert e.value.kind == cl.TRANSIENT and "timeout" in e.value.message
