# srt-translate

**English** · [Português (Brasil)](README.pt-BR.md)

Translate any `.srt` into any language, using [Claude Code](https://claude.com/claude-code)
in headless mode (`claude -p`) as the translation engine. Python does the orchestration:
batching, parallel calls, validation, caching, and reassembly from the **original file**,
so cue numbering and timestamps stay identical by construction.

- Keeps tags (`<i>`, `<font>`, `{\an8}`), `♪` and `>>`; validates every cue and resends only
  the ones that failed.
- Detects encoding (UTF-8/cp1252/latin-1), BOM and line endings; with nothing translated, the
  output is byte-for-byte identical to the input.
- Per-batch cache: interrupt and rerun to resume where it stopped, without paying again.
- Long lines are rebalanced into two (42 characters per line by default).
- Glossary and context (synopsis, characters, tone) keep names consistent across a series.
- Also extracts subtitles embedded in `.mkv`/`.mp4` and fixes out-of-sync timing.

Tested on Windows 11 with Python 3.12 on ~75k cues (17 movies and 2 complete series).

> The CLI's messages and the `.report.txt` are currently in Portuguese.

## Requirements

- Python 3.10+
- [Claude Code](https://claude.com/claude-code) installed and logged in (`claude` on PATH).
  On Windows, use the native install (`claude.exe`); the npm `.cmd` shim is rejected because
  it limits the command line to 8191 characters.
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

## Use it from Claude Code (plugin)

This repository is also a Claude Code plugin. Its skill teaches the agent the whole workflow:
finding the right source subtitle (next to the video, in `Subs/`, or embedded), estimating
cost, building a glossary and context for series, checking the report, and fixing timing.
On first use it asks which language you want to talk in and which language to translate
into, and saves your answers to memory.

```
/plugin install srt-translate --marketplace jwjosefy/srt-translate
```

Then just ask, e.g. "subtitle the movie in D:\Movies\X in Spanish". The skill
(`skills/srt-translate/SKILL.md`) follows the open Agent Skills format: for other harnesses
that read `SKILL.md`, copy `skills/srt-translate` into their skills directory. The CLI must
be installed (see above).

## Usage

```bash
srt-translate "MOVIE.en.srt" --target pt-BR
# -> MOVIE.pt-BR.srt  +  MOVIE.pt-BR.srt.report.txt
```

Examples:

```bash
# show the batches without calling claude
srt-translate MOVIE.srt --target es --dry-run

# with context and glossary
srt-translate MOVIE.srt --target pt-BR --context synopsis.md --glossary terms.tsv

# source other than English, explicit output
srt-translate EP01.srt --source pt-BR --target en -o EP01.en.srt
```

Main options (`--help` lists all):

| Option | Default | |
|---|---|---|
| `--target` | (required) | code (`pt-BR`, `es`, `ja`...) or a free-form language name |
| `--source` | `en` | source language |
| `--model` | `claude-haiku-5-5` | pinned ID, for reproducible results and cache |
| `--jobs` | 3 | parallel calls; backs off automatically on rate limits |
| `--batch-chars` / `--batch-max-cues` | 8000 / 150 | batch size |
| `--context-cues` | 4 | neighboring cues sent as read-only context |
| `--context FILE` | | synopsis, characters, tone |
| `--glossary FILE.tsv` | | `source<TAB>target` (see `prompts/glossary.example.tsv`) |
| `--max-budget-usd` | | nominal cost ceiling |
| `--strict` | | don't write the output if any cue failed |
| `--max-cpl` / `--no-wrap` | 42 | longer lines are rebalanced into two (except `- A / - B` dialogue) |
| `--no-out-bom` | | UTF-8 output without BOM (default is with BOM) |
| `--no-cache` / `--clear-cache` / `--cache-dir` | | |

Exit codes: `0` ok · `1` some cue kept the original text (see the report) ·
`2` usage/input error · `3` fatal error (auth, invalid model, persistent rate limit) ·
`130` interrupted.

### Cost and time

With Haiku, a ~1,500-cue movie takes 1-3 minutes and costs ~US$0.03-0.10 (nominal cost
reported by `claude`; on a subscription, the practical limit is the rate limit).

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
3. **Call** (`claude`): `claude -p --tools "" --safe-mode --no-session-persistence
   --system-prompt <rules> --output-format json --json-schema <schema> <prompt>`.
   The prompt goes through argv (30,000-char limit, checked beforehand; larger batches are
   split). Runs in a temporary cwd and never uses `shell=True`.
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
srt_translate/      the package (cli, srtio, chunker, prompt, claude, cache, pipeline, verify,
                    layout, extract, resync)
  prompts/system.txt  translator rules (part of the cache key)
skills/             Claude Code skill (srt-translate/SKILL.md)
.claude-plugin/     plugin and marketplace manifests
scripts/            extract_srt.py (shortcut for `srt-translate extract`)
prompts/            glossary.example.tsv
tests/              offline tests (tests/fake_claude.py stands in for claude)
docs/               design plan and decision log, in Portuguese (PLAN.v2.md, section 14)
```

## Tests

```bash
python -m pytest            # offline, uses tests/fake_claude.py
python -m pytest -m live    # one real call to claude
```

`SRT_REAL_FILE=path.srt` enables the round-trip test on a real file.

## License

[MIT](LICENSE)
