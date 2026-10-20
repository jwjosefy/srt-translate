import subprocess

import pytest

from srt_translate import srtio
from srt_translate.cache import Cache
from srt_translate.pipeline import FatalError, Limiter, Options, Pipeline
from srt_translate.prompt import INPUT_MARKER, build_payload, build_user_prompt


def make_srt(texts):
    blocks = [f"{i + 1}\n00:00:{i:02d},000 --> 00:00:{i:02d},900\n{t}\n" for i, t in enumerate(texts)]
    return srtio.parse("\n".join(blocks).encode())


def opts(**kw):
    base = dict(jobs=1, retries=1, retry_backoff=0, rate_limit_waits=(0.01,), batch_max_cues=150)
    base.update(kw)
    return Options(**base)


def run(fake, srt, tmp_path, cache=True, runner=None, **kw):
    runner = runner or fake.runner()
    try:
        return Pipeline(srt, runner, Cache(tmp_path / "cache" if cache else None), opts(**kw),
                        log=lambda m: None).run()
    finally:
        runner.cleanup()


def test_translates_everything(fake, fixtures, tmp_path):
    srt = srtio.read(fixtures / "sample.srt")
    out = run(fake, srt, tmp_path)
    assert out.failures == []
    assert 4 not in out.texts  # "♪ ♪" não vai ao modelo
    assert out.texts[0] == "PT Where's Jane?"
    assert len(out.texts) == 7
    assert out.stats.calls == 1


def test_payload_has_context_and_positions(fake, tmp_path):
    srt = make_srt([f"Line {i}" for i in range(6)])
    run(fake, srt, tmp_path, batch_max_cues=3, context_cues=2)
    payloads = sorted((c["payload"] for c in fake.calls()), key=lambda p: p["cues"][0]["id"])
    first, second = payloads
    assert [c["id"] for c in first["cues"]] == [0, 1, 2]
    assert "preceding_context" not in first
    assert [c["text"] for c in first["following_context"]] == ["Line 3", "Line 4"]
    assert [c["text"] for c in second["preceding_context"]] == ["Line 1", "Line 2"]
    assert first["target_language"] == "Brazilian Portuguese"


def test_partial_response_resends_only_missing(fake, tmp_path):
    fake.mode("partial", calls="1")
    srt = make_srt(["One", "Two", "Three"])
    out = run(fake, srt, tmp_path)
    assert out.failures == [] and len(out.texts) == 3
    calls = fake.calls()
    assert len(calls) == 2
    assert [c["id"] for c in calls[1]["payload"]["cues"]] == [2]


def test_invalid_cue_falls_back_to_original(fake, tmp_path):
    fake.mode("bad_tags")  # sempre remove <i>: a cue com <i> nunca passa na validação
    srt = make_srt(["Plain one", "<i>Italic</i>", "Plain two"])
    out = run(fake, srt, tmp_path, retries=1)
    assert sorted(out.texts) == [0, 2]
    assert [f.cue.pos for f in out.failures] == [1]
    assert "HTML" in out.failures[0].reason
    # 2 tentativas com o lote (retries=1); a 2ª só com a cue problemática
    assert [len(c["payload"]["cues"]) for c in fake.calls()] == [3, 1]


SENTENCES = ["We need to go now.", "Where did you put it?", "I don't know what happened.",
             "They are coming for us.", "Close the door behind you."]


def test_echoed_batch_is_resent_once_whole(fake, tmp_path):
    # 1ª resposta "no idioma errado": tudo igual ao original -> lote inteiro reenviado uma vez.
    fake.mode("echo", calls="1")
    out = run(fake, make_srt(SENTENCES), tmp_path, retries=0)
    assert [len(c["payload"]["cues"]) for c in fake.calls()] == [5, 5]
    assert out.texts[0] == "PT We need to go now." and out.failures == []


def test_file_already_in_target_language_costs_one_extra_call(fake, tmp_path):
    fake.mode("echo")
    out = run(fake, make_srt(SENTENCES), tmp_path, retries=3)
    assert len(fake.calls()) == 2  # sem explosão de retries/subdivisões
    assert len(out.texts) == 5 and out.failures == []
    assert all("não traduzida" in w[2][-1] for w in out.warnings)


def test_single_echo_resends_only_that_cue(fake, tmp_path):
    fake.mode("echo_one", calls="1")
    out = run(fake, make_srt(SENTENCES), tmp_path)
    assert [c["id"] for c in fake.calls()[1]["payload"]["cues"]] == [0]
    assert out.texts[0] == "PT We need to go now."


def test_prompt_names_target_language():
    srt = make_srt(["Um"])
    payload = build_payload(srt.cues, [], [], "pt-BR", "en", {}, None)
    head = build_user_prompt(payload).split(INPUT_MARKER)[0]
    assert "from Brazilian Portuguese into English" in head
    assert "must be written in English" in head


