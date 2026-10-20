# Plano — Tradutor de SRT genérico (`C:\dev\srt\`)

> Status: **SUBSTITUÍDO por [`PLAN.v2.md`](PLAN.v2.md)** (revisão de 2026-10-19).
> Este arquivo fica como histórico da v1. Correções aplicadas na v2:
>
> 1. Contexto vizinho entre lotes (frases que atravessam fronteira, consistência de tom/gênero).
> 2. Retry por cue (aceita as válidas, reenvia só as faltantes/inválidas).
> 3. `id` = posição interna, não o número do SRT.
> 4. Chave do cache completa (inclui `--context`, versão do schema, contexto vizinho).
> 5. Rate limit tratado à parte (backoff + redução de jobs); leitura de `is_error`/`subtype`.
> 6. Transporte via argv (decidido; descartados stdin e arquivo lido pelo modelo).
> 7. Subprocess no Windows: `claude.exe` nativo confirmado, `shutil.which`, sem `shell=True`, `encoding="utf-8"`.
> 8. Formato de saída definido (UTF-8 com BOM, EOL preservado) + edge cases do parser.
> 9. Avisos de legibilidade (CPL/CPS).
> 10. Validação de tags mais justa e menos falsos positivos em "não traduzida".
> 11. Sessões: `--no-session-persistence` (a verificar) ou `cwd` temporário.
> 12. Menores: glossário só TSV, sufixo de idioma não duplica, `DD.srt` como teste opcional.
>
> Data original: 2026-10-19

## 1. Objetivo

Um utilitário **Python** reutilizável que traduz **qualquer** arquivo `.srt` para
**qualquer** idioma, usando o `claude` CLI (headless, `claude -p`) **apenas** para
traduzir cada pequeno lote de falas. O Python é o **orquestrador**: divide, valida,
paraleliza, faz cache, remonta e verifica.

Reutiliza a *ideia* dos scripts PowerShell usados no filme *Disclosure Day*
(split → traduzir → merge → verificar), porém de forma genérica e mais robusta:
a remontagem agora parte do **arquivo original** (timestamps intocados por construção).

---

## 2. Lições dos testes já validados nesta máquina

| Fato verificado | Consequência no design |
|---|---|
| `--model haiku` resolve para `claude-haiku-5-5` | usar o alias `haiku` (ou fixar o ID `claude-haiku-5-5`) |
| `--json-schema` + `--output-format json` devolve o campo `structured_output` **já parseado** | não é preciso extrair JSON do texto livre |
| `--tools ""` funciona e **derruba o overhead** de system prompt (18.5k → 3.4k tokens) | usar sempre; custo por chamada ~US$ 0,0007 |
| stdin **não** é lido como prompt | o prompt vai por **argv** → respeitar o limite ~32k chars do Windows |
| Auth headless funciona com `--safe-mode` | **não** usar `--bare` (quebraria a autenticação OAuth/assinatura) |
| Python **não está instalado** (só o stub da Microsoft Store) | Passo 0: instalar Python |
| `winget` e `node` disponíveis | opções de instalação |

Comando do Claude validado (resposta com `structured_output` correto):

```
claude -p --tools "" --safe-mode --model haiku \
       --output-format json --json-schema "<SCHEMA>" "<PROMPT>"
```

---

## 3. Fluxo (arquitetura)

```
INPUT.srt
   │  srtio.parse()  -> lista de cues {index, timestamp, text, tags}
   ▼
chunker                -> lotes por orçamento de caracteres / nº de cues
   ▼
pipeline (ThreadPool, jobs=N)
   │  cache.get(hash)  -> hit? reutiliza
   │  senão claude.run(prompt, schema) --> subprocess `claude -p ... --json-schema ...`
   │                                        └─ structured_output -> [{id,text}]
   │  cache.put()
   ▼
verify                 -> ids batem? tags preservadas? cues não traduzidas?
   ▼
remontar a partir do ORIGINAL (timestamps intactos) + textos traduzidos
   ▼
OUTPUT.srt  +  OUTPUT.srt.report.txt
```

---

## 4. Estrutura de pastas

```
C:\dev\srt\
├─ README.md
├─ PLAN.md                     # este arquivo
├─ pyproject.toml              # pacote + comando `srt-translate`
├─ .gitignore                  # .cache/  out/  *.tmp
├─ srt_translate/
│  ├─ __init__.py
│  ├─ __main__.py              # python -m srt_translate
│  ├─ cli.py                   # argparse
│  ├─ srtio.py                 # parse/serialize + detecção de encoding (utf-8/utf-8-sig/cp1252/latin-1)
│  ├─ chunker.py               # agrupa cues por orçamento
│  ├─ prompt.py                # system+user prompt, JSON Schema, mapa de idiomas
│  ├─ claude.py                # subprocess do claude, parse do envelope, retries
│  ├─ cache.py                 # cache por hash (resume)
│  ├─ pipeline.py              # concorrência, resume, montagem
│  └─ verify.py                # validação + relatório
├─ prompts/
│  ├─ system.txt               # papel + regras do tradutor (versionado -> entra no hash do cache)
│  └─ glossary.example.txt
├─ tests/
│  ├─ conftest.py
│  ├─ test_srtio.py
│  ├─ test_chunker.py
│  ├─ test_claude_parse.py
│  ├─ test_pipeline.py
│  ├─ fake_claude.py           # mock executável p/ testes offline
│  └─ fixtures/sample.srt
└─ out/                        # saída padrão
```

