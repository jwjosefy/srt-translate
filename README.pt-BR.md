# srt-translate

[English](README.md) · **Português (Brasil)** · [Español](README.es.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [हिन्दी](README.hi.md) · [العربية](README.ar.md) · [简体中文](README.zh-CN.md)

Traduz qualquer `.srt` para qualquer idioma usando um harness de agente como motor de
tradução: [Claude Code](https://claude.com/claude-code) (padrão), Codex, OpenCode, ou
qualquer comando (`--engine generic`). O Python orquestra tudo: divide em lotes,
paraleliza, valida, faz cache e remonta a partir do **arquivo original**. Numeração e
timestamps ficam idênticos por construção.

- Preserva tags (`<i>`, `<font>`, `{\an8}`), `♪` e `>>`; valida cada fala e reenvia só o que falhou.
- Encoding (UTF-8/cp1252/latin-1), BOM e quebras de linha detectados; sem tradução, a saída é
  byte a byte igual à entrada.
- Cache por lote: interromper e rodar de novo continua de onde parou, sem pagar outra vez.
- Linhas longas são rebalanceadas em 2 (padrão de 42 caracteres por linha).
- Glossário e contexto (sinopse, personagens, tom) para manter nomes consistentes numa série.
- Também extrai legendas embutidas em `.mkv`/`.mp4` e corrige tempos fora de sincronia.

Testado no Windows 11 com Python 3.12, em ~75 mil falas (17 filmes e 2 séries completas).

## Requisitos

- Python 3.11+
- Um harness de agente instalado e autenticado: [Claude Code](https://claude.com/claude-code)
  (`claude`, padrão), [Codex](https://github.com/openai/codex) (`codex`),
  [OpenCode](https://opencode.ai) (`opencode`), ou qualquer comando via
  `--engine generic --engine-cmd "..."`.
  No Windows, prefira instalações nativas quando o prompt vai por argv (Claude): o shim
  `.cmd` do npm limita a linha de comando a 8191 caracteres. Motores que leem o prompt do
  stdin (Codex, OpenCode, generic) aceitam o shim.
- Opcional: [FFmpeg](https://ffmpeg.org/) (`ffmpeg` e `ffprobe` no PATH), para extrair legendas
  embutidas em `.mkv`/`.mp4`.

## Instalação

```powershell
pip install git+https://github.com/jwjosefy/srt-translate
srt-translate --version
```

Para desenvolver:

```powershell
git clone https://github.com/jwjosefy/srt-translate
cd srt-translate
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
```

## Setup e configuração

Rode o wizard uma vez para escolher motor, modelo e idiomas:

```powershell
srt-translate setup
# não interativo (agentes, scripts):
srt-translate setup --engine codex --model gpt-5.4 --target pt-BR --ui pt-BR --yes
```

Os valores ficam num TOML (`%APPDATA%\srt-translate\config.toml` no Windows,
`~/.config/srt-translate/config.toml` no resto) e valem em toda rodada até serem
sobrepostos:

```powershell
srt-translate config show --origins   # valores efetivos e de onde veio cada um
srt-translate config set target_language es
srt-translate config get engine
```

Precedência: flag > env (`SRT_TRANSLATE_*`) > `.srt-translate.toml` do projeto > config do
usuário > default. `--target`, `--engine`, `--model`, `--jobs`, `--ui-language`,
`--glossary` e `--context` sobrepõem só para aquela rodada; `--no-config` ignora os dois
arquivos.

## Uso com um agente (skill/plugin)

A skill ensina o agente ao fluxo completo: achar a legenda certa (ao lado do vídeo, em
`Subs/` ou embutida), estimar o custo, montar glossário e contexto para séries, conferir o
relatório e corrigir sincronia. As preferências de idioma ficam na config do próprio
`srt-translate`, então a mesma memória funciona entre harnesses.

Claude Code (plugin):

```
/plugin install srt-translate --marketplace jwjosefy/srt-translate
```

Qualquer harness que leia `AGENTS.md` (Codex, OpenCode, ...) pega o `AGENTS.md` do
repositório; para os que leem `SKILL.md`, copie `skills/srt-translate` para o diretório de
skills deles. Depois é só pedir, por exemplo: "legenda o filme em D:\Filmes\X em pt-BR".
O CLI precisa estar instalado (seção acima).

## Uso

```powershell
srt-translate "FILME.en.srt" --target pt-BR
# -> FILME.pt-BR.srt  +  FILME.pt-BR.srt.report.txt
```

Exemplos:

```powershell
# ver os lotes sem chamar o motor
srt-translate FILME.srt --target es --dry-run

# outro motor só nesta rodada
srt-translate FILME.srt --target pt-BR --engine codex
srt-translate FILME.srt --target pt-BR --engine generic --engine-cmd "ollama run qwen3"

# com contexto e glossário
srt-translate FILME.srt --target pt-BR --context sinopse.md --glossary termos.tsv

# origem diferente de inglês, saída explícita
srt-translate EP01.srt --source pt-BR --target en -o EP01.en.srt
```

Principais opções (`--help` mostra todas):

| Opção | Default | |
|---|---|---|
| `--target` | config | código (`pt-BR`, `es`, `ja`...) ou nome livre |
| `--source` | `en` | idioma de origem |
| `--engine` | config (`claude`) | `claude`, `codex`, `opencode`, `generic` |
| `--engine-cmd` | nome do motor | executável ou comando (obrigatório no `generic`) |
| `--model` | config ou padrão do motor | ID fixo, para resultado e cache reprodutíveis |
| `--jobs` | config ou 3 | chamadas paralelas; cai sozinho em rate limit |
| `--batch-chars` / `--batch-max-cues` | 8000 / 150 | tamanho do lote |
| `--context-cues` | 4 | falas vizinhas enviadas como contexto (só leitura) |
| `--context ARQ` | config | sinopse, personagens, tom |
| `--glossary ARQ.tsv` | config | `origem<TAB>destino` (ver `prompts/glossary.example.tsv`) |
| `--max-budget-usd` | | teto de custo nominal (só quando o motor informa custo) |
| `--strict` | | não grava a saída se alguma cue falhar |
| `--max-cpl` / `--no-wrap` | 42 | linhas acima disso são rebalanceadas em 2 (exceto diálogos `- A / - B`) |
| `--no-out-bom` | | saída UTF-8 sem BOM (o default é com BOM) |
| `--ui-language` | config (`pt-BR`) | idioma das mensagens/relatório/help: `en`, `pt-BR`, `es`, `fr`, `de`, `hi`, `ar`, `zh-CN` |
| `--config` / `--no-config` | | usa outro arquivo / ignora os arquivos de config |
| `--no-cache` / `--clear-cache` / `--cache-dir` | | |

Códigos de saída: `0` ok · `1` alguma cue ficou no original (ver relatório) ·
`2` erro de uso/entrada · `3` erro fatal (auth, modelo inválido, rate limit persistente) ·
`130` interrompido.

### Custo e tempo

Com o Haiku, um filme de ~1.500 falas leva 1–3 minutos e custa ~US$ 0,03–0,10 (valor nominal
informado pelo `claude`; com assinatura, o limite prático é o rate limit). O custo só aparece
quando o motor informa: o Claude informa; Codex/OpenCode/generic hoje não, então
`--max-budget-usd` não tem efeito neles (a ferramenta avisa).

## Legendas embutidas no vídeo

`srt-translate extract` extrai uma faixa de legenda de texto (SubRip, ASS, mov_text, WebVTT)
de um `.mkv`/`.mp4` (precisa do FFmpeg):

```powershell
srt-translate extract FILME.mkv --list          # lista as faixas
srt-translate extract FILME.mkv                 # inglês -> FILME.en.srt
srt-translate extract FILME.mkv --lang fre      # outro idioma
srt-translate extract FILME.mkv --stream 3      # faixa específica
```

Entre várias faixas do idioma, prefere a que não é *forced* nem *SDH*. Quando nenhuma tem
essas flags (comum), fica com a primeira, que costuma ser a normal; confira com `--list`.
Na conversão de ASS, as tags `<font>` geradas pelo ffmpeg são removidas (`--keep-style` mantém).

## Legenda fora de sincronia

`srt-translate resync` corrige os tempos com uma transformação linear (deslocamento e/ou
velocidade, o caso típico de uma legenda feita para 23,976 fps num vídeo de 25 fps):

```powershell
# com outra legenda já sincronizada, do mesmo idioma (as falas iguais servem de âncora)
srt-translate resync FILME.en.srt --reference Subs\English.srt

# com tempos medidos no player: tempo no .srt = tempo no vídeo (1 ponto desloca; 2+ também esticam)
srt-translate resync FILME.en.srt --point 00:00:24,800=00:00:41,900 --point 00:51:01,961=00:53:28,000

# aplica a mesma correção à tradução e sobrescreve os dois (guarda .bak)
srt-translate resync FILME.en.srt --reference Subs\English.srt --apply-to FILME.pt-BR.srt --in-place
```

Sem `--in-place`, a saída vai para `<nome>.resync.srt`. `--dry-run` só mostra a correção, e
`--offset`/`--fps 23.976:25` aplicam valores manuais. Se o erro mediano das âncoras passar de
0,3 s, a diferença não é linear (cortes ou cenas extras) e o comando avisa.

## Séries e lotes

Para uma série, escreva um glossário e um contexto uma vez e use em todos os episódios:

```tsv
# glossary.tsv: origem<TAB>destino; uma coluna só = manter como está
host	anfitrião
Man in Black	Homem de Preto
Delos
```

```powershell
Get-ChildItem "D:\Series\Show" -Recurse -Filter *.mkv | ForEach-Object {
    $en  = Join-Path $env:TEMP "$($_.BaseName).en.srt"
    $out = Join-Path $_.DirectoryName "$($_.BaseName).pt-BR.srt"
    if (Test-Path -LiteralPath $out) { return }
    srt-translate extract $_.FullName -o $en --overwrite
    srt-translate $en --target pt-BR -o $out --glossary glossary.tsv --context context.md
}
```

### Jellyfin / Plex

- Nomeie a saída como `<nome do vídeo>.pt-BR.srt` (é o default quando a entrada está ao lado do
  vídeo); o Jellyfin reconhece como Portuguese (Brazil).
- O Jellyfin trata `pt-br` e `por` como idiomas diferentes. Se a biblioteca baixa legendas
  automaticamente em `por` (plugin Open Subtitles), ela vai baixar uma `.por.srt` (geralmente de
  Portugal) mesmo com a sua `.pt-BR.srt` lá. Tire `Portuguese` dos idiomas de download da biblioteca.

## Como funciona

1. **Parse** (`srtio`): detecta encoding (utf-8/cp1252/latin-1), BOM e EOL e guarda as
   linhas cruas. Serializar sem mudanças reproduz o arquivo byte a byte.
2. **Lotes** (`chunker`): cues sem nenhuma letra (`♪ ♪`) passam direto. O orçamento
   é sobre o tamanho **serializado** em JSON. Cada lote leva as falas vizinhas
   como contexto.
3. **Chamada** (`engines/`): cada adapter chama seu harness em modo headless. Claude:
   `claude -p --tools "" --safe-mode --no-session-persistence --system-prompt <regras>
   --output-format json --json-schema <schema> <prompt>` (prompt por argv, limite de
   30.000 chars verificado antes; se passar, o lote é dividido). Codex (`codex exec`),
   OpenCode (`opencode run`) e comandos genéricos recebem o prompt por stdin e podem usar
   o suporte a schema do próprio harness. Roda num cwd temporário e nunca usa `shell=True`.
4. **Validação por cue** (`verify`): cada tradução precisa manter `{\an8}`, `♪`, `>>` e as
   tags HTML (balanceadas). Só as cues faltantes ou inválidas são reenviadas. Se a
   resposta volta igual ao original (idioma errado), há um único reenvio. Se um grupo não
   converge, ele é subdividido. Em último caso, a cue fica no original e entra no
   relatório.
5. **Cache** (`.cache/`): por lote, com chave que inclui textos, contexto, idiomas,
   modelo, prompt, schema, glossário e `--context`. Reexecutar retoma de onde parou.
6. **Saída**: linhas acima de `--max-cpl` são rebalanceadas em 2 (`layout`; o cache guarda
   o texto cru). UTF-8 (com BOM), EOL do original. O arquivo final é relido e conferido
   (nº de cues, numeração e timings) antes de ser gravado.

O relatório lista as cues que falharam e traz avisos de CPL (>42 chars/linha), CPS
(>21 chars/s, só quando a tradução fica bem pior que o original) e cues que voltaram iguais
ao original. Se mais de 30% voltarem iguais, aparece um alerta (o arquivo provavelmente já
está no idioma de destino).

## Estrutura

```
srt_translate/      o pacote (cli, config, setup_cmd, config_cmd, srtio, chunker, prompt,
                    cache, pipeline, verify, layout, extract, resync)
  engines/            adapters de motor (claude, codex, opencode, generic) + contrato comum
  prompts/system.txt  regras do tradutor (entram no hash do cache)
  i18n.py             mensagens da interface (en, pt-BR, es, fr, de, hi, ar, zh-CN)
skills/             Agent Skill portátil (srt-translate/SKILL.md)
.claude-plugin/     manifesto do plugin e do marketplace do Claude Code
AGENTS.md           instruções para Codex/OpenCode/outros harnesses que leem AGENTS.md
scripts/            extract_srt.py (atalho para `srt-translate extract`)
prompts/            glossary.example.tsv
tests/              testes offline (fake_claude.py / fake_generic.py no lugar dos motores)
docs/               plano e histórico de decisões (PLAN.v2.md, seção 14: desvios e resultados)
```

## Testes

```powershell
python -m pytest            # offline, usa fake_claude.py / fake_generic.py
python -m pytest -m live    # 1 chamada real ao motor configurado
```

`SRT_REAL_FILE=caminho.srt` ativa o teste de round-trip com um arquivo real.

## Licença

[MIT](LICENSE)
