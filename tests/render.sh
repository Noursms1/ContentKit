#!/usr/bin/env bash
# اختبار رندر كامل: صورة + حركة parallax + رقم في الركن + موسيقى + ترجمة.
set -u
ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
. "$ROOT/tests/lib.sh"
cd "$ROOT" || exit 1
D=/tmp/ck_render
rm -rf "$D"; mkdir -p "$D"
RUN=./templates/explainer_ar/run.sh
SAMPLES=templates/explainer_ar/samples

cat > "$D/s.json" <<JSON
{"scenes":[
  {"text":"مشهد بصورة.","image":"$ROOT/$SAMPLES/sample_coffee.jpg",
   "motion":"parallax","number_style":"corner"},
  {"text":"مشهد تاني.","image":"$ROOT/$SAMPLES/sample_street.jpg",
   "motion":"push_in","number_style":"corner"},
  {"text":"مشهد بدون صورة."}
]}
JSON

if $RUN "$D/s.json" "$D/out.mp4" --silent --total 8 --music warm --keep >"$D/log" 2>&1; then
  pass "رندر كامل: ٣ مشاهد + صور + موسيقى"
else
  fail "رندر كامل" "شوف $D/log"; tail -6 "$D/log"
fi

V=$(d "$D/out.mp4" 2>/dev/null || echo 0)
near "$V" 8 0.5 && pass "المدة ${V}s (--total 8)" || fail "المدة" "طلعت ${V}s"

WH=$(ffprobe -v error -select_streams v:0 -show_entries stream=width,height \
      -of csv=p=0:s=x "$D/out.mp4" 2>/dev/null)
[ "$WH" = "1080x1920" ] && pass "المقاس 1080x1920" || fail "المقاس" "طلع $WH"

ffprobe -v error -select_streams a:0 -show_entries stream=codec_name \
  -of csv=p=0 "$D/out.mp4" 2>/dev/null | grep -q aac &&
  pass "مسار صوت AAC موجود" || fail "مسار الصوت" "مفيش صوت"

[ -s "$D/out.srt" ] && pass "ملف الترجمة جنب الفيديو" || fail "الترجمة" "مفيش ملف"

W=$(workdir "$D/log")
[ -n "$W" ] && [ -d "$W" ] && pass "ملفات الشغل محفوظة مع --keep" ||
  fail "--keep" "مسار الشغل مش موجود"

# مشهد الـparallax لازم يطلع مقطع، مش يفشل
ls "$W"/seg0*.mp4 >/dev/null 2>&1 && pass "مقاطع المشاهد اتولدت ($(ls "$W"/seg0*.mp4 | wc -l))" ||
  fail "مقاطع المشاهد" "مفيش مقاطع في $W"

finish
