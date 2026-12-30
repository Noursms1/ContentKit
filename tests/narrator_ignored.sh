#!/usr/bin/env bash
# اختبار: القالب بيقرا ملف البروفايل فعلاً، مش بس بيقول إنه بيقراه.
# كل حالة هنا بتغيّر ملف البروفايل وبتشوف الناتج بيتغير معاه — لو القالب كان
# بيتجاهل الملف، الحالات دي كلها هتطلع زي بعض.
set -u
ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
. "$ROOT/tests/lib.sh"
cd "$ROOT" || exit 1
D=/tmp/ck_narrator_ignored
rm -rf "$D"; mkdir -p "$D"
RUN=./templates/explainer_ar/run.sh
P=templates/explainer_ar/profiles/egy-shabi.json
FAST="--silent --no-music --image-source drawn --encode-preset veryfast"

cat > "$D/s.json" <<'JSON'
{"narrator":"egy-shabi","scenes":[
 {"text":"كابشن أول","narration":"في يوم من الأيام كان في راجل اسمه سيد، عنده دكان صغير.",
  "facts":["في يوم من الأيام كان في راجل اسمه سيد، عنده دكان صغير."]},
 {"text":"كابشن تاني","narration":"الراجل ده شغال من أربعين سنة، وبيدفع إيجار الدكان من جيبه.",
  "facts":["الراجل ده شغال من أربعين سنة، وبيدفع إيجار الدكان من جيبه."]},
 {"text":"كابشن تالت","narration":"وعشان كده الدكان لسه فاتح، والدرس مش في الفلوس.",
  "facts":["الدكان لسه فاتح، والدرس مش في الفلوس."]}
]}
JSON

# 1) البروفايل الأصلي: الكابشن من "text"
$RUN "$D/s.json" "$D/a.mp4" $FAST >"$D/a.log" 2>&1
if grep -q "كابشن أول" "$D/a.srt" 2>/dev/null; then
  pass "الكابشن جاي من \"text\" زي ما البروفايل بيقول"
else
  fail "مصدر الكابشن" "الكابشن مش في الترجمة — شوف $D/a.log"
fi
grep -q "في يوم من الأيام" "$D/a.srt" 2>/dev/null &&
  fail "التعليق مش على الشاشة" "سطر الحكّاء اتحرق في الترجمة" ||
  pass "سطر الحكّاء مش على الشاشة (بس بيتقال)"

# 2) نسخة من البروفايل بتقول الكابشن من "narration": الترجمة لازم تتغير
python3 - "$P" "$D/narr-caps.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
d["expression"]["captions"]["source"] = "narration"
d["name"] = "حكّاء الاختبار"
json.dump(d, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False)
PY
$RUN "$D/s.json" "$D/b.mp4" $FAST --narrator "$D/narr-caps.json" >"$D/b.log" 2>&1
if grep -q "في يوم من الأيام" "$D/b.srt" 2>/dev/null; then
  pass "تغيير captions.source في الملف غيّر الترجمة"
else
  fail "captions.source" "الترجمة ماغيرتش — البروفايل بيتجاهل؟ شوف $D/b.log"
fi
grep -q "حكّاء الاختبار" "$D/b.log" && pass "الاسم اتقرا من الملف المعدّل" ||
  fail "اسم البروفايل" "الاسم القديم لسه بيطلع"

# 3) كلمة مضافة لقاعدة في الملف: نفس السكريبت يبقى مرفوض
python3 - "$P" "$D/strict.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
[ap for ap in d["anti_patterns"] if ap["id"] == "msa_formal"][0]["detect"].append("(?<![ء-ي])دكان(?![ء-ي])")
json.dump(d, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False)
PY
if $RUN "$D/s.json" "$D/c.mp4" $FAST --narrator "$D/strict.json" >"$D/c.log" 2>&1; then
  fail "قاعدة مضافة" "الرندر عدّى رغم القاعدة الجديدة — البروفايل بيتجاهل"
else
  grep -q "msa_formal" "$D/c.log" && pass "قاعدة مضافة في الملف رفضت السكريبت" ||
    fail "قاعدة مضافة" "اترفض لسبب تاني: $(head -1 "$D/c.log")"
fi

