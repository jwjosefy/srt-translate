# srt-translate

[English](README.md) · [Português (Brasil)](README.pt-BR.md) · [Español](README.es.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · **हिन्दी** · [العربية](README.ar.md) · [简体中文](README.zh-CN.md)

किसी भी `.srt` का किसी भी भाषा में अनुवाद करें, अनुवाद इंजन के रूप में एजेंट हार्नेस इस्तेमाल
करते हुए: [Claude Code](https://claude.com/claude-code) (डिफ़ॉल्ट), Codex, OpenCode या कोई भी
कमांड (`--engine generic`)। Python पूरा ऑर्केस्ट्रेशन करता है: बैच, समांतर कॉल, वैलिडेशन,
cache और **मूल फ़ाइल** से फिर से जोड़ना, इसलिए cue नंबरिंग और टाइमस्टैम्प बनावट से ही
समान रहते हैं।

- टैग (`<i>`, `<font>`, `{\an8}`), `♪` और `>>` बचाता है; हर cue जाँचता है और सिर्फ़ विफल को
  फिर भेजता है।
- एन्कोडिंग (UTF-8/cp1252/latin-1), BOM और लाइन एंडिंग पहचानता है; कुछ भी अनूदित न हो तो
  आउटपुट इनपुट जैसा ही बाइट-दर-बाइट होता है।
- प्रति-बैच cache: रोकें और फिर चलाएँ तो जहाँ रुका था वहीं से जारी, दोबारा भुगतान नहीं।
- लंबी पंक्तियाँ दो में बाँटी जाती हैं (डिफ़ॉल्ट 42 अक्षर प्रति पंक्ति)।
- शब्दावली और संदर्भ (सारांश, पात्र, लहजा) सीरीज़ में नाम एक जैसे रखते हैं।
- `.mkv`/`.mp4` में एम्बेडेड सबटाइटल भी निकालता है और बे-सिंक टाइमिंग ठीक करता है।

Windows 11 पर Python 3.12 के साथ ~75 हज़ार cues (17 फ़िल्में और 2 पूरी सीरीज़) पर परखा गया।

> CLI के संदेश, `--help` और `.report.txt` `ui_language` का पालन करते हैं (`en`, `pt-BR`,
> `es`, `fr`, `de`, `hi`, `ar`, `zh-CN`; डिफ़ॉल्ट `pt-BR`)।

## आवश्यकताएँ

- Python 3.11+
- एक एजेंट हार्नेस इंस्टॉल और लॉग-इन: [Claude Code](https://claude.com/claude-code)
  (`claude`, डिफ़ॉल्ट), [Codex](https://github.com/openai/codex) (`codex`),
  [OpenCode](https://opencode.ai) (`opencode`), या `--engine generic --engine-cmd "..."`
  से कोई भी कमांड।
  Windows पर जब prompt argv से जाता है (Claude) तो नेटिव इंस्टॉल चुनें: npm का `.cmd` शिम
  कमांड लाइन को 8191 अक्षरों तक सीमित करता है। जो इंजन prompt stdin से पढ़ते हैं (Codex,
  OpenCode, generic) वे शिम स्वीकार करते हैं।
- वैकल्पिक: [FFmpeg](https://ffmpeg.org/) (`ffmpeg` और `ffprobe` PATH में), एम्बेडेड
  सबटाइटल निकालने के लिए।

## इंस्टॉल

```bash
pip install git+https://github.com/jwjosefy/srt-translate
srt-translate --version
```

डेवलपमेंट के लिए:

```bash
git clone https://github.com/jwjosefy/srt-translate
cd srt-translate
python -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"     # Windows: .\.venv\Scripts\python
```

## सेटअप और कॉन्फ़िगरेशन

इंजन, मॉडल और भाषाएँ चुनने के लिए एक बार विज़ार्ड चलाएँ:

```bash
srt-translate setup
# ग़ैर-इंटरैक्टिव (एजेंट, स्क्रिप्ट):
srt-translate setup --engine codex --model gpt-5.4 --target pt-BR --ui pt-BR --yes
```

मान TOML फ़ाइल में रखे जाते हैं (`%APPDATA%\srt-translate\config.toml` Windows पर,
`~/.config/srt-translate/config.toml` बाक़ी जगह) और ओवरराइड होने तक हर रन में इस्तेमाल
होते हैं:

```bash
srt-translate config show --origins   # प्रभावी मान और हर एक की जड़
srt-translate config set target_language es
srt-translate config get engine
```

प्राथमिकता: flag > env (`SRT_TRANSLATE_*`) > प्रोजेक्ट `.srt-translate.toml` > उपयोगकर्ता
config > डिफ़ॉल्ट। `--target`, `--engine`, `--model`, `--jobs`, `--ui-language`,
`--glossary` और `--context` सिर्फ़ उसी रन के लिए ओवरराइड करते हैं; `--no-config` दोनों
फ़ाइलें अनदेखा करता है।

## एजेंट से इस्तेमाल करें (skill/plugin)

skill एजेंट को पूरा तरीक़ा सिखाती है: सही स्रोत सबटाइटल ढूँढना (वीडियो के पास, `Subs/` में
या एम्बेडेड), लागत अनुमान लगाना, सीरीज़ के लिए शब्दावली और संदर्भ बनाना, रिपोर्ट जाँचना और
टाइमिंग ठीक करना। भाषा की पसंद `srt-translate` की अपनी config में रहती है, इसलिए वही याद
हर हार्नेस में काम करती है।

Claude Code (plugin):

```
/plugin install srt-translate --marketplace jwjosefy/srt-translate
```

जो भी हार्नेस `AGENTS.md` पढ़ता है (Codex, OpenCode, ...) उसे रेपो की `AGENTS.md` मिल जाती
है; जो `SKILL.md` पढ़ते हैं उनके skills फ़ोल्डर में `skills/srt-translate` कॉपी करें। फिर
बस पूछें, जैसे "D:\Movies\X की फ़िल्म को स्पेनिश में सबटाइटल करो"। CLI इंस्टॉल होना
चाहिए (ऊपर देखें)।

## इस्तेमाल

```bash
srt-translate "MOVIE.en.srt" --target pt-BR
# -> MOVIE.pt-BR.srt  +  MOVIE.pt-BR.srt.report.txt
```

उदाहरण:

```bash
# इंजन बुलाए बिना बैच देखें
srt-translate MOVIE.srt --target es --dry-run

# इस रन के लिए दूसरा इंजन
srt-translate MOVIE.srt --target pt-BR --engine codex
srt-translate MOVIE.srt --target pt-BR --engine generic --engine-cmd "ollama run qwen3"

# संदर्भ और शब्दावली के साथ
srt-translate MOVIE.srt --target pt-BR --context synopsis.md --glossary terms.tsv

# अंग्रेज़ी के अलावा स्रोत, स्पष्ट आउटपुट
srt-translate EP01.srt --source pt-BR --target en -o EP01.en.srt
```

मुख्य विकल्प (`--help` सब दिखाता है):

| विकल्प | डिफ़ॉल्ट | |
|---|---|---|
| `--target` | config | कोड (`pt-BR`, `es`, `ja`...) या मुक्त नाम |
| `--source` | `en` | स्रोत भाषा |
| `--engine` | config (`claude`) | `claude`, `codex`, `opencode`, `generic` |
| `--engine-cmd` | इंजन का नाम | प्रोग्राम या कमांड (`generic` के लिए ज़रूरी) |
| `--model` | config या इंजन डिफ़ॉल्ट | स्थिर ID, दोहराने योग्य नतीजे और cache के लिए |
| `--jobs` | config या 3 | समांतर कॉल; rate limit पर ख़ुद घटता है |
| `--batch-chars` / `--batch-max-cues` | 8000 / 150 | बैच का आकार |
| `--context-cues` | 4 | संदर्भ के रूप में भेजी गई पड़ोसी cues (सिर्फ़ पढ़ने) |
| `--context FILE` | config | सारांश, पात्र, लहजा |
| `--glossary FILE.tsv` | config | `स्रोत<TAB>लक्ष्य` (`prompts/glossary.example.tsv` देखें) |
| `--max-budget-usd` | | नाममात्र लागत सीमा (सिर्फ़ जब इंजन लागत बताए) |
| `--strict` | | कोई cue विफल हो तो आउटपुट न लिखें |
| `--max-cpl` / `--no-wrap` | 42 | लंबी पंक्तियाँ दो में बँटती हैं (`- A / - B` संवाद छोड़कर) |
| `--no-out-bom` | | UTF-8 आउटपुट बिना BOM (डिफ़ॉल्ट BOM के साथ) |
| `--ui-language` | config (`pt-BR`) | संदेश/रिपोर्ट/help की भाषा: `en`, `pt-BR`, `es`, `fr`, `de`, `hi`, `ar`, `zh-CN` |
| `--config` / `--no-config` | | दूसरी config फ़ाइल / config फ़ाइलें अनदेखा |
| `--no-cache` / `--clear-cache` / `--cache-dir` | | |

एग्ज़िट कोड: `0` ठीक · `1` कोई cue मूल में रही (रिपोर्ट देखें) · `2` उपयोग/इनपुट त्रुटि ·
`3` घातक त्रुटि (auth, अमान्य मॉडल, लगातार rate limit) · `130` रोका गया।

### लागत और समय

Haiku के साथ ~1,500 cues की फ़िल्म 1-3 मिनट लेती है और ~US$0.03-0.10 खर्च करती है (`claude`
का बताया नाममात्र ख़र्च; सदस्यता पर असली सीमा rate limit है)। लागत सिर्फ़ तब दिखती है जब
इंजन बताए: Claude बताता है; Codex/OpenCode/generic आज नहीं, इसलिए वहाँ
`--max-budget-usd` का असर नहीं (टूल चेताता है)।

## एम्बेडेड सबटाइटल

`srt-translate extract` `.mkv`/`.mp4` से टेक्स्ट सबटाइटल ट्रैक (SubRip, ASS, mov_text,
WebVTT) निकालता है (FFmpeg चाहिए):

```bash
srt-translate extract MOVIE.mkv --list          # ट्रैक सूचीबद्ध करें
srt-translate extract MOVIE.mkv                 # अंग्रेज़ी -> MOVIE.en.srt
srt-translate extract MOVIE.mkv --lang fre      # दूसरी भाषा
srt-translate extract MOVIE.mkv --stream 3      # कोई ख़ास ट्रैक
```

उस भाषा के कई ट्रैक हों तो वह वह चुनता है जो न *forced* है न *SDH*। जब किसी पर ये फ़्लैग न
हों (आम), तो पहला लेता है, जो आम तौर पर सामान्य ट्रैक होता है; `--list` से देखें। ASS
बदलते समय ffmpeg के जोड़े `<font>` टैग हटा दिए जाते हैं (`--keep-style` उन्हें रखता है)।

## बे-सिंक सबटाइटल

`srt-translate resync` रेखीय मैपिंग से टाइमिंग ठीक करता है (खिसकाव और/या गति; क्लासिक
मामला 23.976 fps के लिए बना सबटाइटल 25 fps वीडियो पर चलाना):

```bash
# उसी भाषा के पहले से सिंक सबटाइटल से (समान पंक्तियाँ एंकर बनती हैं)
srt-translate resync MOVIE.en.srt --reference Subs/English.srt

# प्लेयर में नापे गए समय से: .srt में समय = वीडियो में समय
# (एक बिंदु खिसकाता है; दो या अधिक गति भी ठीक करते हैं)
srt-translate resync MOVIE.en.srt --point 00:00:24,800=00:00:41,900 --point 00:51:01,961=00:53:28,000

# वही सुधार अनुवाद पर लगाएँ और दोनों बदलें (.bak रखता है)
srt-translate resync MOVIE.en.srt --reference Subs/English.srt --apply-to MOVIE.pt-BR.srt --in-place
```

`--in-place` के बिना आउटपुट `<नाम>.resync.srt` में जाता है। `--dry-run` सिर्फ़ सुधार छापता
है, और `--offset` / `--fps 23.976:25` मैन्युअल मान लगाते हैं। अगर एंकर की माध्यिका त्रुटि
0.3 s से ज़्यादा हो, तो अंतर रेखीय नहीं है (कट या अतिरिक्त दृश्य) और कमांड चेताता है।

## सीरीज़ और बैच

सीरीज़ के लिए एक बार शब्दावली और संदर्भ लिखें और हर एपिसोड में इस्तेमाल करें:

```tsv
# glossary.tsv: स्रोत<TAB>लक्ष्य; एक ही कॉलम = "जैसा है रखो"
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

- आउटपुट का नाम `<वीडियो नाम>.<lang>.srt` रखें, जैसे `.pt-BR.srt` (जब इनपुट वीडियो के पास
  हो तो यही डिफ़ॉल्ट)।
- Jellyfin `pt-br` और `por` को अलग भाषाएँ मानता है। अगर लाइब्रेरी अपने आप `por` सबटाइटल
  डाउनलोड करती है (Open Subtitles plugin), तो आपकी `.pt-BR.srt` के साथ-साथ `.por.srt`
  (अक्सर यूरोपीय पुर्तगाली) आती रहेगी। लाइब्रेरी की डाउनलोड भाषाओं से `Portuguese` हटाएँ।

## यह कैसे काम करता है

1. **Parse** (`srtio`): एन्कोडिंग (utf-8/cp1252/latin-1), BOM और EOL पहचानता है और कच्ची
   पंक्तियाँ रखता है। बिना बदलाव serialize करने पर फ़ाइल बाइट-दर-बाइट वही बनती है।
2. **बैच** (`chunker`): जिन cues में कोई अक्षर नहीं (`♪ ♪`) वे सीधे जाती हैं। बजट
   **serialized** JSON आकार पर मापा जाता है। हर बैच पड़ोसी cues संदर्भ के रूप में ले जाता है।
3. **कॉल** (`engines/`): हर adapter अपना हार्नेस headless बुलाता है। Claude:
   `claude -p --tools "" --safe-mode --no-session-persistence --system-prompt <नियम>
   --output-format json --json-schema <schema> <prompt>` (prompt argv से, 30,000 अक्षर सीमा
   पहले जाँची जाती है; बड़े बैच बँटते हैं)। Codex (`codex exec`), OpenCode (`opencode run`)
   और generic कमांड prompt stdin से पाते हैं और हार्नेस का schema समर्थन इस्तेमाल कर सकते
   हैं। अस्थायी cwd में चलता है और कभी `shell=True` नहीं।
4. **प्रति-cue जाँच** (`verify`): हर अनुवाद को `{\an8}`, `♪`, `>>` और संतुलित HTML टैग
   बचाने होंगे। सिर्फ़ छूटी या अमान्य cues फिर भेजी जाती हैं। जवाब मूल जैसा ही आया (ग़लत
   भाषा) तो एक बार फिर भेजा जाता है। जो समूह नहीं मिलते वे बँटते हैं। आख़िरी उपाय में cue
   मूल पाठ रखती है और रिपोर्ट में आती है।
5. **Cache** (`.cache/`): प्रति बैच, कुंजी में पाठ, संदर्भ, भाषाएँ, मॉडल, prompt, schema,
   शब्दावली और `--context`। फिर चलाने पर जहाँ रुका था वहीं से चलता है।
6. **आउटपुट**: `--max-cpl` से लंबी पंक्तियाँ दो में बँटती हैं (`layout`; cache कच्चा पाठ
   रखता है)। UTF-8 (BOM के साथ), मूल EOL। लिखने से पहले फ़ाइल फिर पढ़ी और जाँची जाती है
   (cue संख्या, नंबरिंग और टाइमिंग)।

रिपोर्ट विफल cues गिनाती है और CPL (>42 अक्षर/पंक्ति), CPS (>21 अक्षर/सेकंड, सिर्फ़ जब
अनुवाद मूल से ख़राब हो) और मूल जैसी लौटीं cues पर चेताती है। 30% से ज़्यादा वैसी ही लौटें
तो एक चेतावनी दिखती है (फ़ाइल शायद पहले से लक्ष्य भाषा में है)।

## संरचना

```
srt_translate/      पैकेज (cli, config, setup_cmd, config_cmd, srtio, chunker, prompt,
                    cache, pipeline, verify, layout, extract, resync)
  engines/            इंजन adapters (claude, codex, opencode, generic) + साझा कॉन्ट्रैक्ट
  prompts/system.txt  अनुवादक के नियम (cache कुंजी का हिस्सा)
  i18n.py             इंटरफ़ेस संदेश (en, pt-BR, es, fr, de, hi, ar, zh-CN)
skills/             पोर्टेबल Agent Skill (srt-translate/SKILL.md)
.claude-plugin/     Claude Code plugin और marketplace मैनिफ़ेस्ट
AGENTS.md           Codex/OpenCode/दूसरे AGENTS.md हार्नेस के लिए निर्देश
scripts/            extract_srt.py (`srt-translate extract` का शॉर्टकट)
prompts/            glossary.example.tsv
tests/              ऑफ़लाइन टेस्ट (fake_claude.py / fake_generic.py इंजन की जगह)
docs/               डिज़ाइन योजना और निर्णय लॉग, पुर्तगाली में (PLAN.v2.md, भाग 14)
```

## टेस्ट

```bash
python -m pytest            # ऑफ़लाइन, fake_claude.py / fake_generic.py इस्तेमाल करता है
python -m pytest -m live    # कॉन्फ़िगर किए गए इंजन पर एक असली कॉल
```

`SRT_REAL_FILE=path.srt` असली फ़ाइल पर round-trip टेस्ट चालू करता है।

## लाइसेंस

[MIT](LICENSE)
