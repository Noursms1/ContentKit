#!/usr/bin/env bash
# اختبار أوضاع المدة: --total و --source. بيتأكد إن القالب بيطوّل بس ومابيقصّش.
set -u
ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
cd "$ROOT" || exit 1
FAIL_N=0
pass(){ echo "PASS $1"; }; fail(){ FAIL_N=$((FAIL_N+1)); echo "FAIL $1 :: $2"; }
D=/tmp/ci_duration; rm -rf "$D"; mkdir -p "$D"
d(){ ffprobe -v error -show_entries format=duration -of csv=p=0 "$1"; }
near(){ awk "BEGIN{exit !(($1-$2)<$3 && ($2-$1)<$3)}"; }
RUN=./templates/explainer_ar/run.sh
# سكريبت قصير مخصوص للاختبار: الفيديو الطويل بيخلي الاختبار بطيء
cat > "$D/s.json" <<'JSON'
{"scenes":[{"text":"أول مشهد في الاختبار ده قصير."},
           {"text":"تاني مشهد برضه قصير."}]}
JSON
SCRIPT="$D/s.json"
FAST="--silent --no-music --encode-preset veryfast"

ffmpeg -v error -y -f lavfi -i "testsrc2=s=360x640:d=12:r=25" -c:v libx264 -preset ultrafast -pix_fmt yuv420p "$D/src12.mp4"
ffmpeg -v error -y -f lavfi -i "testsrc2=s=360x640:d=5:r=25" -c:v libx264 -preset ultrafast -pix_fmt yuv420p "$D/src5.mp4"

$RUN "$SCRIPT" "$D/natural.mp4" $FAST >"$D/log_natural" 2>&1
NAT=$(d "$D/natural.mp4" 2>/dev/null || echo 0)
echo "الطول الطبيعي: ${NAT}s"

if $RUN "$SCRIPT" "$D/t10.mp4" $FAST --total 10 >"$D/log10" 2>&1; then
  V=$(d "$D/t10.mp4")
  near "$V" 10 0.5 && pass "--total 10 -> ${V}s" || fail "--total 10" "طلعت ${V}s"
else fail "--total 10" "شوف $D/log10"; fi

if $RUN "$SCRIPT" "$D/s12.mp4" $FAST --source "$D/src12.mp4" >"$D/log12" 2>&1; then
  V=$(d "$D/s12.mp4")
  near "$V" 12 0.5 && pass "--source 12s -> ${V}s" || fail "--source 12s" "طلعت ${V}s"
else fail "--source 12s" "شوف $D/log12"; fi

if $RUN "$SCRIPT" "$D/s5.mp4" $FAST --source "$D/src5.mp4" >"$D/log5" 2>&1; then
  V=$(d "$D/s5.mp4")
  near "$V" "$NAT" 0.5 && pass "--source 5s (أقصر من التعليق) ماقصّش -> ${V}s" \
    || fail "--source 5s" "المفروض تفضل ${NAT}s، طلعت ${V}s"
  grep -q "مفيش قص" "$D/log5" && pass "رسالة إن مفيش قص موجودة" || fail "رسالة مفيش قص" "مش موجودة"
else fail "--source 5s" "شوف $D/log5"; fi

exit $([ "$FAIL_N" -eq 0 ] && echo 0 || echo 1)
