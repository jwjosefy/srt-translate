# srt-translate

[English](README.md) · [Português (Brasil)](README.pt-BR.md) · [Español](README.es.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [हिन्दी](README.hi.md) · **العربية** · [简体中文](README.zh-CN.md)

ترجم أي `.srt` إلى أي لغة باستخدام harness وكيل كمحرك ترجمة:
[Claude Code](https://claude.com/claude-code) (الافتراضي)، Codex، OpenCode أو أي أمر
(`--engine generic`). يتولى Python التنسيق: تقسيم الدفعات، الاستدعاءات المتوازية،
التحقق، الـ cache وإعادة التركيب من **الملف الأصلي**، لذا يبقى ترقيم الـ cues
والتوقيتات مطابقًا بحكم البناء.

- يحافظ على الوسوم (`<i>`، `<font>`، `{\an8}`) و `♪` و `>>`؛ يتحقق من كل cue
  ويعيد إرسال الفاشلة فقط.
- يكتشف الترميز (UTF-8/cp1252/latin-1) و BOM ونهايات الأسطر؛ إن لم يُترجم شيء
  تكون المخرجات مطابقة للإدخال بايتًا ببايت.
- cache لكل دفعة: أوقف وأعد التشغيل لتكمل من حيث توقفت دون أن تدفع مرة أخرى.
- الأسطر الطويلة تُعاد تقسيمها إلى سطرين (42 حرفًا للسطر افتراضيًا).
- المسرد والسياق (الملخص، الشخصيات، النبرة) يحافظان على اتساق الأسماء عبر المسلسل.
- يستخرج أيضًا الترجمة المدمجة في `.mkv`/`.mp4` ويصحح التوقيت غير المتزامن.

مُختبر على Windows 11 مع Python 3.12 على ~75 ألف cue (17 فيلمًا ومسلسلان كاملان).

> رسائل الـ CLI و `--help` و `.report.txt` تتبع `ui_language` (`en`، `pt-BR`، `es`،
> `fr`، `de`، `hi`، `ar`، `zh-CN`؛ الافتراضي `pt-BR`).

## المتطلبات

- Python 3.11+
- harness وكيل مثبت ومسجّل الدخول: [Claude Code](https://claude.com/claude-code)
  (`claude`، الافتراضي)، [Codex](https://github.com/openai/codex) (`codex`)،
  [OpenCode](https://opencode.ai) (`opencode`)، أو أي أمر عبر
  `--engine generic --engine-cmd "..."`.
  في Windows، فضّل التثبيت الأصلي عندما يمر الـ prompt عبر argv (Claude): شيم `.cmd`
  الخاص بـ npm يحد سطر الأوامر بـ 8191 حرفًا. المحركات التي تقرأ الـ prompt من stdin
  (Codex، OpenCode، generic) تقبل الشيم.
- اختياري: [FFmpeg](https://ffmpeg.org/) (`ffmpeg` و `ffprobe` في PATH) لاستخراج
  الترجمة المدمجة.

## التثبيت

```bash
pip install git+https://github.com/jwjosefy/srt-translate
srt-translate --version
```

للتطوير:

```bash
git clone https://github.com/jwjosefy/srt-translate
cd srt-translate
python -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"     # Windows: .\.venv\Scripts\python
```

## الإعداد والتهيئة

شغّل المعالج مرة واحدة لاختيار المحرك والنموذج واللغات:

```bash
srt-translate setup
# غير تفاعلي (وكلاء، سكربتات):
srt-translate setup --engine codex --model gpt-5.4 --target pt-BR --ui pt-BR --yes
```

تُحفظ القيم في ملف TOML (`%APPDATA%\srt-translate\config.toml` في Windows،
`~/.config/srt-translate/config.toml` في البقية) وتُستخدم في كل تشغيل حتى تُتجاوَز:

```bash
srt-translate config show --origins   # القيم الفعّالة ومصدر كل واحدة
srt-translate config set target_language es
srt-translate config get engine
```

الأولوية: flag > env (`SRT_TRANSLATE_*`) > `.srt-translate.toml` للمشروع > إعدادات
المستخدم > الافتراضي. `--target` و `--engine` و `--model` و `--jobs` و `--ui-language`
و `--glossary` و `--context` تتجاوز لتلك الجلسة فقط؛ `--no-config` يتجاهل الملفين.

## استخدمه من وكيل (skill/plugin)

تعلّم الـ skill الوكيل المسار الكامل: إيجاد ملف الترجمة المصدر الصحيح (بجانب الفيديو أو
في `Subs/` أو مدمجًا)، تقدير التكلفة، بناء المسرد والسياق للمسلسلات، مراجعة التقرير
وتصحيح التوقيت. تُحفظ تفضيلات اللغة في إعدادات `srt-translate` نفسه، فتعمل الذاكرة نفسها
عبر كل الـ harnesses.

Claude Code (plugin):

```
/plugin install srt-translate --marketplace jwjosefy/srt-translate
```

أي harness يقرأ `AGENTS.md` (Codex، OpenCode، ...) يلتقط `AGENTS.md` في المستودع؛
وللذين يقرأون `SKILL.md`، انسخ `skills/srt-translate` إلى مجلد الـ skills لديهم. ثم اطلب
فقط، مثلًا: «ترجم فيلم D:\Movies\X إلى العربية». يجب أن يكون الـ CLI مثبتًا (أعلاه).

## الاستخدام

```bash
srt-translate "MOVIE.en.srt" --target pt-BR
# -> MOVIE.pt-BR.srt  +  MOVIE.pt-BR.srt.report.txt
```

أمثلة:

```bash
# عرض الدفعات دون استدعاء المحرك
srt-translate MOVIE.srt --target es --dry-run

# محرك آخر لهذه الجلسة فقط
srt-translate MOVIE.srt --target pt-BR --engine codex
srt-translate MOVIE.srt --target pt-BR --engine generic --engine-cmd "ollama run qwen3"

# مع سياق ومسرد
srt-translate MOVIE.srt --target pt-BR --context synopsis.md --glossary terms.tsv

# مصدر غير الإنجليزية ومخرجات صريحة
srt-translate EP01.srt --source pt-BR --target en -o EP01.en.srt
```

الخيارات الرئيسية (`--help` يعرضها كلها):

| الخيار | الافتراضي | |
|---|---|---|
| `--target` | config | رمز (`pt-BR`، `es`، `ja`...) أو اسم حر |
| `--source` | `en` | لغة المصدر |
| `--engine` | config (`claude`) | `claude`، `codex`، `opencode`، `generic` |
| `--engine-cmd` | اسم المحرك | برنامج أو أمر (مطلوب لـ `generic`) |
| `--model` | config أو افتراضي المحرك | معرّف ثابت لنتائج و cache قابلة للتكرار |
| `--jobs` | config أو 3 | استدعاءات متوازية؛ تتخفض تلقائيًا عند rate limit |
| `--batch-chars` / `--batch-max-cues` | 8000 / 150 | حجم الدفعة |
| `--context-cues` | 4 | cues مجاورة تُرسل كسياق للقراءة فقط |
| `--context FILE` | config | ملخص، شخصيات، نبرة |
| `--glossary FILE.tsv` | config | `المصدر<TAB>الهدف` (انظر `prompts/glossary.example.tsv`) |
| `--max-budget-usd` | | سقف تكلفة اسمي (فقط إن أعلن المحرك التكلفة) |
| `--strict` | | لا يكتب المخرجات إن فشلت أي cue |
| `--max-cpl` / `--no-wrap` | 42 | الأسطر الطويلة تُقسم إلى سطرين (عدا حوار `- A / - B`) |
| `--no-out-bom` | | مخرجات UTF-8 بدون BOM (الافتراضي مع BOM) |
| `--ui-language` | config (`pt-BR`) | لغة الرسائل/التقرير/help: `en`، `pt-BR`، `es`، `fr`، `de`، `hi`، `ar`، `zh-CN` |
| `--config` / `--no-config` | | ملف إعدادات آخر / تجاهل ملفات الإعدادات |
| `--no-cache` / `--clear-cache` / `--cache-dir` | | |

أكواد الخروج: `0` تمام · `1` بعض الـ cues بقيت بالأصل (انظر التقرير) · `2` خطأ استخدام/إدخال ·
`3` خطأ قاتل (auth، نموذج غير صالح، rate limit مستمر) · `130` أُوقف.

### التكلفة والوقت

مع Haiku، فيلم من ~1,500 cue يستغرق 1-3 دقائق ويكلف ~US$0.03-0.10 (التكلفة الاسمية التي
يعلنها `claude`؛ ومع الاشتراك يكون rate limit هو الحد العملي). لا تُعرض التكلفة إلا إذا
أعلنها المحرك: Claude يعلنها؛ Codex/OpenCode/generic لا حاليًا، لذا `--max-budget-usd` بلا
أثر عندها (الأداة تنبّه).

## الترجمة المدمجة

`srt-translate extract` يستخرج مسار ترجمة نصي (SubRip، ASS، mov_text، WebVTT) من
`.mkv`/`.mp4` (يتطلب FFmpeg):

```bash
srt-translate extract MOVIE.mkv --list          # عرض المسارات
srt-translate extract MOVIE.mkv                 # الإنجليزية -> MOVIE.en.srt
srt-translate extract MOVIE.mkv --lang fre      # لغة أخرى
srt-translate extract MOVIE.mkv --stream 3      # مسار محدد
```

بين عدة مسارات للغة، يفضّل ما ليس *forced* ولا *SDH*. وعندما لا تحمل أي مسار تلك
العلامات (الشائع)، يأخذ الأول، وهو عادة المسار العادي؛ تحقق بـ `--list`. عند تحويل ASS
تُحذف وسوم `<font>` التي يضيفها ffmpeg (`--keep-style` يحتفظ بها).

## الترجمة غير المتزامنة

`srt-translate resync` يصحح التوقيت بتحويل خطي (إزاحة و/أو سرعة؛ الحالة الكلاسيكية
ترجمة صُنعت لـ 23.976 fps وتُعرض على فيديو 25 fps):

```bash
# من ترجمة أخرى متزامنة أصلًا باللغة نفسها (الجمل المتطابقة تصبح مراسي)
srt-translate resync MOVIE.en.srt --reference Subs/English.srt

# من أوقات مقاسة في المشغّل: الوقت في .srt = الوقت في الفيديو
# (نقطة واحدة تزيح؛ نقطتان أو أكثر تصححان السرعة أيضًا)
srt-translate resync MOVIE.en.srt --point 00:00:24,800=00:00:41,900 --point 00:51:01,961=00:53:28,000

# طبّق التصحيح نفسه على الترجمة واكتب فوق الاثنين (يحتفظ بـ .bak)
srt-translate resync MOVIE.en.srt --reference Subs/English.srt --apply-to MOVIE.pt-BR.srt --in-place
```

بدون `--in-place` تذهب المخرجات إلى `<الاسم>.resync.srt`. `--dry-run` يطبع التصحيح فقط،
و `--offset` / `--fps 23.976:25` تطبقان قيمًا يدوية. إن تجاوز وسيط خطأ المراسي 0.3 ثانية،
فالفرق ليس خطيًا (قطع أو مشاهد إضافية) والأمر ينبّه.

## المسلسلات والدفعات

للمسلسل، اكتب مسردًا وملف سياق مرة واحدة واستخدمهما في كل حلقة:

```tsv
# glossary.tsv: المصدر<TAB>الهدف; عمود واحد = "اتركه كما هو"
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

- سمِّ المخرجات `<اسم الفيديو>.<lang>.srt`، مثل `.pt-BR.srt` (الافتراضي عندما يكون
  الإدخال بجانب الفيديو).
- يعامل Jellyfin `pt-br` و `por` كلغتين مختلفتين. إذا كانت المكتبة تنزّل ترجمات `por`
  تلقائيًا (إضافة Open Subtitles)، فستظل تجلب `.por.srt` (غالبًا برتغالية أوروبية) بجانب
  `.pt-BR.srt`. أزل `Portuguese` من لغات التنزيل في المكتبة.

## كيف يعمل

1. **Parse** (`srtio`): يكتشف الترميز (utf-8/cp1252/latin-1) و BOM و EOL ويحتفظ بالأسطر
   الخام. إعادة التسلسل بلا تغيير تعيد الملف بايتًا ببايت.
2. **الدفعات** (`chunker`): الـ cues بلا أي حرف (`♪ ♪`) تمر مباشرة. تُقاس الميزانية على
   حجم JSON **المسلسل**. كل دفعة تحمل الـ cues المجاورة كسياق.
3. **الاستدعاء** (`engines/`): كل adapter يستدعي الـ harness الخاص به بلا واجهة. Claude:
   `claude -p --tools "" --safe-mode --no-session-persistence --system-prompt <القواعد>
   --output-format json --json-schema <schema> <prompt>` (الـ prompt عبر argv، وحد 30,000
   حرف يُفحص مسبقًا؛ الدفعات الأكبر تُقسَّم). Codex (`codex exec`) و OpenCode
   (`opencode run`) والأوامر العامة تتلقى الـ prompt عبر stdin وقد تستخدم دعم الـ schema
   في الـ harness. يعمل في cwd مؤقت ولا يستخدم `shell=True` أبدًا.
4. **التحقق لكل cue** (`verify`): يجب أن تحتفظ كل ترجمة بـ `{\an8}` و `♪` و `>>` ووسوم
   HTML متوازنة. تُعاد فقط الـ cues الناقصة أو غير الصالحة. إن عاد الرد مطابقًا للأصل
   (لغة خاطئة) يُعاد إرساله مرة واحدة. المجموعات التي لا تتقارب تُقسَّم. وكملاذ أخير تحتفظ
   الـ cue بنصها الأصلي وتُدرج في التقرير.
5. **Cache** (`.cache/`): لكل دفعة، بمفتاح من النصوص والسياق واللغات والنموذج والـ prompt
   والـ schema والمسرد و `--context`. إعادة التشغيل تكمل من حيث توقفت.
6. **المخرجات**: الأسطر الأطول من `--max-cpl` تُعاد تقسيمها إلى سطرين (`layout`؛ يحتفظ
   الـ cache بالنص الخام). UTF-8 (مع BOM)، و EOL الأصلي. يُعاد قراءة الملف النهائي
   والتحقق منه (عدد الـ cues والترقيم والتوقيتات) قبل كتابته.

يسرد التقرير الـ cues الفاشلة وينبّه على CPL (>42 حرفًا/سطر)، و CPS (>21 حرفًا/ثانية،
فقط عندما تكون الترجمة أسوأ بوضوح من الأصل)، والـ cues التي عادت مطابقة للأصل. إذا عاد
أكثر من 30% مطابقًا، يظهر تنبيه (الملف غالبًا بالفعل بلغة الهدف).

## البنية

```
srt_translate/      الحزمة (cli, config, setup_cmd, config_cmd, srtio, chunker, prompt,
                    cache, pipeline, verify, layout, extract, resync)
  engines/            محولات المحركات (claude, codex, opencode, generic) + العقد المشترك
  prompts/system.txt  قواعد المترجم (جزء من مفتاح الـ cache)
  i18n.py             رسائل الواجهة (en, pt-BR, es, fr, de, hi, ar, zh-CN)
skills/             Agent Skill محمولة (srt-translate/SKILL.md)
.claude-plugin/     بيانات plugin و marketplace الخاصة بـ Claude Code
AGENTS.md           تعليمات لـ Codex/OpenCode وغيرها من harnesses التي تقرأ AGENTS.md
scripts/            extract_srt.py (اختصار لـ `srt-translate extract`)
prompts/            glossary.example.tsv
tests/              اختبارات دون اتصال (fake_claude.py / fake_generic.py بدل المحركات)
docs/               خطة التصميم وسجل القرارات، بالبرتغالية (PLAN.v2.md، القسم 14)
```

## الاختبارات

```bash
python -m pytest            # دون اتصال، يستخدم fake_claude.py / fake_generic.py
python -m pytest -m live    # استدعاء حقيقي واحد للمحرك المُعد
```

`SRT_REAL_FILE=path.srt` يفعّل اختبار الذهاب والإياب على ملف حقيقي.

## الترخيص

[MIT](LICENSE)
