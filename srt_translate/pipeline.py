"""Orquestração: lotes em paralelo, cache, retry por cue, subdivisão e rate limit."""

from __future__ import annotations

import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field

from .cache import Cache, make_key
from .chunker import Batch, Chunker
from .engines.base import (ARGV_TOO_LONG, AUTH, FATAL, RATE_LIMIT, EngineError, EngineResult)
from .i18n import t
from .layout import rewrap
from .prompt import (PROMPT_VERSION, SCHEMA_VERSION, build_payload, build_user_prompt, relevant_glossary,
                     system_prompt_hash)
from .srtio import Cue, SrtFile
from .verify import check_cue, looks_untranslated, quality_warnings

# Acima desta fração de cues iguais ao original, a resposta inteira é reenviada uma vez.
ECHO_BATCH_RATIO = 0.3


@dataclass
class Options:
    source: str = "en"
    target: str = "pt-BR"
    engine: str = "claude"
    model: str | None = "claude-haiku-5-5"
    jobs: int = 3
    batch_chars: int = 8000
    batch_max_cues: int = 150
    context_cues: int = 4
    retries: int = 3
    max_budget_usd: float | None = None
    max_cpl: int = 42
    max_cps: float = 21
    wrap: bool = True
    glossary: dict[str, str] = field(default_factory=dict)
    context: str | None = None
    rate_limit_waits: tuple[float, ...] = (30, 60, 120)
    max_rate_limit_waits: int = 8
    retry_backoff: float = 2.0
    verbose: bool = False


@dataclass
class Failure:
    cue: Cue
    reason: str


@dataclass
class Stats:
    batches: int = 0
    batches_from_cache: int = 0
    calls: int = 0
    failed_calls: int = 0
    rate_limits: int = 0
    cost_usd: float = 0.0
    cost_reported: bool = False
    elapsed: float = 0.0


@dataclass
class Outcome:
    texts: dict[int, str]
    failures: list[Failure]
    warnings: list[tuple[Cue, str, list[str]]]
    stats: Stats
    budget_hit: bool = False
    splits: list = field(default_factory=list)


class FatalError(Exception):
    """Erro que interrompe a execução inteira (auth, modelo inválido, rate limit persistente)."""


class _Stopped(Exception):
    pass


class _BudgetExceeded(Exception):
    pass


class Limiter:
    """Semáforo com capacidade ajustável: cai 1 a cada rate limit, sobe após sucessos seguidos."""

    def __init__(self, maximum: int, recover_after: int = 10):
        self.maximum = max(1, maximum)
        self.capacity = self.maximum
        self.active = 0
        self.streak = 0
        self.recover_after = recover_after
        self._cond = threading.Condition()

    def __enter__(self):
        with self._cond:
            while self.active >= self.capacity:
                self._cond.wait()
            self.active += 1
        return self

    def __exit__(self, *exc):
        with self._cond:
            self.active -= 1
            self._cond.notify_all()

    def success(self) -> None:
        with self._cond:
            self.streak += 1
            if self.streak >= self.recover_after and self.capacity < self.maximum:
                self.capacity += 1
                self.streak = 0
                self._cond.notify_all()

    def rate_limited(self) -> None:
        with self._cond:
            self.capacity = max(1, self.capacity - 1)
            self.streak = 0


