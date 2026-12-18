# srt-translate

[English](README.md) · [Português (Brasil)](README.pt-BR.md) · **Español** · [Français](README.fr.md) · [Deutsch](README.de.md) · [हिन्दी](README.hi.md) · [العربية](README.ar.md) · [简体中文](README.zh-CN.md)

Traduce cualquier `.srt` a cualquier idioma usando un harness de agente como motor de
traducción: [Claude Code](https://claude.com/claude-code) (por defecto), Codex, OpenCode o
cualquier comando (`--engine generic`). Python hace la orquestación: lotes, llamadas en
paralelo, validación, caché y remontaje desde el **archivo original**, así la numeración y
los tiempos quedan idénticos por construcción.

- Conserva etiquetas (`<i>`, `<font>`, `{\an8}`), `♪` y `>>`; valida cada cue y reenvía solo
  las que fallaron.
- Detecta codificación (UTF-8/cp1252/latin-1), BOM y fin de línea; sin nada traducido, la
  salida es idéntica byte a byte a la entrada.
- Caché por lote: interrumpe y relanza para continuar donde se quedó, sin pagar otra vez.
- Las líneas largas se reequilibran en dos (42 caracteres por línea por defecto).
- Glosario y contexto (sinopsis, personajes, tono) mantienen los nombres consistentes en
  una serie.
- También extrae subtítulos incrustados en `.mkv`/`.mp4` y corrige tiempos desincronizados.

Probado en Windows 11 con Python 3.12 en ~75k cues (17 películas y 2 series completas).

> Los mensajes de la CLI, el `--help` y el `.report.txt` siguen `ui_language` (`en`,
> `pt-BR`, `es`, `fr`, `de`, `hi`, `ar`, `zh-CN`; por defecto `pt-BR`).

## Requisitos

- Python 3.11+
- Un harness de agente instalado y con sesión iniciada:
  [Claude Code](https://claude.com/claude-code) (`claude`, el de por defecto),
  [Codex](https://github.com/openai/codex) (`codex`), [OpenCode](https://opencode.ai)
  (`opencode`), o cualquier comando vía `--engine generic --engine-cmd "..."`.
  En Windows, prefiere instalaciones nativas cuando el prompt va por argv (Claude): el shim
  `.cmd` de npm limita la línea de comandos a 8191 caracteres. Los motores que leen el
  prompt por stdin (Codex, OpenCode, generic) aceptan el shim.
- Opcional: [FFmpeg](https://ffmpeg.org/) (`ffmpeg` y `ffprobe` en PATH) para extraer
  subtítulos incrustados.

## Instalación

```bash
pip install git+https://github.com/jwjosefy/srt-translate
srt-translate --version
```

Para desarrollo:

```bash
git clone https://github.com/jwjosefy/srt-translate
cd srt-translate
python -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"     # Windows: .\.venv\Scripts\python
```

## Setup y configuración

Ejecuta el asistente una vez para elegir motor, modelo e idiomas:

```bash
srt-translate setup
# no interactivo (agentes, scripts):
srt-translate setup --engine codex --model gpt-5.4 --target pt-BR --ui pt-BR --yes
```

Los valores se guardan en un TOML (`%APPDATA%\srt-translate\config.toml` en Windows,
`~/.config/srt-translate/config.toml` en el resto) y se usan en cada ejecución hasta que se
sobrescriban:

```bash
srt-translate config show --origins   # valores efectivos y de dónde vino cada uno
srt-translate config set target_language es
srt-translate config get engine
```

Precedencia: flag > env (`SRT_TRANSLATE_*`) > `.srt-translate.toml` del proyecto > config del
usuario > predeterminado. `--target`, `--engine`, `--model`, `--jobs`, `--ui-language`,
`--glossary` y `--context` sobrescriben solo esa ejecución; `--no-config` ignora ambos
archivos.

## Úsalo desde un agente (skill/plugin)

La skill enseña al agente el flujo completo: encontrar el subtítulo fuente correcto (junto
al video, en `Subs/` o incrustado), estimar el costo, armar glosario y contexto para series,
revisar el informe y corregir la sincronía. Las preferencias de idioma se guardan en la
config del propio `srt-translate`, así la misma memoria funciona entre harnesses.

Claude Code (plugin):

```
/plugin install srt-translate --marketplace jwjosefy/srt-translate
```

Cualquier harness que lea `AGENTS.md` (Codex, OpenCode, ...) toma el `AGENTS.md` del repo;
para los que leen `SKILL.md`, copia `skills/srt-translate` a su directorio de skills. Luego
solo pide, por ejemplo: "subtitula la película de D:\Movies\X al español". El CLI debe estar
instalado (ver arriba).

## Uso

```bash
srt-translate "MOVIE.en.srt" --target pt-BR
# -> MOVIE.pt-BR.srt  +  MOVIE.pt-BR.srt.report.txt
```

Ejemplos:

```bash
# ver los lotes sin llamar al motor
srt-translate MOVIE.srt --target es --dry-run

# otro motor solo para esta ejecución
srt-translate MOVIE.srt --target pt-BR --engine codex
srt-translate MOVIE.srt --target pt-BR --engine generic --engine-cmd "ollama run qwen3"

# con contexto y glosario
srt-translate MOVIE.srt --target pt-BR --context sinopsis.md --glossary terms.tsv

# origen distinto de inglés, salida explícita
srt-translate EP01.srt --source pt-BR --target en -o EP01.en.srt
```

Opciones principales (`--help` las muestra todas):

| Opción | Default | |
|---|---|---|
| `--target` | config | código (`pt-BR`, `es`, `ja`...) o nombre libre |
| `--source` | `en` | idioma de origen |
| `--engine` | config (`claude`) | `claude`, `codex`, `opencode`, `generic` |
| `--engine-cmd` | nombre del motor | ejecutable o comando (obligatorio para `generic`) |
| `--model` | config o predeterminado del motor | ID fijo, para resultados y caché reproducibles |
| `--jobs` | config o 3 | llamadas en paralelo; baja solo ante rate limits |
| `--batch-chars` / `--batch-max-cues` | 8000 / 150 | tamaño del lote |
| `--context-cues` | 4 | cues vecinas enviadas como contexto de solo lectura |
| `--context FILE` | config | sinopsis, personajes, tono |
| `--glossary FILE.tsv` | config | `origen<TAB>destino` (ver `prompts/glossary.example.tsv`) |
| `--max-budget-usd` | | techo de costo nominal (solo si el motor informa costo) |
| `--strict` | | no escribe la salida si alguna cue falló |
| `--max-cpl` / `--no-wrap` | 42 | las líneas largas se reequilibran en dos (excepto diálogo `- A / - B`) |
| `--no-out-bom` | | salida UTF-8 sin BOM (por defecto con BOM) |
| `--ui-language` | config (`pt-BR`) | idioma de mensajes/informe/help: `en`, `pt-BR`, `es`, `fr`, `de`, `hi`, `ar`, `zh-CN` |
| `--config` / `--no-config` | | usar otro archivo / ignorar los archivos de config |
| `--no-cache` / `--clear-cache` / `--cache-dir` | | |

Códigos de salida: `0` ok · `1` alguna cue quedó en el original (ver el informe) ·
`2` error de uso/entrada · `3` error fatal (auth, modelo inválido, rate limit persistente) ·
`130` interrumpido.

### Costo y tiempo

Con Haiku, una película de ~1.500 cues tarda 1-3 minutos y cuesta ~US$0,03-0,10 (costo
nominal informado por `claude`; con suscripción, el límite práctico es el rate limit). El
costo solo se muestra cuando el motor lo informa: Claude sí; Codex/OpenCode/generic hoy no,
así que `--max-budget-usd` no tiene efecto ahí (la herramienta avisa).

## Subtítulos incrustados

`srt-translate extract` saca una pista de subtítulos de texto (SubRip, ASS, mov_text,
WebVTT) de un `.mkv`/`.mp4` (requiere FFmpeg):

```bash
srt-translate extract MOVIE.mkv --list          # lista las pistas
srt-translate extract MOVIE.mkv                 # inglés -> MOVIE.en.srt
srt-translate extract MOVIE.mkv --lang fre      # otro idioma
srt-translate extract MOVIE.mkv --stream 3      # una pista concreta
```

Entre varias pistas del idioma, prefiere una que no sea *forced* ni *SDH*. Cuando ninguna
lleva esas marcas (lo común), toma la primera, normalmente la normal; compruébalo con
`--list`. Al convertir ASS, se quitan las etiquetas `<font>` que agrega ffmpeg
(`--keep-style` las mantiene).

## Subtítulos desincronizados

`srt-translate resync` corrige los tiempos con un mapeo lineal (desplazamiento y/o
velocidad; el caso clásico es un subtítulo hecho para 23,976 fps reproducido sobre video de
25 fps):

```bash
# desde otro subtítulo del mismo idioma ya sincronizado (las líneas iguales son anclas)
srt-translate resync MOVIE.en.srt --reference Subs/English.srt

# desde tiempos medidos en el reproductor: tiempo en el .srt = tiempo en el video
# (un punto desplaza; dos o más también corrigen la velocidad)
srt-translate resync MOVIE.en.srt --point 00:00:24,800=00:00:41,900 --point 00:51:01,961=00:53:28,000

# aplica la misma corrección a la traducción y sobrescribe ambos (guarda .bak)
srt-translate resync MOVIE.en.srt --reference Subs/English.srt --apply-to MOVIE.pt-BR.srt --in-place
```

Sin `--in-place`, la salida va a `<nombre>.resync.srt`. `--dry-run` solo imprime la
corrección, y `--offset` / `--fps 23.976:25` aplican valores manuales. Si el error mediano de
las anclas supera 0,3 s, la diferencia no es lineal (cortes o escenas extra) y el comando
avisa.

## Series y lotes

Para una serie, escribe un glosario y un contexto una vez y úsalos en cada episodio:

```tsv
# glossary.tsv: origen<TAB>destino; una sola columna = "dejar como está"
host	anfitrión
Man in Black	Hombre de Negro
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

- Nombra la salida `<nombre del video>.<lang>.srt`, p. ej. `.pt-BR.srt` (es lo
  predeterminado cuando la entrada está junto al video).
- Jellyfin trata `pt-br` y `por` como idiomas distintos. Si una biblioteca descarga
  subtítulos `por` automáticamente (plugin Open Subtitles), seguirá bajando un `.por.srt`
  (a menudo portugués europeo) junto a tu `.pt-BR.srt`. Quita `Portuguese` de los idiomas de
  descarga de la biblioteca.

## Cómo funciona

1. **Parse** (`srtio`): detecta codificación (utf-8/cp1252/latin-1), BOM y EOL, y guarda las
   líneas crudas. Serializar sin cambios reproduce el archivo byte a byte.
2. **Lotes** (`chunker`): las cues sin ninguna letra (`♪ ♪`) pasan directo. El presupuesto se
   mide sobre el tamaño **serializado** del JSON. Cada lote lleva las cues vecinas como
   contexto.
3. **Llamada** (`engines/`): cada adapter invoca su harness en modo headless. Claude:
   `claude -p --tools "" --safe-mode --no-session-persistence --system-prompt <reglas>
   --output-format json --json-schema <schema> <prompt>` (prompt por argv, límite de 30.000
   caracteres verificado antes; los lotes más grandes se dividen). Codex (`codex exec`),
   OpenCode (`opencode run`) y los comandos genéricos reciben el prompt por stdin y pueden
   usar el soporte de schema del harness. Corre en un cwd temporal y nunca usa `shell=True`.
4. **Validación por cue** (`verify`): cada traducción debe conservar `{\an8}`, `♪`, `>>` y
   las etiquetas HTML balanceadas. Solo se reenvían las cues faltantes o inválidas. Si una
   respuesta vuelve idéntica al original (idioma equivocado), se reenvía una vez. Los grupos
   que no convergen se dividen. Como último recurso, la cue conserva el texto original y se
   lista en el informe.
5. **Caché** (`.cache/`): por lote, con clave basada en textos, contexto, idiomas, modelo,
   prompt, schema, glosario y `--context`. Relanzar retoma donde se quedó.
6. **Salida**: las líneas más largas que `--max-cpl` se reequilibran en dos (`layout`; la
   caché guarda el texto crudo). UTF-8 (con BOM), EOL original. El archivo final se relee y
   se comprueba (nº de cues, numeración y tiempos) antes de escribirse.

El informe lista las cues fallidas y avisa sobre CPL (>42 caracteres/línea), CPS (>21
caracteres/s, solo cuando la traducción es claramente peor que el original) y cues que
volvieron iguales al original. Si más del 30% volvió igual, muestra una alerta (el archivo
probablemente ya está en el idioma de destino).

## Estructura

```
srt_translate/      el paquete (cli, config, setup_cmd, config_cmd, srtio, chunker, prompt,
                    cache, pipeline, verify, layout, extract, resync)
  engines/            adapters de motor (claude, codex, opencode, generic) + contrato común
  prompts/system.txt  reglas del traductor (entran en la clave de caché)
  i18n.py             mensajes de la interfaz (en, pt-BR, es, fr, de, hi, ar, zh-CN)
skills/             Agent Skill portátil (srt-translate/SKILL.md)
.claude-plugin/     manifiestos del plugin y marketplace de Claude Code
AGENTS.md           instrucciones para Codex/OpenCode/otros harnesses que leen AGENTS.md
scripts/            extract_srt.py (atajo para `srt-translate extract`)
prompts/            glossary.example.tsv
tests/              tests offline (fake_claude.py / fake_generic.py hacen de motores)
docs/               plan y registro de decisiones, en portugués (PLAN.v2.md, sección 14)
```

## Tests

```bash
python -m pytest            # offline, usa fake_claude.py / fake_generic.py
python -m pytest -m live    # una llamada real al motor configurado
```

`SRT_REAL_FILE=path.srt` activa el test de ida y vuelta sobre un archivo real.

## Licencia

[MIT](LICENSE)
