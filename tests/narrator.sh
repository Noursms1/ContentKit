#!/usr/bin/env bash
# اختبار بروفايل الحكّاء: بيقرا الملف، بيلاقي المخالفات، والقالب بيرفض السطر
# اللي يكسر البروفايل قبل ما يعمل فيديو.
set -u
ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
. "$ROOT/tests/lib.sh"
cd "$ROOT" || exit 1
D=/tmp/ck_narrator
rm -rf "$D"; mkdir -p "$D"
RUN=./templates/explainer_ar/run.sh
P=templates/explainer_ar/profiles/egy-shabi.json
SAMPLE=templates/explainer_ar/samples/script_narrator.json

# --- البروفايل نفسه
if python3 tools/narrator.py check "$SAMPLE" --profile egy-shabi >"$D/good.log" 2>&1; then
  pass "السكريبت النموذجي مطابق للبروفايل"
else
  fail "السكريبت النموذجي" "$(grep -m1 'خطأ' "$D/good.log" || head -1 "$D/good.log")"
fi
grep -q "الحكّاء الشعبي المصري" "$D/good.log" && pass "التقرير بيطبع اسم البروفايل" ||
  fail "اسم البروفايل" "مش في التقرير"
grep -q "حدود البروفايل" "$D/good.log" && pass "التقرير بيطبع الحدود" ||
  fail "الحدود" "مش في التقرير"

# فصحى: خطأ
printf '{"scenes":[{"text":"كابشن","narration":"من الجدير بالذكر أن الأسطى سيد بيفتح دكانه قبل الشمس."}]}' > "$D/msa.json"
if python3 tools/narrator.py check "$D/msa.json" --profile egy-shabi >"$D/msa.log" 2>&1; then
  fail "فصحى" "المفروض يفشل"
else
  grep -q "msa_formal" "$D/msa.log" && pass "فصحى: قاعدة msa_formal" ||
    fail "فصحى" "القاعدة مش في التقرير"
fi

# التعليق = الكابشن: قراءة كابشن
printf '{"scenes":[{"text":"الشغل مش مستعجل","narration":"الشغل مش مستعجل"}]}' > "$D/read.json"
if python3 tools/narrator.py check "$D/read.json" --profile egy-shabi >"$D/read.log" 2>&1; then
  fail "قراءة الكابشن" "المفروض يفشل"
else
  grep -q "caption_reading" "$D/read.log" && pass "التعليق اللي بيقرا الكابشن: مرفوض" ||
    fail "قراءة الكابشن" "القاعدة مش في التقرير"
fi

# سطر طويل
LONG="الراجل فتح محفظته ودفع أكتر من اللي اتقال وساب الباقي على الطرابيزة من غير كلام وقال للغريب خد بالك من الشغل ده"
printf '{"scenes":[{"text":"كابشن","narration":"%s"}]}' "$LONG" > "$D/long.json"
python3 tools/narrator.py check "$D/long.json" --profile egy-shabi >"$D/long.log" 2>&1
grep -q "rhythm" "$D/long.log" && pass "السطر الطويل: قاعدة rhythm" ||
  fail "السطر الطويل" "مش اتلقط"

# كلام عن الصورة
printf '{"scenes":[{"text":"كابشن","narration":"زي ما بنشوف في الصورة، الراجل قاعد على الكرسي وبيفكر."}]}' > "$D/img.json"
python3 tools/narrator.py check "$D/img.json" --profile egy-shabi >"$D/img.log" 2>&1
grep -q "image_talk" "$D/img.log" && pass "الكلام عن الصورة: مرفوض" ||
  fail "الكلام عن الصورة" "مش اتلقط"

# التكرار بالواو مش معلومة جديدة (كان بيفلت من القاعدة)
printf '{"scenes":[{"text":"الغريب دفع زيادة.","narration":"الغريب دفع زيادة، وزيادة كتير."}]}' > "$D/waw.json"
if python3 tools/narrator.py check "$D/waw.json" --profile egy-shabi >"$D/waw.log" 2>&1; then
  fail "التكرار بالواو" "عدّى — واو ملزوقة اتحسبت معلومة جديدة"
else
  grep -q "caption_reading" "$D/waw.log" && pass "«وزيادة» اتحسبت تكرار مش معلومة جديدة" ||
    fail "التكرار بالواو" "اترفض لسبب تاني: $(grep -m1 خطأ "$D/waw.log")"
fi

# معلومة مالهاش مصدر: تترفض وباسم الكلمة
printf '{"scenes":[{"text":"الأسطى سيد بيفتح دكانه.","narration":"الأسطى سيد فتح دكانه سنة ١٩٤٨ وكان عنده تلات ولاد."}]}' > "$D/inv.json"
if python3 tools/narrator.py check "$D/inv.json" --profile egy-shabi >"$D/inv.log" 2>&1; then
  fail "معلومة بلا مصدر" "عدّت — الحكّاء بيخترع"
else
  grep -q "unsourced_fact" "$D/inv.log" && pass "معلومة بلا مصدر: مرفوضة" ||
    fail "معلومة بلا مصدر" "القاعدة مش في التقرير"
  grep -q "بلا مصدر: .*ولاد" "$D/inv.log" && pass "الرفض بيسمّي الكلمة اللي بلا مصدر" ||
    fail "اسم الكلمة" "الرسالة مش بتسمّي الكلمة"
fi

