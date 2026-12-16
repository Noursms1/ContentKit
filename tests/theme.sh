#!/usr/bin/env bash
# اختبار الثيمات: night وpaper وثيم من ملف (بشعار)، وثيم غلط برسالة عربية.
set -u
ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
. "$ROOT/tests/lib.sh"
cd "$ROOT" || exit 1
D=/tmp/ck_theme
rm -rf "$D"; mkdir -p "$D"
RUN=./templates/explainer_ar/run.sh
FAST="--silent --no-music --total 4"

printf '{"scenes":[{"text":"مشهد للثيم."},{"text":"مشهد تاني."}]}' > "$D/s.json"
ffmpeg -v error -y -f lavfi -i "color=c=0xF0B43C@0.9:s=200x200,format=rgba" \
  -frames:v 1 "$D/logo.png"

cat > "$D/theme.json" <<JSON
{"name":"client","accent":"0xE4572E","accent2":"0x17BEBB","text":"0xFFFFFF",
 "bg0":[12,18,32],"bg1":[40,20,60],"gap":"0x0C1220",
 "logo":"$D/logo.png","logo_size":0.14,"logo_corner":"tr",
 "sub_size":72,"sub_margin_v":260}
JSON

if $RUN "$D/s.json" "$D/night.mp4" $FAST >"$D/l1" 2>&1; then
  grep -q "الثيم: night" "$D/l1" && pass "الثيم الافتراضي night" || fail "night" "الاسم مش في اللوج"
else fail "night" "شوف $D/l1"; fi

if $RUN "$D/s.json" "$D/paper.mp4" $FAST --theme paper >"$D/l2" 2>&1; then
  grep -q "الثيم: paper" "$D/l2" && pass "--theme paper" || fail "paper" "الاسم مش في اللوج"
else fail "paper" "شوف $D/l2"; fi

if $RUN "$D/s.json" "$D/client.mp4" $FAST --theme "$D/theme.json" >"$D/l3" 2>&1; then
  grep -q "الثيم: client" "$D/l3" && pass "ثيم من ملف JSON" || fail "ثيم ملف" "الاسم مش في اللوج"
  grep -q "شعار:" "$D/l3" && pass "الشعار اتحط" || fail "الشعار" "مفيش سطر شعار"
else fail "ثيم ملف" "شوف $D/l3"; fi

# الثيم جوّه السكريبت نفسه
printf '{"theme":{"name":"inline","accent":"0x17BEBB"},"scenes":[{"text":"مشهد."}]}' > "$D/inline.json"
if $RUN "$D/inline.json" "$D/inline.mp4" $FAST >"$D/l4" 2>&1; then
  grep -q "الثيم: inline" "$D/l4" && pass "ثيم جوّه السكريبت" || fail "ثيم inline" "الاسم مش في اللوج"
else fail "ثيم inline" "شوف $D/l4"; fi

# ثيم غلط
if $RUN "$D/s.json" "$D/x.mp4" $FAST --theme nope >"$D/l5" 2>&1; then
  fail "ثيم مش موجود" "المفروض يفشل"
else
  grep -q "مفيش ثيم بالاسم" "$D/l5" && pass "ثيم مش موجود: رسالة عربية" ||
    fail "ثيم مش موجود" "رسالة غريبة"
fi

# الشعار مش موجود
printf '{"theme":{"logo":"nope.png"},"scenes":[{"text":"مشهد."}]}' > "$D/badlogo.json"
if $RUN "$D/badlogo.json" "$D/y.mp4" $FAST >"$D/l6" 2>&1; then
  fail "شعار مش موجود" "المفروض يفشل"
else
  grep -q "مفيش صورة شعار" "$D/l6" && pass "شعار مش موجود: رسالة عربية" ||
    fail "شعار مش موجود" "رسالة غريبة"
fi

# الثيم بيغيّر البكسل فعلاً: night وpaper لازم يختلفوا
ffmpeg -v error -y -ss 1.5 -i "$D/night.mp4" -frames:v 1 "$D/n.png"
ffmpeg -v error -y -ss 1.5 -i "$D/paper.mp4" -frames:v 1 "$D/p.png"
P=$(ffmpeg -hide_banner -i "$D/n.png" -i "$D/p.png" -lavfi psnr -f null - 2>&1 |
    sed -n 's/.*average:\([0-9.]*\).*/\1/p' | head -1)
if [ -n "$P" ]; then
  awk "BEGIN{exit !($P < 25)}" && pass "الثيم بيغيّر الصورة فعلاً (PSNR ${P}dB)" ||
    fail "الثيم" "الصورتين قريبين أوي (${P}dB)"
else
  fail "الثيم" "مقدرتش أقيس الفرق"
fi

finish
