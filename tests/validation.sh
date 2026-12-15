#!/usr/bin/env bash
# اختبار التحقق: السكريبت الغلط لازم يطلع رسالة عربية واضحة من غير stack trace.
set -u
ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
. "$ROOT/tests/lib.sh"
cd "$ROOT" || exit 1
D=/tmp/ck_validation
rm -rf "$D"; mkdir -p "$D"
RUN=./templates/explainer_ar/run.sh
OUT="$D/out.mp4"

printf '{"scenes":[{"text":"تمام"},{"text":"باقي"}\n' > "$D/badjson.json"
printf '{"scenes":[{"text":"أول"},{"text":"   "}]}' > "$D/empty.json"
printf '{"scenes":[{"text":"أول","shot":"drone shot"}]}' > "$D/shot.json"
printf '{"scenes":[{"text":"أول","cast":["door"]}],"characters":{"man":{"look":"راجل"}}}' > "$D/cast.json"
printf '{"scenes":[{"text":"أول","image":"nope.jpg"}]}' > "$D/img.json"
printf '{"scenes":[]}' > "$D/none.json"
printf '{"scenes":[{"text":"أول","motion":"spin"}]}' > "$D/motion.json"

# check اسم_الملف الكلمة_المتوقعة
check() {
  local name="$1" want="$2" log="$D/$1.log"
  if $RUN "$D/$name.json" "$OUT" --silent --no-music >"$log" 2>&1; then
    fail "تحقق $name" "المفروض يفشل وطلع فيديو"
    return
  fi
  if grep -q "$want" "$log"; then
    pass "تحقق $name: $(head -1 "$log")"
  else
    fail "تحقق $name" "الرسالة مش فيها \"$want\" — شوف $log"
  fi
  grep -q "Traceback" "$log" && fail "تحقق $name: stack trace" "فيه Traceback في $log"
  return 0
}

check badjson "مش JSON سليم"
check empty "المشهد 2 من 2"
check shot "نوع اللقطة"
check cast "مش موجودة في characters"
check img "مفيش صورة"
check none "فاضية"
check motion "حركة"

# ملف مش موجود أصلاً
if $RUN "$D/nothing.json" "$OUT" --silent --no-music >"$D/missing.log" 2>&1; then
  fail "ملف مش موجود" "المفروض يفشل"
else
  grep -q "مفيش ملف السكريبت" "$D/missing.log" &&
    pass "ملف مش موجود: رسالة عربية" || fail "ملف مش موجود" "رسالة غريبة"
fi

# مجلد صوت ناقص مشهد
mkdir -p "$D/audio"
ffmpeg -v error -y -f lavfi -i "sine=f=300:d=1" -ar 48000 -ac 1 "$D/audio/s01.wav"
printf '{"scenes":[{"text":"أول"},{"text":"تاني"}]}' > "$D/two.json"
if $RUN "$D/two.json" "$OUT" --audio-dir "$D/audio" --no-music >"$D/audio.log" 2>&1; then
  fail "صوت ناقص" "المفروض يفشل"
else
  grep -q "مفيش ملف صوت للمشهد 2" "$D/audio.log" &&
    pass "صوت ناقص: رسالة عربية برقم المشهد" || fail "صوت ناقص" "رسالة غريبة"
fi

# مفيش stack trace في أي حالة
if grep -l "Traceback" "$D"/*.log >/dev/null 2>&1; then
  fail "مفيش stack trace" "فيه Traceback في: $(grep -l Traceback "$D"/*.log | tr '\n' ' ')"
else
  pass "مفيش stack trace في أي حالة"
fi

finish