# نفس السطر ومعه facts: مقبول
printf '{"scenes":[{"text":"الأسطى سيد بيفتح دكانه.","narration":"الأسطى سيد فتح دكانه سنة ١٩٤٨ وكان عنده تلات ولاد.","facts":["الأسطى سيد فتح دكانه سنة ١٩٤٨ وكان عنده تلات ولاد."]}]}' > "$D/src.json"
if python3 tools/narrator.py check "$D/src.json" --profile egy-shabi >"$D/src.log" 2>&1; then
  pass "المعلومة اللي ليها مصدر في facts: مقبولة"
else
  fail "معلومة بمصدر" "اترفضت: $(grep -m1 خطأ "$D/src.log")"
fi

# --- القالب بيرفض قبل الرندر
cat > "$D/bad.json" <<'JSON'
{"narrator":"egy-shabi","scenes":[
 {"text":"الأسطى سيد بيفتح الدكان.","narration":"من الجدير بالذكر أن الأسطى سيد بيفتح دكانه قبل الشمس كل يوم من أربعين سنة."},
 {"text":"الشغل مش مستعجل.","narration":"الراجل ده مش بيسرّع، ويقول إن الخياطة في دقيقة بتفكّ في شهر."},
 {"text":"والدكان لسه فاتح.","narration":"وعشان كده الدكان لسه فاتح، والدرس في الشغل مش في الفلوس."}
]}
JSON
if $RUN "$D/bad.json" "$D/bad.mp4" --silent --no-music --image-source drawn >"$D/bad.log" 2>&1; then
  fail "القالب بيرفض الفصحى" "طلع فيديو"
else
  grep -q "مش مطابق لبروفايل الحكّاء" "$D/bad.log" && pass "القالب بيرفض: رسالة عربية" ||
    fail "القالب بيرفض" "رسالة غريبة: $(head -1 "$D/bad.log")"
  grep -q "msa_formal" "$D/bad.log" && pass "الرسالة بتسمّي القاعدة" ||
    fail "اسم القاعدة" "مش في الرسالة"
fi
[ -f "$D/bad.mp4" ] && fail "مفيش فيديو للغلط" "الفيديو اتعمل رغم الرفض" ||
  pass "مفيش فيديو اتعمل"

grep -q "Traceback" "$D/bad.log" && fail "مفيش stack trace" "فيه Traceback" ||
  pass "مفيش stack trace"

# القالب بيرفض الاختراع قبل الرندر
printf '{"narrator":"egy-shabi","scenes":[{"text":"الأسطى سيد بيفتح دكانه.","narration":"الأسطى سيد فتح دكانه سنة ١٩٤٨ وكان عنده تلات ولاد."},{"text":"الشغل مش مستعجل.","narration":"الراجل ده مش بيسرّع، ويقول إن الخياطة في دقيقة بتفكّ في شهر."}]}' > "$D/inv2.json"
if $RUN "$D/inv2.json" "$D/inv2.mp4" --silent --no-music --image-source drawn >"$D/inv2.log" 2>&1; then
  fail "القالب بيرفض الاختراع" "طلع فيديو"
else
  grep -q "unsourced_fact" "$D/inv2.log" && pass "القالب بيرفض المعلومة بلا مصدر" ||
    fail "القالب بيرفض الاختراع" "رسالة غريبة: $(head -1 "$D/inv2.log")"
fi

# --- سكريبت فيه narration ومفيش بروفايل
printf '{"scenes":[{"text":"كابشن","narration":"سطر الحكّاء"}]}' > "$D/noprof.json"
if $RUN "$D/noprof.json" "$D/np.mp4" --silent --no-music --image-source drawn >"$D/np.log" 2>&1; then
  fail "narration بدون بروفايل" "المفروض يفشل"
else
  grep -q "مفيش بروفايل حكّاء" "$D/np.log" && pass "narration بدون بروفايل: مرفوض" ||
    fail "narration بدون بروفايل" "رسالة غريبة"
fi

# --- بروفايل مش موجود
if python3 tools/narrator.py check "$SAMPLE" --profile nope-xyz >"$D/none.log" 2>&1; then
  fail "بروفايل مش موجود" "المفروض يفشل"
else
  grep -q "مفيش بروفايل حكّاء" "$D/none.log" && pass "بروفايل مش موجود: رسالة عربية" ||
    fail "بروفايل مش موجود" "رسالة غريبة"
fi

# --- بروفايل مكسور: ريجيكس غلط
python3 - "$P" "$D/broken.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
[ap for ap in d["anti_patterns"] if ap["id"] == "msa_formal"][0]["detect"] = ["(غير مقفول"]
json.dump(d, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False)
PY
if python3 tools/narrator.py check "$SAMPLE" --profile "$D/broken.json" >"$D/broken.log" 2>&1; then
  fail "بروفايل مكسور" "المفروض يفشل"
else
  grep -q "تعبير نمطي غلط" "$D/broken.log" && pass "بروفايل مكسور: رسالة عربية" ||
    fail "بروفايل مكسور" "رسالة غريبة: $(head -1 "$D/broken.log")"
fi

# --- --narrator-report من غير رندر
if $RUN "$D/bad.json" "$D/r.mp4" --narrator-report >"$D/rep.log" 2>&1; then
  pass "--narrator-report بيشتغل على سكريبت فيه أخطاء"
else
  fail "--narrator-report" "فشل: $(tail -1 "$D/rep.log")"
fi
grep -q "النتيجة:" "$D/rep.log" && pass "التقرير فيه نتيجة" || fail "نتيجة التقرير" "مش موجودة"
[ -f "$D/r.mp4" ] && fail "--narrator-report بيرندر" "عمل فيديو" ||
  pass "--narrator-report مابيعملش فيديو"

finish
