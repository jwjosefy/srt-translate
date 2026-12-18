# srt-translate

[English](README.md) · [Português (Brasil)](README.pt-BR.md) · [Español](README.es.md) · **Français** · [Deutsch](README.de.md) · [हिन्दी](README.hi.md) · [العربية](README.ar.md) · [简体中文](README.zh-CN.md)

Traduisez n'importe quel `.srt` dans n'importe quelle langue en utilisant un harness
d'agent comme moteur de traduction : [Claude Code](https://claude.com/claude-code) (par
défaut), Codex, OpenCode ou n'importe quelle commande (`--engine generic`). Python fait
l'orchestration : découpage en lots, appels parallèles, validation, cache et remontage à
partir du **fichier original**, donc la numérotation et les timings restent identiques par
construction.

- Conserve les balises (`<i>`, `<font>`, `{\an8}`), `♪` et `>>` ; valide chaque cue et ne
  renvoie que celles qui ont échoué.
- Détecte l'encodage (UTF-8/cp1252/latin-1), le BOM et les fins de ligne ; sans rien
  traduit, la sortie est identique octet pour octet à l'entrée.
- Cache par lot : interrompez et relancez pour reprendre où ça s'est arrêté, sans repayer.
- Les lignes longues sont rééquilibrées en deux (42 caractères par ligne par défaut).
- Glossaire et contexte (synopsis, personnages, ton) gardent les noms cohérents sur une
  série.
- Extrait aussi les sous-titres embarqués dans `.mkv`/`.mp4` et corrige les timings
  désynchronisés.

Testé sur Windows 11 avec Python 3.12 sur ~75k cues (17 films et 2 séries complètes).

> Les messages de la CLI, le `--help` et le `.report.txt` suivent `ui_language` (`en`,
> `pt-BR`, `es`, `fr`, `de`, `hi`, `ar`, `zh-CN` ; par défaut `pt-BR`).

## Prérequis

