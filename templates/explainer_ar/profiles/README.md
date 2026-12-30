# بروفايلات الحكّاء

كل ملف هنا هو DNA تعبير حكّاء واحد، والقاسم المشترك إنه **بيانات**: `tools/narrator.py`
بيقراها والقالب بيحكم بيها على سطور التعليق قبل الرندر. مفيش قاعدة جوّه الكود.

الطريقة متاخدة من مهارة Nuwa (`github.com/alchaincyf/nuwa-skill`، MIT).

## الشكل

| المفتاح | لازم؟ | إيه ده |
|---|---|---|
| `id` | أيوه | اسم قصير يتكتب في `--narrator` وفي `"narrator"` جوّه السكريبت |
| `version` | لا | رقم نسخة الملف |
| `name` | أيوه | اسم مقروء بيطلع في التقرير |
| `language` | أيوه | `ar-EG` مثلًا |
| `register` | لا | وصف المستوى اللغوي |
| `method` | لا | من فين الطريقة دي |
| `evidence` | لا | الكلام الأصلي اللي البروفايل اتبني عليه |
| `invocation` | لا | `when` / `not_for` / `steps`: إمتى يتستعمل وإمتى لأ |
| `mind` | لا | نماذج عقلية وقواعد قرار — الحاجة اللي الكود مابيقيسهاش بس بتوجه اللي بيكتب |
| `expression.rhythm` | أيوه | `max_words_per_line` (مطلوب)، `min_words_per_line`، `max_sentences` |
| `expression.voice` | أيوه | `preferred` (صوت edge-tts)، `allowed`، `rate`، `pause_between_scenes` |
| `expression.captions` | أيوه | `source`: `text` (الكابشن هو `text`) أو `narration` |
| `expression.openers` / `closers` | لا | `values` + `level`: تنبيه لو البداية/النهاية مش من الأشكال دي |
| `expression.vocabulary` | لا | `keep` و`avoid`: كلمات فصحى بتطلع تنبيه |
| `expression.advance` | لا | `require_narration`، `min_new_content_words`، `stopwords` |
| `anti_patterns` | أيوه | قائمة قواعد، كل واحدة `id` و`level` و`why` |
| `boundaries` | أيوه | اللي البروفايل مابيقدرش يقيسه — بيتطبع في التقرير |

## الأنماط المرفوضة

```json
{ "id": "msa_formal", "kind": "regex", "level": "error",
  "detect": ["من الجدير بالذكر", "(?<![ء-ي])يُعد(?![ء-ي])"],
  "message": "فصحى مكتوبة. قولها بالعامية." }
```

- `kind: "regex"` (الافتراضي): كل تعبير في `detect` بيتجرب على السطر؛ أول واحد
  بيتلقط بيطلع ملاحظة بالكلمة نفسها. استعمل `(?<![ء-ي])` و`(?![ء-ي])` عشان
  الكلمة تلتقط كلمة كاملة مش جزء من كلمة تانية.
- `kind: "advance"`: بيقارن سطر `narration` بالكابشن `text`. لو مفيش `narration`
  و`require_narration` صح → خطأ؛ ولو المعلومة الجديدة أقل من `min_new_content_words`
  → خطأ `caption_reading`.
- `level`: `error` بيوقف الرندر، و`warn` بيطبع تنبيه بس.

## إزاي تتأكد إن القالب بيقرا ملفك

`tests/narrator_ignored.sh` بيعدّل نسخة من الملف (يغيّر مصدر الكابشن، يضيف كلمة
لقاعدة، يشيل قاعدة) وبيتأكد إن الناتج بيتغير. لو القالب كان بيتجاهل الملف، الاختبار
ده بيفشل.

## الحدود جزء من الملف

قائمة `boundaries` مش حاشية: التقرير بيطبعها مع كل فحص، عشان اللي بيقرا التقرير
يعرف إن الكود بيقيس الشكل (فصحى، طول، تكرار، حشو) ومابيقيسش لو السطر حلو.