def test_wrong_ids_are_ignored(fake, tmp_path):
    fake.mode("wrong_ids")
    out = run(fake, make_srt(["One"]), tmp_path, retries=0)
    assert out.texts == {} and out.failures[0].reason == "ausente na resposta"


def test_transient_error_is_retried(fake, tmp_path):
    fake.mode("error", calls="1")
    out = run(fake, make_srt(["One", "Two"]), tmp_path)
    assert len(out.texts) == 2 and out.stats.failed_calls == 1


def test_invalid_output_is_retried(fake, tmp_path):
    fake.mode("invalid", calls="1")
    out = run(fake, make_srt(["One"]), tmp_path)
    assert out.texts == {0: "PT One"}


def test_persistent_failure_subdivides(fake, tmp_path):
    fake.mode("garbage", calls="1,2")  # lote inteiro falha 2x; depois subdivide e funciona
    out = run(fake, make_srt(["A1", "B2", "C3", "D4"]), tmp_path, retries=1)
    assert len(out.texts) == 4
    sizes = [len(c["payload"]["cues"]) for c in fake.calls()]
    assert sizes[:2] == [4, 4] and sorted(sizes[2:]) == [2, 2]


def test_rate_limit_does_not_consume_retries(fake, tmp_path):
    fake.mode("ratelimit", calls="1,2")
    out = run(fake, make_srt(["One"]), tmp_path, retries=0)
    assert out.texts == {0: "PT One"}
    assert out.stats.rate_limits == 2


def test_persistent_rate_limit_is_fatal(fake, tmp_path):
    fake.mode("ratelimit")
    with pytest.raises(FatalError, match="rate limit"):
        run(fake, make_srt(["One"]), tmp_path, max_rate_limit_waits=2)


def test_auth_error_is_fatal(fake, tmp_path):
    fake.mode("auth")
    with pytest.raises(FatalError):
        run(fake, make_srt(["One"]), tmp_path)


def test_cache_resume(fake, tmp_path):
    srt = make_srt(["One", "Two", "Three"])
    fake.mode("partial", calls="1")
    run(fake, srt, tmp_path, retries=0)  # 1ª execução: só 2 de 3
    assert len(fake.calls()) == 1
    out = run(fake, srt, tmp_path)  # 2ª: pede só a que faltou
    assert len(out.texts) == 3
    assert [c["id"] for c in fake.calls()[1]["payload"]["cues"]] == [2]
    out = run(fake, srt, tmp_path)  # 3ª: tudo do cache
    assert len(fake.calls()) == 2 and out.stats.batches_from_cache == 1


def test_no_cache(fake, tmp_path):
    srt = make_srt(["One"])
    run(fake, srt, tmp_path, cache=False)
    run(fake, srt, tmp_path, cache=False)
    assert len(fake.calls()) == 2


def test_argv_limit_splits_batch(fake, tmp_path):
    srt = make_srt([f"Sentence number {i} " + "x" * 300 for i in range(8)])
    probe = fake.runner()
    base = len(subprocess.list2cmdline(probe.build_args("")))
    probe.cleanup()
    out = run(fake, srt, tmp_path, runner=fake.runner(argv_limit=base + 1500))
    assert len(out.texts) == 8 and out.failures == []
    assert all(len(c["payload"]["cues"]) < 8 for c in fake.calls())


def test_budget_stops_calls(fake, tmp_path):
    fake.mode("ok", cost=0.01)
    srt = make_srt([f"Line {i}" for i in range(4)])
    out = run(fake, srt, tmp_path, batch_max_cues=1, max_budget_usd=0.015)
    assert out.budget_hit
    assert len(out.texts) == 2 and len(out.failures) == 2
    assert "teto" in out.failures[0].reason


def test_parallel_jobs(fake, tmp_path):
    srt = make_srt([f"Line {i}" for i in range(12)])
    out = run(fake, srt, tmp_path, jobs=4, batch_max_cues=2)
    assert len(out.texts) == 12 and out.stats.calls == 6


def test_long_lines_are_wrapped(fake, tmp_path):
    srt = make_srt(["word " * 12])
    out = run(fake, srt, tmp_path)
    assert out.texts[0].count("\n") == 1 and out.warnings == []


def test_quality_warnings_without_wrap(fake, tmp_path):
    srt = make_srt(["word " * 12])
    out = run(fake, srt, tmp_path, wrap=False)
    assert out.warnings and "CPL" in out.warnings[0][2][0]


def test_limiter_adapts():
    lim = Limiter(3, recover_after=2)
    lim.rate_limited()
    lim.rate_limited()
    lim.rate_limited()
    assert lim.capacity == 1
    lim.success()
    lim.success()
    assert lim.capacity == 2