---

## 5. Interface de linha de comando

```
python -m srt_translate "FILME.srt" --target pt-BR [opções]

  --source en              (default: en)
  --target pt-BR           código ou nome livre
  --model haiku            (default; ou claude-haiku-5-5)
  --jobs 4                 paralelismo
  --batch-chars 8000       orçamento de chars por lote (respeita limite de argv)
  --batch-max-cues 150
  --context ARQ.md         contexto opcional (sinopse, nomes, tom)
  --glossary ARQ.tsv       termos fixos (ex.: nomes próprios)
  --claude-cmd claude      (trocável p/ testes)
  --timeout 300
  --retries 3
  --no-cache | --clear-cache
  --dry-run | --stats
  --overwrite
  -v/--verbose
```

Saída padrão: `FILME.<target>.srt` na mesma pasta do arquivo de entrada
(configurável com `-o/--output`).

---

## 6. Chamada ao Claude (comando exato)

```
claude -p --tools "" --safe-mode --model haiku \
       --output-format json --json-schema "<SCHEMA>" "<PROMPT>"
```

- `--tools ""`  → sem ferramentas, menor overhead, comportamento determinístico.
- `--safe-mode` → ignora CLAUDE.md/skills/hooks/MCP do usuário (resultado reprodutível).
- Prompt via **argv** ⇒ o lote é limitado por tamanho (default 8k chars ⇒ linha de
  comando < ~12k, folgado dentro do limite de ~32k).

### Schema de saída (o modelo devolve em `structured_output`)

```json
{
  "type": "object",
  "properties": {
    "translations": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": {
          "id":   { "type": "integer" },
          "text": { "type": "string" }
        },
        "required": ["id", "text"],
        "additionalProperties": false
      }
    }
  },
  "required": ["translations"],
  "additionalProperties": false
}
```

Resposta esperada:

```json
{"translations":[{"id":13,"text":"Cadê a Jane?"},{"id":14,"text":"Daniel Kellner."}]}
```

### Payload enviado (só o texto, nunca os timestamps)

```json
{
  "source_language": "English",
  "target_language": "Brazilian Portuguese",
  "glossary": { "WARDEX": "WARDEX" },
  "context": "...opcional...",
  "cues": [
    { "id": 13, "text": "Where's Jane?" },
    { "id": 14, "text": "Daniel Kellner." }
  ]
}
```

> Regras no prompt: traduzir de forma natural/idiomática para legendas; manter
> nomes próprios, números, telefones, URLs e tags (`<i>`, `{\an8}`, `♪`, `>>`);
> preservar quebras de linha (`\n`); não mesclar/dividir/omitir cues.

---

## 7. Garantias de integridade

- A montagem final parte do **arquivo original** → numeração e timestamps idênticos
  por construção (mais seguro que o merge anterior).
- Validações:
  - conjuntos de `id` iguais (sem faltar/sobrar/duplicar);
  - contagem de tags por cue (`<i>`, `{\an8}`, `♪`, `>>`) igual ao original;
  - aviso de cues não traduzidas (texto == original) ou vazias.
- Gera `*.report.txt`; código de saída ≠ 0 se algo essencial falhar.

---

## 8. Resiliência

- **Cache** por hash (texto do lote + idiomas + modelo + versão do prompt + glossário)
  em `.cache/` → reexecutar não retraduz. `--clear-cache` limpa.
- **Retry** com backoff; se um lote falhar persistentemente, é **subdividido** e, em
  último caso, mantém o original e registra no relatório.
- **Concorrência** via ThreadPool (`--jobs`); teto de custo opcional.

---

## 9. Testes (offline, sem gastar API)

- `srtio`: round-trip no `DD.srt` real (1994 cues).
- `chunker`: orçamento de caracteres/cues.
- `cache`: hash e resume.
- `fake_claude`: mock executável → exercita o caminho real de `subprocess` sem chamar a API.
- 1 smoke E2E real com um único lote antes de rodar o filme inteiro.

---

## 10. Etapas de construção (após aprovação)

1. **Passo 0:** instalar Python (ou `uv`).
2. Scaffold + `srtio` + testes de round-trip.
3. `chunker` + `cache`.
4. `claude.py` (comando já validado) + parse do envelope + mock.
5. `pipeline` + `verify` + relatório.
6. `cli` + prompts + README + exemplo.
7. Smoke E2E real → depois o filme completo como validação.

---

## 11. Decisões pendentes (revisar)

1. **Python:** instalar via `winget install Python.Python.3.12` (recomendado) ou usar `uv`?
2. **Modelo:** alias `haiku` (sempre o mais novo) ou fixar `claude-haiku-5-5`?
3. **Fase de contexto:** adicionar etapa opcional de extrair nomes/termos → glossário
   (melhora consistência, custa +1 chamada)? Ou só glossário manual?
4. **Concorrência/custo default:** `--jobs 4` e teto de custo (`--max-budget-usd`)?
5. **Saída:** `FILME.<target>.srt` ao lado do original, ou pasta `out/`?
6. **Falha de lote:** abortar ou seguir deixando o original naquele trecho (com aviso)?
