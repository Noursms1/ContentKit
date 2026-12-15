#!/usr/bin/env bash
# اختبار الموسيقى: التوليد بيشتغل، والـducking بينزّل الموسيقى وقت الكلام فعلًا.
set -u
ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
. "$ROOT/tests/lib.sh"
cd "$ROOT" || exit 1
D=/tmp/ck_music
rm -rf "$D"; mkdir -p "$D/audio"
RUN=./templates/explainer_ar/run.sh

# ١) توليد النغمات: مفيش ملفات لطرف تالت، وكلها بتتولد بأمر واحد
if bash tools/make_music.sh "$D/beds" calm warm pulse >"$D/gen.log" 2>&1; then
  pass "توليد الموسيقى (٣ نغمات)"
else
  fail "توليد الموسيقى" "شوف $D/gen.log"; tail -3 "$D/gen.log"
fi
for n in calm warm pulse; do
  f="$D/beds/bed-$n.wav"
  if [ -f "$f" ]; then
    L=$(d "$f")
    near "$L" 120 0.3 && pass "bed-$n.wav مدته ١٢٠ ث" || fail "bed-$n" "مدته ${L}s"
  else
    fail "bed-$n" "الملف مش موجود"
  fi
done

# ٢) الرندر: كلام (نغمات مكان التعليق) + موسيقى + فاصل واضح
ffmpeg -v error -y -f lavfi -i "sine=f=300:d=2.4" -ar 48000 -ac 1 "$D/audio/s01.wav"
ffmpeg -v error -y -f lavfi -i "sine=f=420:d=2.4" -ar 48000 -ac 1 "$D/audio/s02.wav"
printf '{"scenes":[{"text":"المشهد الأول بيسأل سؤال."},{"text":"المشهد التاني بيرد عليه."}]}' \
  > "$D/s.json"

if $RUN "$D/s.json" "$D/out.mp4" --audio-dir "$D/audio" --music calm --gap 1.5 \
      --keep >"$D/log" 2>&1; then
  pass "رندر بموسيقى + تعليق"
else
  fail "رندر بموسيقى" "شوف $D/log"; tail -5 "$D/log"
fi

W=$(workdir "$D/log")
if [ -n "$W" ] && [ -f "$W/music_ducked.wav" ]; then
  pass "مسار الموسيقى بعد الـducking موجود ($W/music_ducked.wav)"
  VOICE=$(vol "$W/music_ducked.wav" 1.0 1.0)   # جوه المشهد الأول: كلام
  GAP=$(vol "$W/music_ducked.wav" 2.7 0.8)     # الفاصل بين المشهدين: مفيش كلام
  if [ -n "$VOICE" ] && [ -n "$GAP" ]; then
    DUCK=$(awk "BEGIN{printf \"%.1f\", $GAP - $VOICE}")
    awk "BEGIN{exit !($DUCK >= 6)}" &&
      pass "الموسيقى بتنزل وقت الكلام ${DUCK}dB (${VOICE}dB كلام / ${GAP}dB فاصل)" ||
      fail "ducking" "الفرق ${DUCK}dB بس، المفروض ٦ على الأقل"
  else
    fail "ducking" "مقدرتش أقيس مستوى الموسيقى"
  fi
else
  fail "مسار الموسيقى بعد الـducking" "مش موجود — شوف $D/log"
fi

# ٣) --no-music: مفيش موسيقى خالص
if $RUN "$D/s.json" "$D/nm.mp4" --audio-dir "$D/audio" --no-music --keep >"$D/log_nm" 2>&1; then
  W2=$(workdir "$D/log_nm")
  [ -f "$W2/music_ducked.wav" ] && fail "--no-music" "لسه بيعمل موسيقى" ||
    pass "--no-music: مفيش موسيقى"
else
  fail "--no-music" "الرندر فشل"
fi

# ٤) مسار موسيقى مش موجود: رسالة عربية
if $RUN "$D/s.json" "$D/bad.mp4" --music "$D/nope.wav" --silent >"$D/log_bad" 2>&1; then
  fail "موسيقى مش موجودة" "المفروض يفشل"
else
  grep -q "مفيش ملف موسيقى" "$D/log_bad" && pass "موسيقى مش موجودة: رسالة عربية" ||
    fail "موسيقى مش موجودة" "رسالة غريبة"
fi

finish
