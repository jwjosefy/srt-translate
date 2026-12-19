# srt-translate

[English](README.md) · [Português (Brasil)](README.pt-BR.md) · [Español](README.es.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [हिन्दी](README.hi.md) · [العربية](README.ar.md) · **简体中文**

把任意 `.srt`、`.ass`/`.ssa` 或 `.vtt` 翻译成任意语言，用代理 harness 作为翻译引擎：
[Claude Code](https://claude.com/claude-code)（默认）、Codex、OpenCode，或任意命令
（`--engine generic`）。Python 负责编排：分批、并行调用、校验、缓存，并从**原始文件**
重新组装，因此 cue 编号和时间戳天然保持不变。

- 保留标签（`<i>`、`<font>`、`{\an8}`）、`♪` 和 `>>`；逐条校验，只重发失败的 cue。
- 识别编码（UTF-8/cp1252/latin-1）、BOM 和换行符；没有翻译时，输出与输入逐字节相同。
- 按批缓存：中断后重跑会从断点继续，不重复付费。
- 过长的行会重排为两行（默认每行 42 个字符）。
- 术语表和上下文（梗概、人物、语气）让剧集中的名字保持一致。
- 还能提取 `.mkv`/`.mp4` 中的内嵌字幕，并修正错位的时间轴。

在 Windows 11、Python 3.12 上测试过约 75k 条 cue（17 部电影和 2 部完整剧集）。

> CLI 消息、`--help` 和 `.report.txt` 跟随 `ui_language`（`en`、`pt-BR`、`es`、`fr`、
> `de`、`hi`、`ar`、`zh-CN`；默认 `pt-BR`）。

## 环境要求

- Python 3.11+
- 已安装并登录的代理 harness：[Claude Code](https://claude.com/claude-code)
  （`claude`，默认）、[Codex](https://github.com/openai/codex)（`codex`）、
  [OpenCode](https://opencode.ai)（`opencode`），或通过
  `--engine generic --engine-cmd "..."` 使用任意命令。
  在 Windows 上，当 prompt 走 argv（Claude）时优先用原生安装：npm 的 `.cmd` shim 会把
  命令行限制在 8191 个字符。从 stdin 读取 prompt 的引擎（Codex、OpenCode、generic）
  可以接受该 shim。
- 可选：[FFmpeg](https://ffmpeg.org/)（PATH 中有 `ffmpeg` 和 `ffprobe`），用于提取内嵌字幕。

## 安装

```bash
pip install git+https://github.com/jwjosefy/srt-translate
srt-translate --version
```

开发环境：

```bash
git clone https://github.com/jwjosefy/srt-translate
cd srt-translate
python -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"     # Windows: .\.venv\Scripts\python
```

## 设置与配置

运行一次向导来选择引擎、模型和语言：

```bash
srt-translate setup
# 非交互（代理、脚本）：
srt-translate setup --engine codex --model gpt-5.4 --target pt-BR --ui pt-BR --yes
```

值保存在 TOML 文件中（Windows：`%APPDATA%\srt-translate\config.toml`；其他系统：
`~/.config/srt-translate/config.toml`），每次运行都会使用，直到被覆盖：

```bash
srt-translate config show --origins   # 生效值和每个值的来源
srt-translate config set target_language es
srt-translate config get engine
```

优先级：flag > env（`SRT_TRANSLATE_*`）> 项目 `.srt-translate.toml` > 用户配置 > 默认。
`--target`、`--engine`、`--model`、`--jobs`、`--ui-language`、`--glossary` 和
`--context` 只覆盖当次运行；`--no-config` 忽略两个文件。

## 在代理中使用（skill/plugin）

skill 教会代理整个流程：找到正确的源字幕（视频旁边、`Subs/` 里或内嵌）、估算费用、
为剧集编写术语表和上下文、检查报告、修正时间轴。语言偏好保存在 `srt-translate`
自己的配置里，所以同一份记忆可跨 harness 通用。

Claude Code（plugin）：

```
/plugin install srt-translate --marketplace jwjosefy/srt-translate
```

任何读取 `AGENTS.md` 的 harness（Codex、OpenCode 等）会拿到仓库里的 `AGENTS.md`；
读取 `SKILL.md` 的，把 `skills/srt-translate` 复制到它们的 skills 目录。然后直接说，
例如："把 D:\Movies\X 的电影翻译成西班牙语字幕"。CLI 必须已安装（见上）。

## 用法

```bash
srt-translate "MOVIE.en.srt" --target pt-BR
# -> MOVIE.pt-BR.srt  +  MOVIE.pt-BR.srt.report.txt
```

示例：

```bash
# 不调用引擎，只看批次
srt-translate MOVIE.srt --target es --dry-run

# 本次运行换一个引擎
srt-translate MOVIE.srt --target pt-BR --engine codex
srt-translate MOVIE.srt --target pt-BR --engine generic --engine-cmd "ollama run qwen3"

# 带上下文和术语表
srt-translate MOVIE.srt --target pt-BR --context synopsis.md --glossary terms.tsv

# 源语言不是英语，显式指定输出
srt-translate EP01.srt --source pt-BR --target en -o EP01.en.srt
```

主要选项（`--help` 列出全部）：

| 选项 | 默认 | |
|---|---|---|
| `--target` | 配置 | 代码（`pt-BR`、`es`、`ja`...）或自由名称 |
| `--source` | `en` | 源语言 |
| `--engine` | 配置（`claude`） | `claude`、`codex`、`opencode`、`generic` |
| `--engine-cmd` | 引擎名 | 可执行文件或命令（`generic` 必填） |
| `--model` | 配置或引擎默认 | 固定 ID，保证结果和缓存可复现 |
| `--jobs` | 配置或 3 | 并行调用数；遇到 rate limit 会自动降 |
| `--batch-chars` / `--batch-max-cues` | 8000 / 150 | 批次大小 |
| `--context-cues` | 4 | 作为只读上下文发送的相邻 cues |
| `--context FILE` | 配置 | 梗概、人物、语气 |
| `--glossary FILE.tsv` | 配置 | `源<TAB>目标`（见 `prompts/glossary.example.tsv`） |
| `--auto-glossary` | | 用一次额外的引擎调用从字幕中提取术语表 |
| `--max-budget-usd` | | 名义费用上限（仅当引擎报告费用时） |
| `--strict` | | 有 cue 失败时不写出文件 |
| `--max-cpl` / `--no-wrap` | 42 | 过长的行重排为两行（`- A / - B` 对话除外） |
| `--split-long` / `--split-min-duration` | 关闭 / 0.7 | 拆分过长的 cue（CPS/CPL）并重新分配时间（opt-in） |
| `--no-out-bom` | | UTF-8 输出不带 BOM（默认带 BOM） |
| `--ui-language` | 配置（`pt-BR`） | 消息/报告/help 语言：`en`、`pt-BR`、`es`、`fr`、`de`、`hi`、`ar`、`zh-CN` |
| `--config` / `--no-config` | | 使用另一个配置文件 / 忽略配置文件 |
| `--no-cache` / `--clear-cache` / `--cache-dir` | | |

退出码：`0` 正常 · `1` 有 cue 保留原文（见报告）· `2` 用法/输入错误 ·
`3` 致命错误（认证、无效模型、持续 rate limit）· `130` 被中断。

### 费用与耗时

用 Haiku 时，约 1,500 条 cue 的电影需要 1-3 分钟，费用约 US$0.03-0.10（`claude`
报告的名义费用；订阅用户的实际上限是 rate limit）。只有引擎报告费用时才显示：
Claude 会报告；Codex/OpenCode/generic 目前不会，所以那里 `--max-budget-usd` 无效
（工具会警告）。

## 内嵌字幕

`srt-translate extract` 从 `.mkv`/`.mp4` 中提取文本字幕轨道（SubRip、ASS、mov_text、
WebVTT）（需要 FFmpeg）：

```bash
srt-translate extract MOVIE.mkv --list          # 列出轨道
srt-translate extract MOVIE.mkv                 # 英语 -> MOVIE.en.srt
srt-translate extract MOVIE.mkv --lang fre      # 其他语言
srt-translate extract MOVIE.mkv --stream 3      # 指定轨道
```

同一语言有多条轨道时，优先选既非 *forced* 也非 *SDH* 的。如果都没有这些标记
（很常见），就取第一条，通常是普通轨道；用 `--list` 确认。转换 ASS 时，ffmpeg 添加的
`<font>` 标签会被去掉（`--keep-style` 会保留）。

## 字幕不同步

`srt-translate resync` 用线性映射修正时间轴（平移和/或变速；经典情况是为 23.976 fps
制作的字幕在 25 fps 视频上播放）：

```bash
# 用另一条已同步的同语言字幕（相同台词作为锚点）
srt-translate resync MOVIE.en.srt --reference Subs/English.srt

# 用在播放器里测量的时间：.srt 中的时间 = 视频中的时间
# （一个点只平移；两个或更多点也能修正速度）
srt-translate resync MOVIE.en.srt --point 00:00:24,800=00:00:41,900 --point 00:51:01,961=00:53:28,000

# 把同样的修正应用到译文并覆盖两者（保留 .bak）
srt-translate resync MOVIE.en.srt --reference Subs/English.srt --apply-to MOVIE.pt-BR.srt --in-place
```

不带 `--in-place` 时输出到 `<名称>.resync.srt`。`--dry-run` 只打印修正，
`--offset` / `--fps 23.976:25` 应用手动值。如果锚点误差中位数超过 0.3 秒，
说明差值不是线性的（有剪辑或多出的场景），命令会警告。

## 剧集与批量

对剧集，写一次术语表和上下文文件，每集复用：

```tsv
# glossary.tsv: 源<TAB>目标; 只有一列 = "保持原样"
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

- 输出命名为 `<视频名>.<lang>.srt`，例如 `.pt-BR.srt`（输入在视频旁边时这是默认值）。

## 工作原理

1. **解析**（`srtio`）：识别编码（utf-8/cp1252/latin-1）、BOM 和 EOL，保留原始行。
   不做修改地序列化会逐字节还原文件。
2. **分批**（`chunker`）：没有任何字母的 cue（`♪ ♪`）直接通过。预算按**序列化后的**
   JSON 大小计算。每批携带相邻 cue 作为上下文。
3. **调用**（`engines/`）：每个 adapter 以 headless 方式调用自己的 harness。Claude：
   `claude -p --tools "" --safe-mode --no-session-persistence --system-prompt <规则>
   --output-format json --json-schema <schema> <prompt>`（prompt 走 argv，事先检查
   30,000 字符上限；更大的批次会拆分）。Codex（`codex exec`）、OpenCode
   （`opencode run`）和 generic 命令通过 stdin 接收 prompt，并可使用 harness 自身的
   schema 支持。在临时 cwd 中运行，从不使用 `shell=True`。
4. **逐 cue 校验**（`verify`）：每条译文必须保留 `{\an8}`、`♪`、`>>` 和配对的 HTML
   标签。只重发缺失或无效的 cue。如果响应与原文完全相同（语言错误），重发一次。
   无法收敛的组会拆分。最后手段是保留原文并在报告中列出。
5. **缓存**（`.cache/`）：按批，键包含文本、上下文、语言、模型、prompt、schema、
   术语表和 `--context`。重跑从断点继续。
6. **输出**：超过 `--max-cpl` 的行重排为两行（`layout`；缓存保存原始文本）。
   UTF-8（带 BOM），原始 EOL。写入前会重新读取并检查最终文件（cue 数量、编号和时间）。

报告列出失败的 cue，并对 CPL（>42 字符/行）、CPS（>21 字符/秒，仅当译文明显比原文差时）
和与原文相同的 cue 给出警告。如果超过 30% 原样返回，会显示提示（文件可能已经是目标语言）。

## 目录结构

```
srt_translate/      包（cli、config、setup_cmd、config_cmd、srtio、chunker、prompt、
                    cache、pipeline、verify、layout、extract、resync）
  engines/            引擎 adapter（claude、codex、opencode、generic）+ 公共契约
  prompts/system.txt  译者规则（参与缓存键）
  i18n.py             界面消息（en、pt-BR、es、fr、de、hi、ar、zh-CN）
skills/             可移植的 Agent Skill（srt-translate/SKILL.md）
.claude-plugin/     Claude Code 的 plugin 与 marketplace 清单
AGENTS.md           给 Codex/OpenCode/其他读取 AGENTS.md 的 harness 的说明
scripts/            extract_srt.py（`srt-translate extract` 的快捷方式）
prompts/            glossary.example.tsv
tests/              离线测试（fake_claude.py / fake_generic.py 代替引擎）
docs/               设计计划和决策记录，葡萄牙语（PLAN.md，第 14 节）
```

## 测试

```bash
python -m pytest            # 离线，使用 fake_claude.py / fake_generic.py
python -m pytest -m live    # 对配置的引擎做一次真实调用
```

`SRT_REAL_FILE=path.srt` 会在真实文件上启用往返测试。

## 许可证

[MIT](LICENSE)
