#!/usr/bin/env bash
# اختبار التشكيل: النص المشكول بيتحفظ زي ما هو، والقاموس بيستبدل، والتغطية بتتحسب.
set -u
ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
. "$ROOT/tests/lib.sh"
cd "$ROOT" || exit 1
D=/tmp/ck_tashkeel
rm -rf "$D"; mkdir -p "$D"

# نص مشكول بالكامل: ١٠٠٪
printf 'كَتَبَ الأُسْطَى الدَّرْسَ.\n' > "$D/voc.txt"
OUT=$(python3 tools/tashkeel.py check "$D/voc.txt")
echo "$OUT" | grep -q "100%" && pass "نص مشكول: تغطية ١٠٠٪" ||
  fail "نص مشكول" "$(echo "$OUT" | head -1)"

# نص من غير تشكيل: ٠٪ وكلمات الخطر بتتسرد
printf 'كتب الاستاذ الدرس.\n' > "$D/bare.txt"
OUT=$(python3 tools/tashkeel.py check "$D/bare.txt")
echo "$OUT" | grep -q "0%" && pass "نص من غير تشكيل: ٠٪" ||
  fail "نص من غير تشكيل" "$(echo "$OUT" | head -1)"
echo "$OUT" | grep -q "خطر نطق" && pass "بيسرد الكلمات اللي فيها خطر" ||
  fail "قائمة الخطر" "مش موجودة"

# القاموس بيرفع التغطية
cat > "$D/lex.json" <<'JSON'
{"كتب": "كَتَبَ", "الاستاذ": "الأُسْتَاذ"}
JSON
OUT=$(python3 tools/tashkeel.py check "$D/bare.txt" --lexicon "$D/lex.json")
echo "$OUT" | grep -q "2 استبدال" && pass "القاموس بيستبدل كلمتين" ||
  fail "القاموس" "$(echo "$OUT" | head -2 | tr '\n' ' ')"
echo "$OUT" | grep -q "67%" && pass "التغطية بقت ٦٧٪ بعد القاموس (٢ من ٣)" ||
  fail "تغطية القاموس" "$(echo "$OUT" | tail -2 | tr '\n' ' ')"

# النص المشكول مايتغيّرش لو القاموس فيه نفس الكلمة من غير تشكيل
printf '{"scenes":[{"text":"كتب الدرس."}]}' > "$D/s.json"
python3 tools/tashkeel.py check "$D/s.json" --lexicon "$D/lex.json" | grep -q "1 استبدال" &&
  pass "بيشتغل على ملف سكريبت JSON" || fail "سكريبت JSON" "مفيش استبدال"

# قاموس غلط
printf 'مش JSON' > "$D/bad.json"
if python3 tools/tashkeel.py check "$D/bare.txt" --lexicon "$D/bad.json" >"$D/l1" 2>&1; then
  fail "قاموس غلط" "المفروض يفشل"
else
  grep -q "مش JSON سليم" "$D/l1" && pass "قاموس غلط: رسالة عربية" || fail "قاموس غلط" "رسالة غريبة"
fi

# تقرير من القالب نفسه
RUN=./templates/explainer_ar/run.sh
$RUN "$D/s.json" "$D/o.mp4" --tashkeel-report >"$D/l2" 2>&1
grep -q "تقرير التشكيل" "$D/l2" && pass "القالب بيطبع تقرير التشكيل" ||
  fail "تقرير القالب" "$(head -2 "$D/l2" | tr '\n' ' ')"

# قاموس مش موجود
if $RUN "$D/s.json" "$D/o.mp4" --lexicon "$D/nope.json" --tashkeel-report >"$D/l3" 2>&1; then
  fail "قاموس مش موجود" "المفروض يفشل"
else
  grep -q "مفيش ملف قاموس" "$D/l3" && pass "قاموس مش موجود: رسالة عربية" ||
    fail "قاموس مش موجود" "رسالة غريبة"
fi

finish