# 4) قاعدة مشيلة من الملف: سكريبت فصحى كان مرفوض يبقى مقبول
cat > "$D/msa.json" <<'JSON'
{"narrator":"egy-shabi","scenes":[
 {"text":"الأسطى سيد بيفتح الدكان.","narration":"من الجدير بالذكر أن الأسطى سيد بيفتح دكانه قبل الشمس كل يوم من أربعين سنة.",
  "facts":["الأسطى سيد بيفتح دكانه قبل الشمس كل يوم من أربعين سنة."]},
 {"text":"الشغل مش مستعجل.","narration":"الراجل ده مش بيسرّع، ويقول إن الخياطة في دقيقة بتفكّ في شهر.",
  "facts":["الراجل ده مش بيسرّع، ويقول إن الخياطة في دقيقة بتفكّ في شهر."]},
 {"text":"والدكان لسه فاتح.","narration":"وعشان كده الدكان لسه فاتح، والدرس في الشغل مش في الفلوس.",
  "facts":["الدكان لسه فاتح، والدرس في الشغل مش في الفلوس."]}
]}
JSON
if $RUN "$D/msa.json" "$D/d.mp4" $FAST >"$D/d.log" 2>&1; then
  fail "الفصحى بالبروفايل الأصلي" "عدّت — المفروض تترفض"
else
  pass "الفصحى بالبروفايل الأصلي: مرفوضة"
fi
python3 - "$P" "$D/no-msa.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
d["anti_patterns"] = [ap for ap in d["anti_patterns"] if ap["id"] != "msa_formal"]
json.dump(d, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False)
PY
$RUN "$D/msa.json" "$D/e.mp4" $FAST --validate-only --narrator "$D/no-msa.json" >"$D/e.log" 2>&1
if grep -q "msa_formal" "$D/e.log"; then
  fail "شيل القاعدة" "msa_formal لسه بيطلع — القاعدة مش من الملف"
else
  pass "شيل قاعدة msa_formal من الملف: مابقتش بتطلع"
fi
grep -q "msa_formal" "$D/d.log" && pass "ونفس القاعدة بتطلع بالبروفايل الأصلي" ||
  fail "القاعدة الأصلية" "msa_formal مش في سجل البروفايل الأصلي"

# 5) قاعدة المصدر من الملف: شيلها من نسخة، والسطر المخترع يعدّي
cat > "$D/inv.json" <<'JSON'
{"narrator":"egy-shabi","scenes":[
 {"text":"الأسطى سيد بيفتح دكانه.","narration":"الأسطى سيد فتح دكانه سنة ١٩٤٨ وكان عنده تلات ولاد."},
 {"text":"الشغل مش مستعجل.","narration":"الراجل ده مش بيسرّع، ويقول إن الخياطة في دقيقة بتفكّ في شهر."}
]}
JSON
$RUN "$D/inv.json" "$D/g.mp4" $FAST --validate-only >"$D/g.log" 2>&1 &&
  fail "المصدر بالبروفايل الأصلي" "الفحص عدّى الاختراع" ||
  pass "المصدر بالبروفايل الأصلي: الاختراع مرفوض"
python3 - "$P" "$D/no-source.json" <<'PYSRC'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
d["anti_patterns"] = [ap for ap in d["anti_patterns"] if ap["id"] != "unsourced_fact"]
json.dump(d, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False)
PYSRC
$RUN "$D/inv.json" "$D/h.mp4" $FAST --validate-only --narrator "$D/no-source.json" >"$D/h.log" 2>&1 &&
  pass "شيل قاعدة المصدر من الملف خلّى نفس السطر يعدّي" ||
  fail "شيل قاعدة المصدر" "لسه مرفوض: $(head -1 "$D/h.log")"

# 6) البروفايل بيحدد الوقفة والسرعة اللي القالب بيستخدمها
python3 - "$P" "$D/slow.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
d["expression"]["voice"]["pause_between_scenes"] = 0.9
d["expression"]["voice"]["rate"] = "+25%"
json.dump(d, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False)
PY
$RUN "$D/s.json" "$D/f.mp4" $FAST --narrator "$D/slow.json" --validate-only >"$D/f.log" 2>&1
grep -q "وقفة 0.90s" "$D/f.log" && pass "وقفة المشاهد جاية من الملف" ||
  fail "وقفة المشاهد" "الملف مش مؤثر: $(grep -c 'وقفة' "$D/f.log")"
grep -q "سرعة +25%" "$D/f.log" && pass "سرعة الصوت جاية من الملف" ||
  fail "سرعة الصوت" "الملف مش مؤثر"

finish