- Python 3.11+
- Un harness d'agent installé et connecté : [Claude Code](https://claude.com/claude-code)
  (`claude`, par défaut), [Codex](https://github.com/openai/codex) (`codex`),
  [OpenCode](https://opencode.ai) (`opencode`), ou n'importe quelle commande via
  `--engine generic --engine-cmd "..."`.
  Sous Windows, préférez les installations natives quand le prompt passe par argv
  (Claude) : le shim `.cmd` de npm limite la ligne de commande à 8191 caractères. Les
  moteurs qui lisent le prompt sur stdin (Codex, OpenCode, generic) acceptent le shim.
- Optionnel : [FFmpeg](https://ffmpeg.org/) (`ffmpeg` et `ffprobe` dans le PATH) pour
  extraire les sous-titres embarqués.

## Installation

```bash
pip install git+https://github.com/jwjosefy/srt-translate
srt-translate --version
```

Pour le développement :

```bash
git clone https://github.com/jwjosefy/srt-translate
cd srt-translate
python -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"     # Windows: .\.venv\Scripts\python
```

## Configuration

Lancez l'assistant une fois pour choisir le moteur, le modèle et les langues :

```bash
srt-translate setup
# non interactif (agents, scripts) :
srt-translate setup --engine codex --model gpt-5.4 --target pt-BR --ui pt-BR --yes
```

Les valeurs sont stockées dans un TOML (`%APPDATA%\srt-translate\config.toml` sous Windows,
`~/.config/srt-translate/config.toml` ailleurs) et utilisées à chaque exécution jusqu'à
surcharge :

```bash
srt-translate config show --origins   # valeurs effectives et leur origine
srt-translate config set target_language es
srt-translate config get engine
```

Précédence : flag > env (`SRT_TRANSLATE_*`) > `.srt-translate.toml` du projet > config
utilisateur > défaut. `--target`, `--engine`, `--model`, `--jobs`, `--ui-language`,
`--glossary` et `--context` surchargent une seule exécution ; `--no-config` ignore les deux
fichiers.

## L'utiliser depuis un agent (skill/plugin)

La skill enseigne à l'agent tout le flux : trouver le bon sous-titre source (à côté de la
vidéo, dans `Subs/` ou embarqué), estimer le coût, construire glossaire et contexte pour
une série, vérifier le rapport et corriger la synchronisation. Les préférences de langue
sont dans la config de `srt-translate` lui-même, donc la même mémoire marche entre
harnesses.

Claude Code (plugin) :

```
/plugin install srt-translate --marketplace jwjosefy/srt-translate
```

Tout harness qui lit `AGENTS.md` (Codex, OpenCode, ...) récupère l'`AGENTS.md` du dépôt ;
pour ceux qui lisent `SKILL.md`, copiez `skills/srt-translate` dans leur répertoire de
skills. Demandez ensuite, par exemple : « sous-titre le film dans D:\Movies\X en français ».
Le CLI doit être installé (voir plus haut).

## Utilisation

```bash
srt-translate "MOVIE.en.srt" --target pt-BR
# -> MOVIE.pt-BR.srt  +  MOVIE.pt-BR.srt.report.txt
```

Exemples :

```bash
# afficher les lots sans appeler le moteur
srt-translate MOVIE.srt --target es --dry-run

# un autre moteur pour une exécution
srt-translate MOVIE.srt --target pt-BR --engine codex
srt-translate MOVIE.srt --target pt-BR --engine generic --engine-cmd "ollama run qwen3"

# avec contexte et glossaire
srt-translate MOVIE.srt --target pt-BR --context synopsis.md --glossary terms.tsv

# source autre que l'anglais, sortie explicite
srt-translate EP01.srt --source pt-BR --target en -o EP01.en.srt
```

Options principales (`--help` les affiche toutes) :

| Option | Défaut | |
|---|---|---|
| `--target` | config | code (`pt-BR`, `es`, `ja`...) ou nom libre |
| `--source` | `en` | langue source |
| `--engine` | config (`claude`) | `claude`, `codex`, `opencode`, `generic` |
| `--engine-cmd` | nom du moteur | exécutable ou commande (obligatoire pour `generic`) |
| `--model` | config ou défaut du moteur | ID fixe, pour des résultats et un cache reproductibles |
| `--jobs` | config ou 3 | appels parallèles ; se réduit seul sur rate limit |
| `--batch-chars` / `--batch-max-cues` | 8000 / 150 | taille du lot |
| `--context-cues` | 4 | cues voisines envoyées comme contexte en lecture seule |
| `--context FILE` | config | synopsis, personnages, ton |
| `--glossary FILE.tsv` | config | `source<TAB>cible` (voir `prompts/glossary.example.tsv`) |
| `--max-budget-usd` | | plafond de coût nominal (seulement si le moteur rapporte le coût) |
| `--strict` | | n'écrit pas la sortie si une cue a échoué |
| `--max-cpl` / `--no-wrap` | 42 | les lignes trop longues sont rééquilibrées en deux (sauf dialogue `- A / - B`) |
| `--no-out-bom` | | sortie UTF-8 sans BOM (par défaut avec BOM) |
| `--ui-language` | config (`pt-BR`) | langue des messages/rapport/help : `en`, `pt-BR`, `es`, `fr`, `de`, `hi`, `ar`, `zh-CN` |
| `--config` / `--no-config` | | utiliser un autre fichier / ignorer les fichiers de config |
| `--no-cache` / `--clear-cache` / `--cache-dir` | | |

Codes de sortie : `0` ok · `1` une cue a gardé le texte original (voir le rapport) ·
`2` erreur d'usage/entrée · `3` erreur fatale (auth, modèle invalide, rate limit persistant) ·
`130` interrompu.

### Coût et durée

Avec Haiku, un film de ~1 500 cues prend 1-3 minutes et coûte ~US$0,03-0,10 (coût nominal
rapporté par `claude` ; avec un abonnement, la limite pratique est le rate limit). Le coût
n'est affiché que si le moteur le rapporte : Claude oui, Codex/OpenCode/generic non
aujourd'hui, donc `--max-budget-usd` n'a aucun effet là-bas (l'outil prévient).

## Sous-titres embarqués

`srt-translate extract` extrait une piste de sous-titres texte (SubRip, ASS, mov_text,
WebVTT) d'un `.mkv`/`.mp4` (nécessite FFmpeg) :

```bash
srt-translate extract MOVIE.mkv --list          # liste les pistes
srt-translate extract MOVIE.mkv                 # anglais -> MOVIE.en.srt
srt-translate extract MOVIE.mkv --lang fre      # une autre langue
srt-translate extract MOVIE.mkv --stream 3      # une piste précise
```

Parmi plusieurs pistes de la langue, il préfère une piste ni *forced* ni *SDH*. Quand
aucune ne porte ces marques (fréquent), il prend la première, en général la piste normale ;
vérifiez avec `--list`. Lors de la conversion ASS, les balises `<font>` ajoutées par ffmpeg
sont retirées (`--keep-style` les garde).

## Sous-titres désynchronisés

`srt-translate resync` corrige les temps avec une transformation linéaire (décalage et/ou
vitesse ; le cas classique est un sous-titre fait pour 23,976 fps lu sur une vidéo à 25 fps) :

```bash
# depuis un autre sous-titre déjà synchronisé dans la même langue (les répliques identiques servent d'ancres)
srt-translate resync MOVIE.en.srt --reference Subs/English.srt

# depuis des temps mesurés dans le lecteur : temps dans le .srt = temps dans la vidéo
# (un point décale ; deux points ou plus corrigent aussi la vitesse)
srt-translate resync MOVIE.en.srt --point 00:00:24,800=00:00:41,900 --point 00:51:01,961=00:53:28,000

# applique la même correction à la traduction et écrase les deux (garde .bak)
srt-translate resync MOVIE.en.srt --reference Subs/English.srt --apply-to MOVIE.pt-BR.srt --in-place
```

Sans `--in-place`, la sortie va dans `<nom>.resync.srt`. `--dry-run` affiche seulement la
correction, et `--offset` / `--fps 23.976:25` appliquent des valeurs manuelles. Si l'erreur
médiane des ancres dépasse 0,3 s, la différence n'est pas linéaire (coupes ou scènes en
plus) et la commande vous prévient.

## Séries et lots

Pour une série, écrivez un glossaire et un contexte une fois et réutilisez-les à chaque épisode :

```tsv
# glossary.tsv: source<TAB>cible; une seule colonne = "garder tel quel"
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

- Nommez la sortie `<nom de la vidéo>.<lang>.srt`, p. ex. `.pt-BR.srt` (le défaut quand
  l'entrée est à côté de la vidéo).
- Jellyfin traite `pt-br` et `por` comme des langues différentes. Si une bibliothèque
  télécharge automatiquement des sous-titres `por` (plugin Open Subtitles), elle continuera
  à récupérer un `.por.srt` (souvent du portugais européen) à côté de votre `.pt-BR.srt`.
  Retirez `Portuguese` des langues de téléchargement de la bibliothèque.

## Comment ça marche

1. **Parse** (`srtio`) : détecte l'encodage (utf-8/cp1252/latin-1), le BOM et l'EOL, et
   garde les lignes brutes. Sérialiser sans changement reproduit le fichier octet pour octet.
2. **Lots** (`chunker`) : les cues sans aucune lettre (`♪ ♪`) passent telles quelles. Le
   budget est mesuré sur la taille **sérialisée** du JSON. Chaque lot emporte les cues
   voisines comme contexte.
3. **Appel** (`engines/`) : chaque adapter invoque son harness en mode headless. Claude :
   `claude -p --tools "" --safe-mode --no-session-persistence --system-prompt <règles>
   --output-format json --json-schema <schema> <prompt>` (prompt par argv, limite de 30 000
   caractères vérifiée avant ; les lots plus gros sont divisés). Codex (`codex exec`),
   OpenCode (`opencode run`) et les commandes génériques reçoivent le prompt sur stdin et
   peuvent utiliser le support de schema du harness. Tourne dans un cwd temporaire et
   n'utilise jamais `shell=True`.
4. **Validation par cue** (`verify`) : chaque traduction doit conserver `{\an8}`, `♪`, `>>`
   et des balises HTML équilibrées. Seules les cues manquantes ou invalides sont renvoyées.
   Si une réponse revient identique à l'original (mauvaise langue), elle est renvoyée une
   fois. Les groupes qui ne convergent pas sont divisés. En dernier recours, la cue garde
   son texte original et est listée dans le rapport.
5. **Cache** (`.cache/`) : par lot, avec une clé basée sur textes, contexte, langues,
   modèle, prompt, schema, glossaire et `--context`. Relancer reprend où ça s'est arrêté.
6. **Sortie** : les lignes plus longues que `--max-cpl` sont rééquilibrées en deux
   (`layout` ; le cache garde le texte brut). UTF-8 (avec BOM), EOL d'origine. Le fichier
   final est relu et vérifié (nombre de cues, numérotation et timings) avant d'être écrit.

Le rapport liste les cues échouées et prévient sur CPL (>42 caractères/ligne), CPS (>21
caractères/s, seulement quand la traduction est nettement pire que l'original) et les cues
revenues inchangées. Si plus de 30 % reviennent inchangées, une alerte s'affiche (le
fichier est probablement déjà dans la langue cible).

## Arborescence

```
srt_translate/      le paquet (cli, config, setup_cmd, config_cmd, srtio, chunker, prompt,
                    cache, pipeline, verify, layout, extract, resync)
  engines/            adapters de moteur (claude, codex, opencode, generic) + contrat commun
  prompts/system.txt  règles du traducteur (entrent dans la clé du cache)
  i18n.py             messages de l'interface (en, pt-BR, es, fr, de, hi, ar, zh-CN)
skills/             Agent Skill portable (srt-translate/SKILL.md)
.claude-plugin/     manifestes du plugin et du marketplace Claude Code
AGENTS.md           instructions pour Codex/OpenCode/autres harnesses qui lisent AGENTS.md
scripts/            extract_srt.py (raccourci pour `srt-translate extract`)
prompts/            glossary.example.tsv
tests/              tests hors ligne (fake_claude.py / fake_generic.py remplacent les moteurs)
docs/               plan et journal de décisions, en portugais (PLAN.v2.md, section 14)
```

## Tests

```bash
python -m pytest            # hors ligne, utilise fake_claude.py / fake_generic.py
python -m pytest -m live    # un appel réel au moteur configuré
```

`SRT_REAL_FILE=path.srt` active le test aller-retour sur un vrai fichier.

## Licence

[MIT](LICENSE)
