# srt-translate

[English](README.md) · [Português (Brasil)](README.pt-BR.md) · [Español](README.es.md) · [Français](README.fr.md) · **Deutsch** · [हिन्दी](README.hi.md) · [العربية](README.ar.md) · [简体中文](README.zh-CN.md)

Übersetze jede `.srt` in jede Sprache – mit einem Agenten-Harness als Übersetzungsmotor:
[Claude Code](https://claude.com/claude-code) (Standard), Codex, OpenCode oder ein
beliebiger Befehl (`--engine generic`). Python übernimmt die Orchestrierung: Stapel,
parallele Aufrufe, Validierung, Cache und Zusammensetzen aus der **Originaldatei**, sodass
Cue-Nummerierung und Timings konstruktionsbedingt identisch bleiben.

- Behält Tags (`<i>`, `<font>`, `{\an8}`), `♪` und `>>`; validiert jede Cue und sendet nur
  fehlgeschlagene erneut.
- Erkennt Kodierung (UTF-8/cp1252/latin-1), BOM und Zeilenenden; ohne Übersetzung ist die
  Ausgabe Byte für Byte identisch zur Eingabe.
- Cache pro Stapel: unterbrechen und erneut starten setzt fort, ohne erneut zu zahlen.
- Lange Zeilen werden auf zwei umgebrochen (standardmäßig 42 Zeichen pro Zeile).
- Glossar und Kontext (Synopse, Figuren, Ton) halten Namen über eine Serie hinweg konsistent.
- Extrahiert außerdem eingebettete Untertitel aus `.mkv`/`.mp4` und korrigiert
  asynchrones Timing.

Getestet unter Windows 11 mit Python 3.12 bei ~75k Cues (17 Filme und 2 komplette Serien).

> Die CLI-Meldungen, `--help` und die `.report.txt` folgen `ui_language` (`en`, `pt-BR`,
> `es`, `fr`, `de`, `hi`, `ar`, `zh-CN`; Standard `pt-BR`).

## Voraussetzungen

- Python 3.11+
- Ein installierter und angemeldeter Agenten-Harness: [Claude Code](https://claude.com/claude-code)
  (`claude`, der Standard), [Codex](https://github.com/openai/codex) (`codex`),
  [OpenCode](https://opencode.ai) (`opencode`) oder ein beliebiger Befehl über
  `--engine generic --engine-cmd "..."`.
  Unter Windows bevorzuge native Installationen, wenn der Prompt über argv geht (Claude):
  der npm-`.cmd`-Shim begrenzt die Kommandozeile auf 8191 Zeichen. Motoren, die den Prompt
  über stdin lesen (Codex, OpenCode, generic), akzeptieren den Shim.
- Optional: [FFmpeg](https://ffmpeg.org/) (`ffmpeg` und `ffprobe` im PATH), um eingebettete
  Untertitel zu extrahieren.

## Installation

```bash
pip install git+https://github.com/jwjosefy/srt-translate
srt-translate --version
```

Für die Entwicklung:

```bash
git clone https://github.com/jwjosefy/srt-translate
cd srt-translate
python -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"     # Windows: .\.venv\Scripts\python
```

## Setup und Konfiguration

Einmal den Assistenten ausführen, um Motor, Modell und Sprachen zu wählen:

```bash
srt-translate setup
# nicht interaktiv (Agenten, Skripte):
srt-translate setup --engine codex --model gpt-5.4 --target pt-BR --ui pt-BR --yes
```

Die Werte liegen in einer TOML-Datei (`%APPDATA%\srt-translate\config.toml` unter Windows,
`~/.config/srt-translate/config.toml` anderswo) und gelten bei jedem Lauf, bis sie
überschrieben werden:

```bash
srt-translate config show --origins   # effektive Werte und ihre Herkunft
srt-translate config set target_language es
srt-translate config get engine
```

Priorität: Flag > Env (`SRT_TRANSLATE_*`) > Projekt-`.srt-translate.toml` > Benutzer-Config >
Standard. `--target`, `--engine`, `--model`, `--jobs`, `--ui-language`, `--glossary` und
`--context` überschreiben nur den einen Lauf; `--no-config` ignoriert beide Dateien.

## Aus einem Agenten nutzen (Skill/Plugin)

Die Skill zeigt dem Agenten den ganzen Ablauf: den richtigen Quell-Untertitel finden (neben
dem Video, in `Subs/` oder eingebettet), Kosten schätzen, Glossar und Kontext für Serien
bauen, den Bericht prüfen und Timing korrigieren. Sprachpräferenzen liegen in der Config von
`srt-translate` selbst, also funktioniert dieselbe Erinnerung über Harnesses hinweg.

Claude Code (Plugin):

```
/plugin install srt-translate --marketplace jwjosefy/srt-translate
```

Jeder Harness, der `AGENTS.md` liest (Codex, OpenCode, ...), nimmt die `AGENTS.md` des
Repos; für andere, die `SKILL.md` lesen, kopiere `skills/srt-translate` in ihr
Skills-Verzeichnis. Dann einfach fragen, z. B. „untertitele den Film in D:\Movies\X auf
Spanisch". Das CLI muss installiert sein (siehe oben).

## Nutzung

```bash
srt-translate "MOVIE.en.srt" --target pt-BR
# -> MOVIE.pt-BR.srt  +  MOVIE.pt-BR.srt.report.txt
```

Beispiele:

```bash
# Stapel anzeigen, ohne den Motor zu rufen
srt-translate MOVIE.srt --target es --dry-run

# ein anderer Motor für einen Lauf
srt-translate MOVIE.srt --target pt-BR --engine codex
srt-translate MOVIE.srt --target pt-BR --engine generic --engine-cmd "ollama run qwen3"

# mit Kontext und Glossar
srt-translate MOVIE.srt --target pt-BR --context synopsis.md --glossary terms.tsv

# andere Ausgangssprache, explizite Ausgabe
srt-translate EP01.srt --source pt-BR --target en -o EP01.en.srt
```

Wichtigste Optionen (`--help` zeigt alle):

| Option | Standard | |
|---|---|---|
| `--target` | Config | Code (`pt-BR`, `es`, `ja`...) oder freier Name |
| `--source` | `en` | Ausgangssprache |
| `--engine` | Config (`claude`) | `claude`, `codex`, `opencode`, `generic` |
| `--engine-cmd` | Motor-Name | Programm oder Befehl (nötig für `generic`) |
| `--model` | Config oder Motor-Standard | fester ID für reproduzierbare Ergebnisse und Cache |
| `--jobs` | Config oder 3 | parallele Aufrufe; drosselt sich bei Rate Limits selbst |
| `--batch-chars` / `--batch-max-cues` | 8000 / 150 | Stapelgröße |
| `--context-cues` | 4 | benachbarte Cues als Nur-Lese-Kontext |
| `--context FILE` | Config | Synopse, Figuren, Ton |
| `--glossary FILE.tsv` | Config | `Quelle<TAB>Ziel` (siehe `prompts/glossary.example.tsv`) |
| `--max-budget-usd` | | nominales Kostenlimit (nur wenn der Motor Kosten meldet) |
| `--strict` | | schreibt die Ausgabe nicht, wenn eine Cue fehlschlug |
| `--max-cpl` / `--no-wrap` | 42 | zu lange Zeilen werden auf zwei umgebrochen (außer `- A / - B`-Dialog) |
| `--no-out-bom` | | UTF-8-Ausgabe ohne BOM (Standard mit BOM) |
| `--ui-language` | Config (`pt-BR`) | Sprache von Meldungen/Bericht/Help: `en`, `pt-BR`, `es`, `fr`, `de`, `hi`, `ar`, `zh-CN` |
| `--config` / `--no-config` | | andere Config-Datei nutzen / Config-Dateien ignorieren |
| `--no-cache` / `--clear-cache` / `--cache-dir` | | |

Exit-Codes: `0` ok · `1` eine Cue behielt den Originaltext (siehe Bericht) ·
`2` Nutzungs-/Eingabefehler · `3` fataler Fehler (Auth, ungültiges Modell, anhaltendes Rate
Limit) · `130` unterbrochen.

### Kosten und Zeit

Mit Haiku braucht ein Film mit ~1.500 Cues 1-3 Minuten und kostet ~US$0,03-0,10 (nominale
Kosten laut `claude`; mit Abo ist das Rate Limit die praktische Grenze). Kosten werden nur
angezeigt, wenn der Motor sie meldet: Claude ja, Codex/OpenCode/generic derzeit nicht,
daher ist `--max-budget-usd` dort wirkungslos (das Tool warnt).

## Eingebettete Untertitel

`srt-translate extract` holt eine Text-Untertitelspur (SubRip, ASS, mov_text, WebVTT) aus
einer `.mkv`/`.mp4` (benötigt FFmpeg):

```bash
srt-translate extract MOVIE.mkv --list          # Spuren auflisten
srt-translate extract MOVIE.mkv                 # Englisch -> MOVIE.en.srt
srt-translate extract MOVIE.mkv --lang fre      # andere Sprache
srt-translate extract MOVIE.mkv --stream 3      # eine bestimmte Spur
```

Bei mehreren Spuren der Sprache bevorzugt es eine, die weder *forced* noch *SDH* ist. Wenn
keine Spur diese Flags trägt (häufig), nimmt es die erste, meist die normale; mit `--list`
prüfen. Bei der ASS-Konvertierung werden die von ffmpeg hinzugefügten `<font>`-Tags entfernt
(`--keep-style` behält sie).

## Asynchrones Timing

`srt-translate resync` korrigiert das Timing mit einer linearen Abbildung (Verschiebung
und/oder Geschwindigkeit; der Klassiker ist ein Untertitel für 23,976 fps, abgespielt auf
einem 25-fps-Video):

```bash
# aus einem bereits synchronen Untertitel derselben Sprache (gleiche Zeilen sind Anker)
srt-translate resync MOVIE.en.srt --reference Subs/English.srt

# aus im Player gemessenen Zeiten: Zeit in der .srt = Zeit im Video
# (ein Punkt verschiebt; zwei oder mehr korrigieren auch die Geschwindigkeit)
srt-translate resync MOVIE.en.srt --point 00:00:24,800=00:00:41,900 --point 00:51:01,961=00:53:28,000

# dieselbe Korrektur auf die Übersetzung anwenden und beide überschreiben (behält .bak)
srt-translate resync MOVIE.en.srt --reference Subs/English.srt --apply-to MOVIE.pt-BR.srt --in-place
```

Ohne `--in-place` geht die Ausgabe nach `<name>.resync.srt`. `--dry-run` zeigt nur die
Korrektur, und `--offset` / `--fps 23.976:25` setzen manuelle Werte. Liegt der mediane
Ankerfehler über 0,3 s, ist die Differenz nicht linear (Schnitte oder zusätzliche Szenen)
und der Befehl warnt.

## Serien und Stapel

Für eine Serie Glossar und Kontext einmal schreiben und für jede Folge nutzen:

```tsv
# glossary.tsv: Quelle<TAB>Ziel; eine Spalte = "so lassen"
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

- Benenne die Ausgabe `<Videoname>.<lang>.srt`, z. B. `.pt-BR.srt` (der Standard, wenn die
  Eingabe neben dem Video liegt).
- Jellyfin behandelt `pt-br` und `por` als verschiedene Sprachen. Lädt eine Bibliothek
  `por`-Untertitel automatisch herunter (Open-Subtitles-Plugin), holt sie weiterhin eine
  `.por.srt` (oft europäisches Portugiesisch) neben deine `.pt-BR.srt`. Entferne
  `Portuguese` aus den Download-Sprachen der Bibliothek.

## Wie es funktioniert

1. **Parse** (`srtio`): erkennt Kodierung (utf-8/cp1252/latin-1), BOM und EOL und behält die
   Rohzeilen. Serialisieren ohne Änderungen reproduziert die Datei Byte für Byte.
2. **Stapel** (`chunker`): Cues ohne Buchstaben (`♪ ♪`) gehen direkt durch. Das Budget wird
   an der **serialisierten** JSON-Größe gemessen. Jeder Stapel trägt benachbarte Cues als
   Kontext.
3. **Aufruf** (`engines/`): jeder Adapter ruft seinen Harness headless auf. Claude:
   `claude -p --tools "" --safe-mode --no-session-persistence --system-prompt <Regeln>
   --output-format json --json-schema <Schema> <Prompt>` (Prompt über argv, 30.000-Zeichen-
   Limit vorher geprüft; größere Stapel werden geteilt). Codex (`codex exec`), OpenCode
   (`opencode run`) und generische Befehle bekommen den Prompt über stdin und können die
   Schema-Unterstützung des Harness nutzen. Läuft in einem temporären cwd und nie mit
   `shell=True`.
4. **Validierung pro Cue** (`verify`): jede Übersetzung muss `{\an8}`, `♪`, `>>` und
   ausbalancierte HTML-Tags behalten. Nur fehlende oder ungültige Cues werden erneut
   gesendet. Kommt eine Antwort identisch zum Original zurück (falsche Sprache), wird sie
   einmal erneut gesendet. Nicht konvergierende Gruppen werden geteilt. Als letzte Option
   behält die Cue ihren Originaltext und erscheint im Bericht.
5. **Cache** (`.cache/`): pro Stapel, Schlüssel aus Texten, Kontext, Sprachen, Modell,
   Prompt, Schema, Glossar und `--context`. Ein erneuter Lauf setzt fort.
6. **Ausgabe**: Zeilen über `--max-cpl` werden auf zwei umgebrochen (`layout`; der Cache
   behält den Rohtext). UTF-8 (mit BOM), EOL des Originals. Die fertige Datei wird erneut
   gelesen und geprüft (Cue-Anzahl, Nummerierung, Timings), bevor sie geschrieben wird.

Der Bericht listet fehlgeschlagene Cues und warnt bei CPL (>42 Zeichen/Zeile), CPS
(>21 Zeichen/s, nur wenn die Übersetzung deutlich schlechter als das Original ist) und
Cues, die unverändert zurückkamen. Kommen über 30 % unverändert zurück, erscheint ein
Hinweis (die Datei ist wahrscheinlich schon in der Zielsprache).

## Aufbau

```
srt_translate/      das Paket (cli, config, setup_cmd, config_cmd, srtio, chunker, prompt,
                    cache, pipeline, verify, layout, extract, resync)
  engines/            Motor-Adapter (claude, codex, opencode, generic) + gemeinsamer Vertrag
  prompts/system.txt  Übersetzerregeln (Teil des Cache-Schlüssels)
  i18n.py             UI-Meldungen (en, pt-BR, es, fr, de, hi, ar, zh-CN)
skills/             portabler Agent Skill (srt-translate/SKILL.md)
.claude-plugin/     Plugin- und Marketplace-Manifeste für Claude Code
AGENTS.md           Anweisungen für Codex/OpenCode/andere AGENTS.md-Harnesses
scripts/            extract_srt.py (Abkürzung für `srt-translate extract`)
prompts/            glossary.example.tsv
tests/              Offline-Tests (fake_claude.py / fake_generic.py ersetzen die Motoren)
docs/               Entwurfsplan und Entscheidungslog, auf Portugiesisch (PLAN.v2.md, Abschnitt 14)
```

## Tests

```bash
python -m pytest            # offline, nutzt fake_claude.py / fake_generic.py
python -m pytest -m live    # ein echter Aufruf des konfigurierten Motors
```

`SRT_REAL_FILE=path.srt` aktiviert den Roundtrip-Test mit einer echten Datei.

## Lizenz

[MIT](LICENSE)
