#!/usr/bin/env bash
# اختبار المقاسات: 9:16 و4:5 و1:1 و16:9، والمقاس من السكريبت، ومقاس غلط.
set -u
ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
. "$ROOT/tests/lib.sh"
cd "$ROOT" || exit 1
D=/tmp/ck_format
rm -rf "$D"; mkdir -p "$D"
RUN=./templates/explainer_ar/run.sh
printf '{"scenes":[{"text":"مشهد للمقاس."},{"text":"مشهد تاني."}]}' > "$D/s.json"

wh() { ffprobe -v error -select_streams v:0 -show_entries stream=width,height \
        -of csv=p=0:s=x "$1" 2>/dev/null; }

for pair in "9:16:1080x1920" "4:5:1080x1350" "1:1:1080x1080" "16:9:1920x1080"; do
  fmt="${pair%:*}"; want="${pair##*:}"
  name=$(echo "$fmt" | tr ':' '_')
  if $RUN "$D/s.json" "$D/$name.mp4" --silent --no-music --total 4 \
        --format "$fmt" >"$D/l_$name" 2>&1; then
    got=$(wh "$D/$name.mp4")
    [ "$got" = "$want" ] && pass "مقاس $fmt -> $got" || fail "مقاس $fmt" "طلع $got"
  else
    fail "مقاس $fmt" "شوف $D/l_$name"
  fi
done

# المقاس من السكريبت
printf '{"format":"1:1","scenes":[{"text":"مشهد مربع."}]}' > "$D/sq.json"
$RUN "$D/sq.json" "$D/sq.mp4" --silent --no-music --total 3 >"$D/l_sq" 2>&1
[ "$(wh "$D/sq.mp4")" = "1080x1080" ] && pass "المقاس من السكريبت (1:1)" ||
  fail "المقاس من السكريبت" "طلع $(wh "$D/sq.mp4")"

# الفلاج بيغلب السكريبت
$RUN "$D/sq.json" "$D/sq2.mp4" --silent --no-music --total 3 --format 16:9 >"$D/l_sq2" 2>&1
[ "$(wh "$D/sq2.mp4")" = "1920x1080" ] && pass "--format بيغلب السكريبت" ||
  fail "--format" "طلع $(wh "$D/sq2.mp4")"

# الكابشن والرقم لسه بيظهروا في 16:9 (مش خارج الكادر)
ffmpeg -v error -y -ss 1.2 -i "$D/16_9.mp4" -frames:v 1 "$D/wide.png"
BRIGHT=$(ffmpeg -hide_banner -i "$D/wide.png" -vf "crop=1920:300:0:780,signalstats,metadata=print" \
  -f null - 2>&1 | sed -n 's/.*YAVG=\([0-9.]*\).*/\1/p' | head -1)
if [ -n "$BRIGHT" ]; then
  awk "BEGIN{exit !($BRIGHT > 12)}" && pass "في 16:9 في محتوى في شريط الكابشن (YAVG $BRIGHT)" ||
    fail "شريط الكابشن 16:9" "الشريط فاضي (YAVG $BRIGHT)"
else
  fail "شريط الكابشن 16:9" "مقدرتش أقيس"
fi

# مقاس مش مدعوم
if $RUN "$D/s.json" "$D/x.mp4" --silent --no-music --format 21:9 >"$D/l_bad" 2>&1; then
  fail "مقاس غلط" "المفروض يفشل"
else
  grep -qi "مش مدعوم\|invalid choice" "$D/l_bad" && pass "مقاس مش مدعوم: رسالة" ||
    fail "مقاس غلط" "رسالة غريبة"
fi

finish
