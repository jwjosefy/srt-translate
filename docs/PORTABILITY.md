# Portabilidade: motores e harnesses

O `srt-translate` tem dois acoplamentos que são tratados separadamente:

1. **Motor de tradução** (`srt_translate/engines/`): o CLI/agente que executa o modelo.
2. **Hospedagem do agente** (`skills/`, `AGENTS.md`, `.claude-plugin/`): onde a skill roda.

O núcleo (SRT, lotes, validação, cache, layout, extract, resync) não conhece harness.

## Adicionar um motor

Contrato em `engines/base.py`:

```python
class Engine(Protocol):
    name: str
    default_model: str | None
    reports_cost: bool
    def run(self, prompt: str) -> EngineResult: ...
    def fits(self, prompt: str) -> bool: ...
    def cleanup(self) -> None: ...
```

`EngineResult(translations, cost_usd, raw)`; `cost_usd=None` quando o harness não
informa custo. Erros são `EngineError(kind, message)` com `kind` em
`rate_limit | auth | fatal | transient | invalid_output | argv_too_long`.

Passos:

1. Crie `engines/<nome>.py` com a classe (`name`, `default_model`, `reports_cost`).
2. Rode num cwd temporário e nunca use `shell=True`.
3. Prefira **stdin** para o prompt quando o harness suportar (sem limite de argv).
4. Junte o system prompt ao prompt do usuário se o harness não tiver flag própria.
5. Use `extract_translations()` para a saída; JSON Schema nativo é bônus, não requisito
   (a validação por cue do pipeline é a garantia).
6. Registre em `engines/__init__.py` (`ENGINES`, `DEFAULT_COMMANDS`) e adicione testes
   com um fake + fixture de saída.

## Contratos por motor

| Motor | Como roda | Schema | Custo |
|---|---|---|---|
| `claude` | `claude -p --tools "" --safe-mode --no-session-persistence --system-prompt ... --json-schema ... <prompt>` (argv) | nativo | `total_cost_usd` |
| `codex` | `codex exec --skip-git-repo-check --sandbox read-only --ephemeral --output-schema ... -o ... -` (stdin) | nativo | não informado |
| `opencode` | `opencode run --format json --archived [--model provider/model] [--agent ...]` (stdin) | não | não informado |
| `generic` | `--engine-cmd` (stdin; `{prompt}`/`{model}` opcionais) | não | não informado |

Validado em 2026-12-18 com `codex-cli 0.172.0` e `opencode v2.5.1` (testes live dos três
motores passando). As flags mudam com frequência: confirme de novo na versão instalada
antes de confiar no contrato acima.

## Configuração

Precedência: flag > env (`SRT_TRANSLATE_*`) > `.srt-translate.toml` (projeto) >
`config.toml` do usuário > default. Chaves em `config.KEYS`. Caminhos relativos em um
arquivo de config são resolvidos a partir da pasta daquele arquivo.

## Hospedagem do agente

- `skills/srt-translate/SKILL.md`: formato aberto Agent Skills; copie a pasta para o
  diretório de skills do harness.
- `AGENTS.md`: lido por Codex, OpenCode e outros harnesses que seguem esse padrão.
- `.claude-plugin/`: plugin/marketplace do Claude Code.
