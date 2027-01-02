# ContentKit — قالب فيديو عربي كامل

[![CI](https://github.com/Noursms1/ContentKit/actions/workflows/ci.yml/badge.svg)](https://github.com/Noursms1/ContentKit/actions/workflows/ci.yml)

من سطور مكتوبة، لـفيديو عمودي جاهز للنشر: صور مولّدة، حركة، تعليق صوتي مصري،
ترجمة محروقة (وكلمة بكلمة)، موسيقى بتنزل لوحدها، وملف `.srt`.

[معاينة](docs/preview/matrix.mp4) — عشر ثواني من فيلم الماتريكس اللي اتعمل بالأداة نفسها:

![معاينة](docs/preview/matrix-poster.png)

```bash
git clone https://github.com/Noursms1/ContentKit && cd ContentKit
bash tools/setup.sh && bash tools/tts_setup.sh
cd templates/explainer_ar
./run.sh samples/script_matrix.json out.mp4 --tts --karaoke --total 20
```

## المتطلبات

| الحاجة | ليه |
|---|---|
| Python 3.10+ | القالب نفسه، من غير أي مكتبة خارجية |
| `ffmpeg` و`ffprobe` على PATH (بفلتر `subtitles`/libass) | كل الرسم والدمج والترميز |
| خط عربي على النظام (زي Noto Naskh Arabic) | الكابشن |
| خط للعناصر المتحركة (DejaVu Sans Bold أو أي خط تحدد) | الرقم والعدّاد والسهم |
| إنترنت | للتعليق الصوتي (`--tts`) وللصور المولّدة بس |

`bash tools/setup.sh` بيتأكد من الحاجات دي وبس، مابيثبتش حاجة. `bash tools/tts_setup.sh`
بيعمل venv جوّه المستودع ويثبّت `edge-tts` (مرة واحدة).

## أول فيديو

```bash
# من ملف JSON
./run.sh script.json out.mp4 --tts

# أو من ملف نص عادي: سطر لكل مشهد (# = تعليق، السطور الفاضية بتتجاهل)
./run.sh --from-text narration.txt out.mp4 --tts

# فحص سريع قبل الرندر (أقل من ثانية، من غير ما يعمل فيديو)
./run.sh script.json out.mp4 --validate-only
```

## شكل السكريبت

```json
{
  "format": "9:16",
  "theme": "paper",
  "characters": {
    "doorman": {
      "look": "egyptian man in his seventies, grey stubble beard, long navy galabeya",
      "seed": 7311
    }
  },
  "scenes": [
    {
      "text": "الأسطى سيد بيفتح دكانه كل يوم الصبح بدري.",
      "shot": "medium",
      "scene": "inside a tiny shoe-repair shop, wiping a leather stool, no people in the background",
      "cast": ["doorman"],
      "lens": "35mm lens",
      "light": "one warm bulb above",
      "motion": "parallax",
      "number_style": "corner"
    },
    { "text": "وبيقول إن الشغل مش مستعجل.", "image": "samples/sample_coffee.jpg" }
  ]
}
```

| الحقل | معناه |
|---|---|
| `text` | سطر التعليق والترجمة (مطلوب في كل مشهد) |
| `image` | صورة عندك، المسار نسبي لملف السكريبت |
| `shot` / `scene` / `lens` / `light` | وصف سينمائي، والقالب يولّد الصورة |
| `image_prompt` | برومبت جاهز بدل الحقول اللي فوق |
| `cast` | أسماء شخصيات من `characters` |
| `motion` | `push_in` `push_out` `drift_right` `drift_left` `bob` `parallax` |
| `number_style` | `center` (كبير في النص) أو `corner` (صغير فوق الكابشن) |
| `crop_top` | قص نسبة من أعلى الصورة قبل الحركة |

**مهم:** لو المشهد مفيهوش ناس، اكتب النفي صريح في آخر البرومبت:
`no people, no faces, no figures`. من غير كده الخدمة بترجع وش بشري في مشهد زجاج أو مرايا.

## الأوامر

| الأمر | بيعمل إيه |
|---|---|
| `./run.sh script.json out.mp4` | فيديو بصمت، بطول مقدّر من عدد الكلمات |
| `--tts` | تعليق صوتي مصري من النص |
| `--voice NAME` / `--rate +8%` | الصوت وسرعته (`ar-EG-ShakirNeural` افتراضيًا) |
| `--audio-dir DIR` | `s01.wav`, `s02.wav` … بدل التوليد |
| `--silent` | من غير صوت (مابيتجمعش مع `--tts` أو `--audio-dir`) |
| `--karaoke` | ترجمة كلمة بكلمة (`\k`) بتوقيتات edge-tts |
| `--auto-edit` | مونتاج تلقائي: الفاصل من وقفة الكلام، والانتقال بيتغير لكل قطع |
| `--from-text FILE` | ملف نص بدل JSON |
| `--validate-only` | فحص السكريبت وملخص، من غير رندر |
| `--numbers` / `--counter` | يشغّل رقم المشهد / العدّاد (مطفيين افتراضيًا) |
| `--lexicon PATH` | قاموس تشكيل للتعليق الصوتي |
| `--tashkeel auto` | تشكيل تلقائي للتعليق بمكتبة CATT (تثبيت اختياري: `pip install catt-tashkeel`) |
| `--tashkeel-report` | تقرير تغطية التشكيل، من غير رندر |
| `--schema` | مخطط السكريبت JSON |
| `--format 9:16\|4:5\|1:1\|16:9` | مقاس الفيديو |
| `--theme NAME\|PATH` | ثيم بالاسم (`night`, `paper`) أو ملف JSON |
| `--music NAME\|PATH` | موسيقى: `auto` (افتراضي) أو `calm`/`warm`/`pulse` أو ملفك |
| `--music-volume 0.35` | مستوى الموسيقى قبل الـducking |
| `--no-music` | من غير موسيقى |
| `--srt PATH` / `--no-srt` | مسار ملف الترجمة أو قفله |
| `--jobs N` | رندر N مشهد في نفس الوقت |
| `--image-provider auto\|pollinations\|openai\|none` | مزوّد الصور |
| `--image-source ai\|drawn\|auto` | مصدر الصور |
| `--image-seed N` / `--image-cache DIR` | البذرة والكاش |
| `--image-max-wait S` / `--images-only` | أقصى انتظار / توليد الصور بس |
| `--number-style center\|corner` | رقم المشهد |
| `--encode-preset NAME` | preset ترميز x264 |
| `--total N` / `--source F` | مدة الفيديو (بيطوّل بس) |
| `--keep` | يسيب ملفات الشغل للمراجعة |

## المقاسات

| المقاس | الكادر | صورة التوليد |
|---|---|---|
| `9:16` (افتراضي) | 1080×1920 | 576×1024 |
| `4:5` | 1080×1350 | 640×800 |
| `1:1` | 1080×1080 | 768×768 |
| `16:9` | 1920×1080 | 1024×576 |

الكادر بيتعيد ترتيبه مش بيتقص: كل المواضع نسب من المقاس، وحجم الترجمة بيتحجّم معاه.

## الثيمات

الثيم بيحدد كل حاجة بتبان: `accent` (الرقم والسهم والشريط)، `accent2` (شريط التقدم)،
`text`، `bg0`/`bg1` (تدرج الخلفية)، `gap`، `font`، `sub_font`/`sub_size`/`sub_margin_v`/
`sub_color`/`sub_outline`، و`logo`/`logo_size`/`logo_corner`/`logo_margin`.

```json
{ "name": "brand", "accent": "0xE4572E", "accent2": "0x17BEBB",
  "bg0": [12, 18, 32], "bg1": [40, 20, 60], "gap": "0x0C1220",
  "logo": "logo.png", "logo_size": 0.14, "logo_corner": "tr",
  "sub_size": 72, "sub_margin_v": 260 }
```

ثيمين جاهزين: `night` (افتراضي) و`paper` (فاتح). و`--theme path.json` لأي ثيم تاني،
أو مفتاح `"theme"` جوّه السكريبت. الناقص بيتكمل من الافتراضي.

**هامش الكابشن الافتراضي `sub_margin_v: 700`** — ده بيحط الكابشن فوق منطقة أزرار
TikTok in-feed (اللي بتاخد ٦٦٠px من تحت على 1080×1920). لو بتنشر على منصة تانية
وعايز الكابشن أقرب للأسفل: `--theme compact` (هامش ٢٣٠px).

مثال كامل جاهز: `samples/theme_matrix.json` + `samples/script_matrix.json`.

**رقم المشهد والعدّاد مطفيين افتراضيًا.** لو عايزهم: `"number": true` و`"counter": true`
في الثيم، أو `--numbers` و`--counter` من سطر الأوامر. مثال الماتريكس بيشغّلهم
(الثيم فيه `number` و`counter` بـ`true`).

## التشكيل والنطق

`edge-tts` مابيديش أي تحكم في النطق: الخيارات بس صوت وسرعة ومستوى ونغمة، ومفيش
SSML ولا phoneme. فالنطق بيتحكم فيه **النص نفسه**: لو بعتّه مشكول، الخدمة بتنطقه
زي ما هو؛ ولو بعتّه من غير تشكيل، هي بتخمّن، و«كتب» ممكن تطلع قِرِئت غلط.

اللي الأداة بتعمله:

```bash
./run.sh script.json out.mp4 --tashkeel-report    # تغطية التشكيل ونسبة الخطر
./run.sh script.json out.mp4 --tts --lexicon tashkeel.json
```

- **النص المشكول بيتحفظ زي ما هو** — مفيش أي تحويل بيلمس الحركات.
- **تقرير التغطية** بيقول كام كلمة مشكولة من الإجمالي، وبيسرد الكلمات اللي من غير
  تشكيل (دي اللي ممكن تتقرا غلط).
- **قاموس تشكيل** (`tashkeel.json` جنب السكريبت، أو `--lexicon`): كلمة → النسخة
  المشكولة. بيتطبق على نص التعليق **بس**، والكابشن بيفضل زي ما كتبته.
- مثال جاهز: `samples/tashkeel.example.json`.

**التغطية بصراحة:** سكريبت عادي من غير تشكيل = **٠٪** تغطية، والقواميس بتغطي الكلمات
اللي إنت حاططها بس. يعني الأداة بتوريك الخطر وبتخليك تصلّحه، مش بتشكّل النص لوحدها.
مفيش مُشكّل آلي (diacritiser) موثوق بدون موديل، ومش هنحط تخمين بيغيّر المعنى في السكات.

## الترجمة

- **محروقة على الفيديو** بخط عربي من الجهاز، والتوقيت من مدة كل مقطع صوتي بعد القص.
- **ملف `.srt`** جنب الفيديو بنفس الاسم، بنفس التوقيتات، UTF-8 من غير BOM.
- **كلمة بكلمة** (`--karaoke`): الكلمة بتتلوّن بلون الأكسنت وهي بتتقال.

## دفتر المدد وبوابة القص الصامت

كل بناء بيطلّع جنبه دفتر مدد (`out.durations.json`): الصوت الخام، الصمت اللي
اتقص، `tail_pause`، طول الـtimeline، وطول الناتج. أي **فقد غير مفسّر أكبر من
0.25 ثانية** بيوقف البناء **قبل الرندر**، فمفيش MP4 بيطلع من بناء ناقص من غير
ما حد يعرف. بعد الرندر بنقيس الناتج نفسه: لو طوله مش مطابق للـtimeline، الفيديو
بيتشال والبناء بيرجع بخطأ.

```json
"scenes": [{"raw_s": 24.72, "trimmed_s": 23.70, "coverage": {"loss_s": 9.05},
            "match": {"matched": 0, "expected": 39}}],
"gate": {"ok": false, "failures": ["مشهد 01: توقيتات الكلمات بتخلص عند 14.65s …"]}
```

## مصدر التوقيت

توقيت الكلمات من **`edge-tts` WordBoundary بس**، وبيتخزن مع **بصمة الصوت**
(sha256) في `.words.meta.json`، وبصمة النص. التوقيتات ما تنفعش مع صوت تاني ولا
نص تاني: أي اختلاف في البصمة = التوقيتات مرفوضة.

- الخدمة فشلت؟ بنستخدم زوج (صوت + توقيتات) مخزّن بنفس البصمة لو موجود، وإلا
  كابشن جمل كاملة. **مفيش توقيتات مخترعة** (لا interpolation، ولا تقدير من عدد
  الكلمات) — التقدير ده ممنوع يعدّي كأنه alignment.
- عايز وقوف صريح بدل الرجوع لكابشن جمل؟ `--require-word-timing`.
- التوقيتات من `--audio-dir` لازم يكون معاها `.words.meta.json` بنفس البصمة.

## QC الاتجاه والترتيب

`tools/qc_caption.py` بيشتغل على **نفس الكابشن اللي بيتطبع**: بيستدعي
`build_ass()` ويحرقه بـlibass، وبعدين يقيس البكسل — مكان كل كلمة، ترتيبها من
الشمال لليمين، اتجاه الحروف جوّه الكلمة (لاتيني/أرقام)، وصندوق الكابشن مقابل
هامش المنصة.

المصفوفة (`tests/qc/caption_order_matrix.json`) بتتكتب **قبل التشغيل** من قاعدة
الاتجاه، بست حالات: عربي خالص، أرقام غربية، أرقام هندية، مقطع لاتيني، سطر كاريوكي (`\k`)، وترقيم.
الأداة ما بتعدّلش المصفوفة؛ القياس بيروح في تقرير منفصل.

```bash
python3 tools/qc_caption.py --matrix tests/qc/caption_order_matrix.json \
    --report /tmp/qc.json --require-expected
```

## الموسيقى

مولّدة جوّه المستودع: `bash tools/make_music.sh` بيطلع ثلاث نغمات (`calm`, `warm`,
`pulse`) بـFFmpeg، ١٢٠ ثانية كل واحدة، مفيش حقوق لطرف تالت. التنزيل وقت الكلام
بـsidechain compression (حوالي ١٢ dB)، مش بمنحنى ثابت. `--music my_bed.mp3` بيشتغل
على أي ملف عندك بنفس الـducking.

## مزوّد الصور

| المزوّد | محتاج |
|---|---|
| `pollinations` (افتراضي) | مفيش — مجاني، صورة كل ٤٥ ثانية للـIP |
| `openai` | `CONTENTKIT_IMAGE_API` (+ `CONTENTKIT_IMAGE_KEY` لو مطلوب) |
| `none` | مفيش توليد |

```bash
export CONTENTKIT_IMAGE_API="https://api.openai.com/v1"
export CONTENTKIT_IMAGE_KEY="sk-..."
./run.sh script.json out.mp4 --tts --image-provider openai
```

## الأخطاء

قبل أي رندر بيتحقق من السكريبت ويطلع رسالة عربية فيها رقم المشهد والحل، من غير
stack trace:

```
خطأ: المشهد 2 من 3: "text" فاضي. اكتب سطر التعليق، أو شيل المشهد.
خطأ: المشهد 1 من 2: نوع اللقطة "drone shot" مش معروف.
   المتاح: close-up, closeup, high angle, low angle, medium, over the shoulder, wide, …
```

بيتأكد من: JSON سليم (بالسطر والعمود)، `text`، نوع اللقطة، أسماء الشخصيات، ملفات
الصور، الحركة، `number_style`، ملفات الصوت، الموسيقى، الثيم، الشعار، والمقاس.

## الاختبارات

```bash
bash tests/run.sh
```

| الملف | بيغطي |
|---|---|
| `smoke.sh` | القالب بيطلع فيديو |
| `duration.sh` | `--total` و`--source`، ومفيش قص |
| `render.sh` | رندر كامل: صور + parallax + موسيقى + SRT |
| `srt.sh` | ملف الترجمة: العدد والتوقيت وUTF-8 |
| `theme.sh` | ثيمات وألوان وشعار |
| `format.sh` | المقاسات الأربعة |
| `karaoke.sh` | بناء سطر الكاريوكي |
| `jobs.sh` | التوازي مايغيّرش ولا فريم |
| `provider.sh` | مزوّد صور متوافق مع OpenAI (بسيرفر وهمي) |
| `validate_only.sh` | الفحص السريع والمخطط |
| `music.sh` | توليد النغمات وقياس الـducking |
| `from_text.sh` | `--from-text` |
| `validation.sh` | كل رسائل الخطأ |
| `ledger.sh` | دفتر المدد: الحالة المرجعية (0/39 كلمة) بتفشل قبل الرندر، والتوقيتات من غير بصمة بتترفض |
| `qc_caption.sh` | QC الاتجاه والترتيب: ست حالات (منها كاريوكي) بمصفوفة مكتوبة قبل التشغيل + صندوق الكابشن |

كلها أوفلاين. CI بيشغّلها على كل push وpull request.

## الحقوق

- الكود تحت MIT — [LICENSE](LICENSE).
- التعليق الصوتي: `edge-tts` (LGPL-3.0) على خدمة مايكروسوفت المستضافة، محتاج إنترنت
  وبيخضع لشروطهم. بديل: `--audio-dir` بتسجيلك.
- الموسيقى والصور: مولّدة بكود المستودع أو بالخدمة المجانية، مفيش ميديا مسجّلة ولا
  خطوط ولا موديلات في المستودع. المعاينة (`docs/preview/`) من إنتاج الأداة نفسها.

تفاصيل أكتر: [docs/الاستخدام.md](docs/الاستخدام.md)،
[توليد الصور](docs/توليد-الصور.md)، [الحدود والحقوق](docs/الحدود-والحقوق.md).
