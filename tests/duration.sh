#!/usr/bin/env bash
# اختبار أوضاع المدة: --total و --source. بيتأكد إن القالب بيطوّل بس ومابيقصّش.
set -u
ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
cd "$ROOT"
pass(){ echo "PASS $1"; }; fail(){ echo "FAIL $1 :: $2"; }
D=/tmp/ci_duration; rm -rf "$D"; mkdir -p "$D"
d(){ ffprobe -v error -show_entries format=duration -of csv=p=0 "$1"; }
near(){ awk "BEGIN{exit !(($1-$2)<$3 && ($2-$1)<$3)}"; }
RUN=./templates/explainer_ar/run.sh
SCRIPT=templates/explainer_ar/script.example.json

ffmpeg -v error -y -f lavfi -i "testsrc2=s=360x640:d=12:r=25" -c:v libx264 -preset ultrafast -pix_fmt yuv420p "$D/src12.mp4"
ffmpeg -v error -y -f lavfi -i "testsrc2=s=360x640:d=30:r=25" -c:v libx264 -preset ultrafast -pix_fmt yuv420p "$D/src30.mp4"

$RUN "$SCRIPT" "$D/natural.mp4" >"$D/log_natural" 2>&1
NAT=$(d "$D/natural.mp4" 2>/dev/null || echo 0)
echo "الطول الطبيعي: ${NAT}s"

if $RUN "$SCRIPT" "$D/t35.mp4" --total 35 >"$D/log35" 2>&1; then
  V=$(d "$D/t35.mp4")
  near "$V" 35 0.5 && pass "--total 35 -> ${V}s" || fail "--total 35" "طلعت ${V}s"
else fail "--total 35" "شوف $D/log35"; fi

if $RUN "$SCRIPT" "$D/s30.mp4" --source "$D/src30.mp4" >"$D/log30" 2>&1; then
  V=$(d "$D/s30.mp4")
  near "$V" 30 0.5 && pass "--source 30s -> ${V}s" || fail "--source 30s" "طلعت ${V}s"
else fail "--source 30s" "شوف $D/log30"; fi

if $RUN "$SCRIPT" "$D/s12.mp4" --source "$D/src12.mp4" >"$D/log12" 2>&1; then
  V=$(d "$D/s12.mp4")
  near "$V" "$NAT" 0.5 && pass "--source 12s (أقصر من التعليق) ماقصّش -> ${V}s" \
    || fail "--source 12s" "المفروض تفضل ${NAT}s، طلعت ${V}s"
  grep -q "مفيش قص" "$D/log12" && pass "رسالة إن مفيش قص موجودة" || fail "رسالة مفيش قص" "مش موجودة"
else fail "--source 12s" "شوف $D/log12"; fi
