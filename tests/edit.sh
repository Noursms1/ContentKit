#!/usr/bin/env bash
# اختبار المونتاج التلقائي: الفاصل بين المشاهد بيتحدد من وقفة الكلام المقاسة،
# والانتقال بينهم بيتغير حسب طول الوقفة — بدل فاصل وانتقال ثابتين.
set -u
ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
. "$ROOT/tests/lib.sh"
cd "$ROOT" || exit 1
D=/tmp/ck_edit
rm -rf "$D"; mkdir -p "$D/audio"
RUN=./templates/explainer_ar/run.sh

# ٣ مقاطع: وقفة قصيرة، وقفة طويلة، بدون وقفة
ffmpeg -v error -y -f lavfi -i "sine=f=440:d=1.2" -af "apad=pad_dur=0.04" -ar 48000 -ac 1 "$D/audio/s01.wav"
ffmpeg -v error -y -f lavfi -i "sine=f=520:d=1.2" -af "apad=pad_dur=0.85" -ar 48000 -ac 1 "$D/audio/s02.wav"
ffmpeg -v error -y -f lavfi -i "sine=f=600:d=1.2" -ar 48000 -ac 1 "$D/audio/s03.wav"
printf '{"scenes":[{"text":"أول مشهد."},{"text":"تاني مشهد."},{"text":"تالت مشهد."}]}' > "$D/s.json"

if $RUN "$D/s.json" "$D/auto.mp4" --audio-dir "$D/audio" --auto-edit >"$D/log" 2>&1; then
  pass "رندر بمونتاج تلقائي"
else
  fail "رندر بمونتاج تلقائي" "شوف $D/log"; tail -5 "$D/log"
fi

LINE=$(grep "مونتاج تلقائي — الوقفات" "$D/log" | head -1)
if [ -z "$LINE" ]; then
  fail "قياس الوقفات" "مفيش سطر وقفات في اللوج"
else
  pass "قياس الوقفات: ${LINE#*— }"
  # أول وقفة قصيرة (بتتقص لأقل حاجة ٠٫١٢) والتانية طويلة (٠٫٨٥)
  G1=$(echo "$LINE" | sed 's/.*الوقفات المقاسة: //' | awk -F'، ' '{print $1}' | sed 's/s//')
  G2=$(echo "$LINE" | awk -F'، ' '{print $2}' | sed 's/s//')
  near "$G1" 0.12 0.02 && pass "الوقفة القصيرة بقت فاصل ${G1}s" ||
    fail "الوقفة القصيرة" "الفاصل ${G1}s بدل ٠٫١٢"
  # ٠٫٨٥ سكوت في الأصل − ٠٫١٢ اللي trim_silence بيسيبه = ٠٫٧٣
  near "$G2" 0.73 0.05 && pass "الوقفة الطويلة بقت فاصل ${G2}s" ||
    fail "الوقفة الطويلة" "الفاصل ${G2}s بدل ٠٫٧٣"
fi

# الانتقالات لازم تختلف: قصيرة عند الوقفة القصيرة، طويلة عند الطويلة
TLINE=$(grep "انتقالات تلقائية" "$D/log" | head -1)
if [ -z "$TLINE" ]; then
  fail "انتقالات متغيرة" "مفيش سطر انتقالات"
else
  echo "$TLINE" | grep -q "0.12s" && echo "$TLINE" | grep -q "0.45s" &&
    pass "الانتقال بيتغير حسب الوقفة: ${TLINE#*: }" ||
    fail "انتقالات متغيرة" "كلها زي بعض: ${TLINE#*: }"
fi
# بداية الفيديو من الأسود ونهايته لأسود: انتقالات مختلفة عن الوسط
if echo "$TLINE" | grep -q "بداية من الأسود 0.40s" &&
   echo "$TLINE" | grep -q "نهاية لأسود 0.60s"; then
  pass "بداية من الأسود ونهاية لأسود"
else
  fail "بداية/نهاية" "مش موجودين في اللوج"
fi

# المدة الكلية = الكلام المقصوص + الفواصل المقاسة
if [ -f "$D/auto.mp4" ]; then
  L=$(d "$D/auto.mp4")
  # ٣ × ١٫٢ كلام + ٠٫١٢ + ٠٫٧٣ فواصل + ٠٫٢ هامش القص = ٤٫٦٥
  near "$L" 4.48 0.3 && pass "مدة المونتاج التلقائي ${L}s (الكلام + الوقفات المقاسة)" ||
    fail "مدة المونتاج التلقائي" "${L}s بدل ٤٫٥٧"
fi

# من غير --auto-edit: الفاصل الثابت زي ما كان
if $RUN "$D/s.json" "$D/plain.mp4" --audio-dir "$D/audio" >"$D/log_plain" 2>&1; then
  grep -q "مونتاج تلقائي" "$D/log_plain" &&
    fail "الافتراضي" "المونتاج التلقائي شغال من غير ما يتطلب" ||
    pass "المونتاج التلقائي اختياري (--auto-edit)"
  L2=$(d "$D/plain.mp4")
  near "$L2" 4.50 0.3 && pass "الافتراضي بفاصل ثابت ٠٫٣٥ (${L2}s)" ||
    fail "الافتراضي" "${L2}s بدل ٤٫٥٠"
else
  fail "رندر افتراضي" "فشل"
fi

finish
