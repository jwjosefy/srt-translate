# srt-translate

**English** · [Português (Brasil)](README.pt-BR.md) · [Español](README.es.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [हिन्दी](README.hi.md) · [العربية](README.ar.md) · [简体中文](README.zh-CN.md)

Translate any `.srt` into any language, using an agent harness as the translation
engine: [Claude Code](https://claude.com/claude-code) (default), Codex, OpenCode, or any
command (`--engine generic`). Python does the orchestration: batching, parallel calls,
validation, caching, and reassembly from the **original file**, so cue numbering and
timestamps stay identical by construction.

- Keeps tags (`<i>`, `<font>`, `{\an8}`), `♪` and `>>`; validates every cue and resends only
  the ones that failed.
- Detects encoding (UTF-8/cp1252/latin-1), BOM and line endings; with nothing translated, the
  output is byte-for-byte identical to the input.
- Per-batch cache: interrupt and rerun to resume where it stopped, without paying again.
- Long lines are rebalanced into two (42 characters per line by default).
- Glossary and context (synopsis, characters, tone) keep names consistent across a series.
- Also extracts subtitles embedded in `.mkv`/`.mp4` and fixes out-of-sync timing.

Tested on Windows 11 with Python 3.12 on ~75k cues (17 movies and 2 complete series).

> The CLI's messages and the `.report.txt` follow `ui_language` (`en`, `pt-BR`, `es`,
> `fr`, `de`, `hi`, `ar`, `zh-CN`; default `pt-BR`).

## Requirements

- Python 3.11+
- An agent harness installed and logged in: [Claude Code](https://claude.com/claude-code)
  (`claude`, the default), [Codex](https://github.com/openai/codex) (`codex`),
  [OpenCode](https://opencode.ai) (`opencode`), or any command via
  `--engine generic --engine-cmd "..."`.
  On Windows, prefer native installs when the prompt goes through argv (Claude): the npm
  `.cmd` shim limits the command line to 8191 characters. Engines that read the prompt
  from stdin (Codex, OpenCode, generic) accept the shim.
- Optional: [FFmpeg](https://ffmpeg.org/) (`ffmpeg` and `ffprobe` on PATH) to extract
  embedded subtitles.

## Install

```bash
pip install git+https://github.com/jwjosefy/srt-translate
srt-translate --version
```

For development:

```bash
git clone https://github.com/jwjosefy/srt-translate
cd srt-translate
python -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"     # Windows: .\.venv\Scripts\python
```

## Setup and configuration

Run the wizard once to choose the engine, model and languages:

```bash
srt-translate setup
# non-interactive (agents, scripts):
srt-translate setup --engine codex --model gpt-5.4 --target pt-BR --ui pt-BR --yes
```

Values are stored in a TOML file (`%APPDATA%\srt-translate\config.toml` on Windows,
`~/.config/srt-translate/config.toml` elsewhere) and used on every run until overridden:

```bash
srt-translate config show --origins   # effective values and where each came from
srt-translate config set target_language es
srt-translate config get engine
```

Precedence: flag > env (`SRT_TRANSLATE_*`) > project `.srt-translate.toml` > user config >
default. `--target`, `--engine`, `--model`, `--jobs`, `--ui-language`, `--glossary` and
`--context` override for a single run; `--no-config` ignores both files.

## Use it from an agent (skill/plugin)

The skill teaches the agent the whole workflow: finding the right source subtitle (next
to the video, in `Subs/`, or embedded), estimating cost, building a glossary and context
for series, checking the report, and fixing timing. Language preferences are kept in
`srt-translate`'s own config, so the same memory works across harnesses.

Claude Code (plugin):

```
/plugin install srt-translate --marketplace jwjosefy/srt-translate
```

Any harness that reads `AGENTS.md` (Codex, OpenCode, ...) picks up the repo's
`AGENTS.md`; for others that read `SKILL.md`, copy `skills/srt-translate` into their
skills directory. Then just ask, e.g. "subtitle the movie in D:\Movies\X in Spanish".
The CLI must be installed (see above).

## Usage

```bash
srt-translate "MOVIE.en.srt" --target pt-BR
# -> MOVIE.pt-BR.srt  +  MOVIE.pt-BR.srt.report.txt
```

Examples:

```bash
# show the batches without calling the engine
srt-translate MOVIE.srt --target es --dry-run

# another engine for one run
srt-translate MOVIE.srt --target pt-BR --engine codex
srt-translate MOVIE.srt --target pt-BR --engine generic --engine-cmd "ollama run qwen3"

# with context and glossary
srt-translate MOVIE.srt --target pt-BR --context synopsis.md --glossary terms.tsv

# source other than English, explicit output
srt-translate EP01.srt --source pt-BR --target en -o EP01.en.srt
```

Main options (`--help` lists all):

| Option | Default | |
|---|---|---|
| `--target` | config | code (`pt-BR`, `es`, `ja`...) or a free-form language name |
| `--source` | `en` | source language |
| `--engine` | config (`claude`) | `claude`, `codex`, `opencode`, `generic` |
| `--engine-cmd` | engine name | executable or command (required for `generic`) |
| `--model` | config or engine default | pinned ID, for reproducible results and cache |
| `--jobs` | config or 3 | parallel calls; backs off automatically on rate limits |
| `--batch-chars` / `--batch-max-cues` | 8000 / 150 | batch size |
| `--context-cues` | 4 | neighboring cues sent as read-only context |
| `--context FILE` | config | synopsis, characters, tone |
| `--glossary FILE.tsv` | config | `source<TAB>target` (see `prompts/glossary.example.tsv`) |
| `--max-budget-usd` | | nominal cost ceiling (only when the engine reports cost) |
| `--strict` | | don't write the output if any cue failed |
| `--max-cpl` / `--no-wrap` | 42 | longer lines are rebalanced into two (except `- A / - B` dialogue) |
| `--no-out-bom` | | UTF-8 output without BOM (default is with BOM) |
| `--ui-language` | config (`pt-BR`) | messages/report/help language: `en`, `pt-BR`, `es`, `fr`, `de`, `hi`, `ar`, `zh-CN` |
| `--config` / `--no-config` | | use another config file / ignore config files |
| `--no-cache` / `--clear-cache` / `--cache-dir` | | |

Exit codes: `0` ok · `1` some cue kept the original text (see the report) ·
`2` usage/input error · `3` fatal error (auth, invalid model, persistent rate limit) ·
`130` interrupted.

### Cost and time

With Haiku, a ~1,500-cue movie takes 1-3 minutes and costs ~US$0.03-0.10 (nominal cost
reported by `claude`; on a subscription, the practical limit is the rate limit). Cost is
only shown when the engine reports it: Claude does, Codex/OpenCode/generic currently do
not, so `--max-budget-usd` is a no-op there (the tool warns).

## Embedded subtitles

`srt-translate extract` pulls a text subtitle track (SubRip, ASS, mov_text, WebVTT) out of an
`.mkv`/`.mp4` (requires FFmpeg):

```bash
srt-translate extract MOVIE.mkv --list          # list the tracks
srt-translate extract MOVIE.mkv                 # English -> MOVIE.en.srt
srt-translate extract MOVIE.mkv --lang fre      # another language
srt-translate extract MOVIE.mkv --stream 3      # a specific track
```

Among several tracks in the language, it prefers one that is neither *forced* nor *SDH*.
When no track carries those flags (common), it takes the first one, usually the regular
track; check with `--list`. When converting ASS, the `<font>` tags ffmpeg adds are removed
(`--keep-style` keeps them).

## Out-of-sync subtitles

`srt-translate resync` fixes timing with a linear map (shift and/or speed; the classic case is
a subtitle made for 23.976 fps played over a 25 fps video):

```bash
# from another subtitle in the same language that is already in sync (shared lines are anchors)
srt-translate resync MOVIE.en.srt --reference Subs/English.srt

# from times measured in a player: time in the .srt = time in the video
# (one point shifts; two or more also fix the speed)
srt-translate resync MOVIE.en.srt --point 00:00:24,800=00:00:41,900 --point 00:51:01,961=00:53:28,000

# apply the same fix to the translation and overwrite both (keeps .bak)
srt-translate resync MOVIE.en.srt --reference Subs/English.srt --apply-to MOVIE.pt-BR.srt --in-place
```

Without `--in-place`, output goes to `<name>.resync.srt`. `--dry-run` only prints the fix, and
`--offset` / `--fps 23.976:25` apply manual values. If the median anchor error is above 0.3 s,
the difference isn't linear (cuts or extra scenes) and the command warns you.

## Series and batches

For a series, write a glossary and a context file once and use them for every episode:

```tsv
# glossary.tsv: source<TAB>target; a single column means "keep as is"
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

- Name the output `<video name>.<lang>.srt`, e.g. `.pt-BR.srt` (the default when the input sits
  next to the video).
- Jellyfin treats `pt-br` and `por` as different languages. If a library auto-downloads `por`
  subtitles (Open Subtitles plugin), it will keep fetching a `.por.srt` (often European
  Portuguese) next to your `.pt-BR.srt`. Remove `Portuguese` from the library's download
  languages.

## How it works

1. **Parse** (`srtio`): detects encoding (utf-8/cp1252/latin-1), BOM and EOL, and keeps the
   raw lines. Serializing without changes reproduces the file byte for byte.
2. **Batches** (`chunker`): cues without any letter (`♪ ♪`) pass through. The budget is
   measured on the **serialized** JSON size. Each batch carries neighboring cues as context.
3. **Call** (`engines/`): each adapter invokes its harness headlessly. Claude:
   `claude -p --tools "" --safe-mode --no-session-persistence --system-prompt <rules>
   --output-format json --json-schema <schema> <prompt>` (prompt via argv, 30,000-char
   limit checked beforehand; larger batches are split). Codex (`codex exec`), OpenCode
   (`opencode run`) and generic commands get the prompt via stdin and may use the
   harness's own schema support. Runs in a temporary cwd and never uses `shell=True`.
4. **Per-cue validation** (`verify`): each translation must keep `{\an8}`, `♪`, `>>` and
   balanced HTML tags. Only missing or invalid cues are resent. If a response comes back
   identical to the original (wrong language), it is resent once. Groups that don't
   converge are split. As a last resort the cue keeps its original text and is listed in
   the report.
5. **Cache** (`.cache/`): per batch, keyed on texts, context, languages, model, prompt,
   schema, glossary and `--context`. Rerunning resumes where it stopped.
6. **Output**: lines longer than `--max-cpl` are rebalanced into two (`layout`; the cache
   keeps the raw text). UTF-8 (with BOM), original EOL. The final file is re-read and checked
   (cue count, numbering and timings) before it is written.

The report lists failed cues and warns about CPL (>42 chars/line), CPS (>21 chars/s, only
when the translation is clearly worse than the original) and cues that came back unchanged.
If more than 30% came back unchanged, it shows an alert (the file is probably already in the
target language).

## Layout

```
srt_translate/      the package (cli, config, setup_cmd, config_cmd, srtio, chunker, prompt,
                    cache, pipeline, verify, layout, extract, resync)
  engines/            engine adapters (claude, codex, opencode, generic) + shared contract
  prompts/system.txt  translator rules (part of the cache key)
  i18n.py             UI messages (en, pt-BR, es, fr, de, hi, ar, zh-CN)
skills/             portable Agent Skill (srt-translate/SKILL.md)
.claude-plugin/     Claude Code plugin and marketplace manifests
AGENTS.md           instructions for Codex/OpenCode/other AGENTS.md harnesses
scripts/            extract_srt.py (shortcut for `srt-translate extract`)
prompts/            glossary.example.tsv
tests/              offline tests (fake_claude.py / fake_generic.py stand in for engines)
docs/               design plan and decision log, in Portuguese (PLAN.v2.md, section 14)
```

## Tests

```bash
python -m pytest            # offline, uses fake_claude.py / fake_generic.py
python -m pytest -m live    # one real call to the configured engine
```

`SRT_REAL_FILE=path.srt` enables the round-trip test on a real file.

## License

[MIT](LICENSE)
