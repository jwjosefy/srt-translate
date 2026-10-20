# srt-translate

[English](README.md) · **Português (Brasil)**

Traduz qualquer `.srt` para qualquer idioma usando o [Claude Code](https://claude.com/claude-code)
em modo headless (`claude -p`) como motor de tradução. O Python orquestra tudo: divide em lotes,
paraleliza, valida, faz cache e remonta a partir do **arquivo original**. Numeração e
timestamps ficam idênticos por construção.

- Preserva tags (`<i>`, `<font>`, `{\an8}`), `♪` e `>>`; valida cada fala e reenvia só o que falhou.
- Encoding (UTF-8/cp1252/latin-1), BOM e quebras de linha detectados; sem tradução, a saída é
  byte a byte igual à entrada.
- Cache por lote: interromper e rodar de novo continua de onde parou, sem pagar outra vez.
- Linhas longas são rebalanceadas em 2 (padrão de 42 caracteres por linha).
- Glossário e contexto (sinopse, personagens, tom) para manter nomes consistentes numa série.

Testado no Windows 11 com Python 3.12, em ~75 mil falas (17 filmes e 2 séries completas).

## Requisitos

- Python 3.10+
- [Claude Code](https://claude.com/claude-code) instalado e autenticado (`claude` no PATH).
  No Windows, use a instalação nativa (`claude.exe`); o shim `.cmd` do npm é recusado porque
  limita a linha de comando a 8191 caracteres.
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

## Uso com o Claude Code (plugin)

O repositório também é um plugin do Claude Code com uma skill que ensina o agente a usar a
ferramenta: achar a legenda certa (ao lado do vídeo, em `Subs/` ou embutida), estimar o custo,
montar glossário e contexto para séries, conferir o relatório e corrigir sincronia. Na primeira
vez, ela pergunta em que idioma você prefere conversar e para qual idioma traduzir, e guarda as
respostas na memória.

```
/plugin install srt-translate --marketplace jwjosefy/srt-translate
```

Depois é só pedir, por exemplo: "legenda o filme em D:\Filmes\X em pt-BR". A skill
(`skills/srt-translate/SKILL.md`) segue o formato aberto de Agent Skills; em outras ferramentas
que leem `SKILL.md`, copie a pasta `skills/srt-translate` para o diretório de skills delas.
O CLI precisa estar instalado (seção acima).

## Uso

```powershell
srt-translate "FILME.en.srt" --target pt-BR
# -> FILME.pt-BR.srt  +  FILME.pt-BR.srt.report.txt
```

Exemplos:

```powershell
# ver os lotes sem chamar o claude
srt-translate FILME.srt --target es --dry-run

# com contexto e glossário
srt-translate FILME.srt --target pt-BR --context sinopse.md --glossary termos.tsv

# origem diferente de inglês, saída explícita
srt-translate EP01.srt --source pt-BR --target en -o EP01.en.srt
```

Principais opções (`--help` mostra todas):

| Opção | Default | |
|---|---|---|
| `--target` | (obrigatória) | código (`pt-BR`, `es`, `ja`...) ou nome livre |
| `--source` | `en` | idioma de origem |
| `--model` | `claude-haiku-5-5` | ID fixo, para resultado e cache reprodutíveis |
| `--jobs` | 3 | chamadas paralelas; cai sozinho em rate limit |
| `--batch-chars` / `--batch-max-cues` | 8000 / 150 | tamanho do lote |
| `--context-cues` | 4 | falas vizinhas enviadas como contexto (só leitura) |
| `--context ARQ` | | sinopse, personagens, tom |
| `--glossary ARQ.tsv` | | `origem<TAB>destino` (ver `prompts/glossary.example.tsv`) |
| `--max-budget-usd` | | teto de custo nominal |
| `--strict` | | não grava a saída se alguma cue falhar |
| `--max-cpl` / `--no-wrap` | 42 | linhas acima disso são rebalanceadas em 2 (exceto diálogos `- A / - B`) |
| `--no-out-bom` | | saída UTF-8 sem BOM (o default é com BOM) |
| `--no-cache` / `--clear-cache` / `--cache-dir` | | |

Códigos de saída: `0` ok · `1` alguma cue ficou no original (ver relatório) ·
`2` erro de uso/entrada · `3` erro fatal (auth, modelo inválido, rate limit persistente) ·
`130` interrompido.

### Custo e tempo

Com o Haiku, um filme de ~1.500 falas leva 1–3 minutos e custa ~US$ 0,03–0,10 (valor nominal
informado pelo `claude`; com assinatura, o limite prático é o rate limit).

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
3. **Chamada** (`claude`): `claude -p --tools "" --safe-mode --no-session-persistence
   --system-prompt <regras> --output-format json --json-schema <schema> <prompt>`.
   O prompt vai por argv (limite de 30.000 chars, verificado antes; se passar, o lote é
   dividido). Roda num cwd temporário e nunca usa `shell=True`.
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
srt_translate/      o pacote (cli, srtio, chunker, prompt, claude, cache, pipeline, verify, layout,
                    extract, resync)
  prompts/system.txt  regras do tradutor (entram no hash do cache)
scripts/            extract_srt.py (atalho para `srt-translate extract`)
skills/             skill do Claude Code (srt-translate/SKILL.md)
.claude-plugin/     manifesto do plugin e do marketplace
prompts/            glossary.example.tsv
tests/              testes offline (usam tests/fake_claude.py no lugar do claude)
docs/               plano e histórico de decisões (PLAN.v2.md, seção 14: desvios e resultados)
```

## Testes

```powershell
python -m pytest            # offline, usa tests/fake_claude.py
python -m pytest -m live    # 1 chamada real ao claude
```

`SRT_REAL_FILE=caminho.srt` ativa o teste de round-trip com um arquivo real.

## Licença

[MIT](LICENSE)