class Pipeline:
    def __init__(self, srt: SrtFile, runner: Engine, cache: Cache, opts: Options,
                 log=None):
        self.srt = srt
        self.runner = runner
        self.cache = cache
        self.opts = opts
        self.chunker = Chunker(srt.cues, opts.batch_chars, opts.batch_max_cues, opts.context_cues)
        self.limiter = Limiter(opts.jobs)
        self.stats = Stats()
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._budget_hit = False
        self._log = log or (lambda msg: print(msg, file=sys.stderr, flush=True))
        self._sys_hash = system_prompt_hash()
        if opts.max_budget_usd is not None and not getattr(runner, "reports_cost", True):
            self._log(t("pipeline.cost_warning"))

    # ---------- execução ----------

    def run(self) -> Outcome:
        t0 = time.monotonic()
        batches = self.chunker.batches()
        self.stats.batches = len(batches)
        texts: dict[int, str] = {}
        failures: list[Failure] = []
        fatal: BaseException | None = None

        pool = ThreadPoolExecutor(max_workers=max(1, self.opts.jobs))
        try:
            futures = {pool.submit(self._translate_batch, b): b for b in batches}
            for k, fut in enumerate(as_completed(futures), 1):
                b = futures[fut]
                try:
                    done, failed, from_cache = fut.result()
                except FatalError as e:
                    fatal = fatal or e
                    self._stop.set()
                    continue
                except _Stopped:
                    continue
                texts.update(done)
                failures.extend(failed)
                cache_tag = t("pipeline.batch_cache") if from_cache else ""
                fail_tag = t("pipeline.batch_fail", n=len(failed)) if failed else ""
                self._log(t("pipeline.batch_line", k=k, total=len(batches), number=b.number,
                            done=len(done), cues=len(b.cues), cache=cache_tag, fail=fail_tag))
        except KeyboardInterrupt:
            self._stop.set()
            raise
        finally:
            pool.shutdown(wait=True, cancel_futures=True)
            self.stats.elapsed = time.monotonic() - t0
        if fatal:
            raise fatal

        failures.sort(key=lambda f: f.cue.pos)
        if self.opts.wrap:
            texts = {pos: rewrap(t, self.opts.max_cpl) for pos, t in texts.items()}
        warnings = []
        for cue in self.srt.cues:
            if cue.pos in texts:
                w = quality_warnings(cue, texts[cue.pos], self.opts.glossary,
                                     self.opts.max_cpl, self.opts.max_cps)
                if w:
                    warnings.append((cue, texts[cue.pos], w))
        return Outcome(texts, failures, warnings, self.stats, self._budget_hit)

    # ---------- por lote ----------

    def _cache_key(self, batch: Batch) -> str:
        before, after = self.chunker.context_for(batch.cues)
        o = self.opts
        return make_key(
            schema=SCHEMA_VERSION, prompt=PROMPT_VERSION, system=self._sys_hash, engine=o.engine,
            model=o.model, source=o.source, target=o.target,
            cues=[[c.pos, c.text] for c in batch.cues],
            before=[c.text for c in before], after=[c.text for c in after],
            glossary=relevant_glossary(o.glossary, before + batch.cues + after),
            context=o.context or "",
        )

    def _translate_batch(self, batch: Batch) -> tuple[dict[int, str], list[Failure], bool]:
        if self._stop.is_set():
            raise _Stopped
        key = self._cache_key(batch)
        wanted = {c.pos for c in batch.cues}
        done = {p: t for p, t in self.cache.get(key).items() if p in wanted}
        pending = [c for c in batch.cues if c.pos not in done]
        from_cache = not pending
        if from_cache:
            with self._lock:
                self.stats.batches_from_cache += 1
        reasons: dict[int, str] = {}
        if pending:
            self._solve(pending, done, reasons, key)
        failed = [Failure(c, reasons.get(c.pos, "sem tradução")) for c in batch.cues if c.pos not in done]
        return done, failed, from_cache

    def _solve(self, cues: list[Cue], done: dict[int, str], reasons: dict[int, str], key: str) -> None:
        """Traduz `cues`, reenviando só as faltantes/inválidas; subdivide se não convergir."""
        pending = list(cues)
        attempts = 0
        use_context = True
        echo_retried = False
        while pending and attempts <= self.opts.retries:
            before, after = self.chunker.context_for(pending) if use_context else ([], [])
            payload = build_payload(pending, before, after, self.opts.source, self.opts.target,
                                    self.opts.glossary, self.opts.context)
            prompt = build_user_prompt(payload)
            try:
                result = self._call(prompt)
            except _BudgetExceeded:
                for c in pending:
                    reasons[c.pos] = t("pipeline.budget_reason")
                return
            except EngineError as e:
                if e.kind == ARGV_TOO_LONG:
                    if len(pending) > 1:
                        self._split(pending, done, reasons, key)
                        return
                    if use_context and (before or after):
                        use_context = False  # uma cue só: tenta sem as vizinhas
                        continue
                    reasons[pending[0].pos] = e.message
                    return
                if e.kind in (AUTH, FATAL):
                    raise FatalError(e.message) from None
                attempts += 1
                for c in pending:
                    reasons[c.pos] = e.message
                if self.opts.verbose:
                    self._log(t("pipeline.attempt_failed", kind=e.kind,
                                attempt=attempts, total=self.opts.retries + 1, message=e.message))
                if attempts <= self.opts.retries and self._stop.wait(self.opts.retry_backoff * attempts):
                    raise _Stopped
                continue

            attempts += 1
            by_id: dict[int, str] = {}
            for item in result.translations:
                by_id.setdefault(item["id"], item["text"])
            still = []
            accepted: dict[int, str] = {}
            for c in pending:
                tr = by_id.get(c.pos)
                reason = t("pipeline.missing") if tr is None else check_cue(c.text, tr)
                if reason:
                    reasons[c.pos] = reason
                    still.append(c)
                else:
                    accepted[c.pos] = tr
            redo = [] if echo_retried else self._echo_suspects(pending, accepted)
            if redo:
                # Um único reenvio por grupo; na 2ª vez, texto igual é aceito (fica como aviso).
                echo_retried = True
                attempts -= 1
                for c in redo:
                    del accepted[c.pos]
                    reasons[c.pos] = "voltou igual ao original / idioma errado"
                still = sorted(still + redo, key=lambda c: c.pos)
            done.update(accepted)
            if accepted:
                self.cache.put(key, done)
            if still and self.opts.verbose:
                detail = "; ".join(f"#{c.srt_index} {reasons[c.pos]}" for c in still[:5])
                self._log(t("pipeline.resent", n=len(still), detail=detail))
            pending = still

        if len(pending) > 1:
            self._split(pending, done, reasons, key)

    def _echo_suspects(self, pending: list[Cue], accepted: dict[int, str]) -> list[Cue]:
        """Cues que voltaram iguais ao original. Se forem muitas, a resposta inteira é suspeita
        (o modelo pode ter "reescrito" no idioma de origem em vez de traduzir)."""
        got = [c for c in pending if c.pos in accepted]
        echoes = [c for c in got if looks_untranslated(c.text, accepted[c.pos], self.opts.glossary)]
        if not echoes:
            return []
        if len(echoes) >= 3 and len(echoes) / len(got) > ECHO_BATCH_RATIO:
            return got
        return echoes

    def _split(self, cues, done, reasons, key) -> None:
        mid = len(cues) // 2
        self._solve(cues[:mid], done, reasons, key)
        self._solve(cues[mid:], done, reasons, key)

    def _call(self, prompt: str) -> EngineResult:
        waits = 0
        while True:
            if self._stop.is_set():
                raise _Stopped
            self._check_budget()
            with self.limiter:
                try:
                    result = self.runner.run(prompt)
                except EngineError as e:
                    err = e
                else:
                    self.limiter.success()
                    with self._lock:
                        self.stats.calls += 1
                        if result.cost_usd is not None:
                            self.stats.cost_usd += result.cost_usd
                            self.stats.cost_reported = True
                    return result
            with self._lock:
                if err.kind != ARGV_TOO_LONG:
                    self.stats.calls += 1
                    self.stats.failed_calls += 1
            if err.kind != RATE_LIMIT:
                raise err
            self.limiter.rate_limited()
            waits += 1
            with self._lock:
                self.stats.rate_limits += 1
            if waits > self.opts.max_rate_limit_waits:
                raise FatalError(t("pipeline.rate_limit_fatal", waits=waits - 1, message=err.message))
            delay = self.opts.rate_limit_waits[min(waits, len(self.opts.rate_limit_waits)) - 1]
            self._log(t("pipeline.rate_limit_wait", delay=delay, capacity=self.limiter.capacity))
            if self._stop.wait(delay):
                raise _Stopped

    def _check_budget(self) -> None:
        limit = self.opts.max_budget_usd
        if limit is None:
            return
        with self._lock:
            if self.stats.cost_usd >= limit:
                self._budget_hit = True
                raise _BudgetExceeded
