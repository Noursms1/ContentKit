#!/usr/bin/env bash
# اختبار --jobs: التوازي مايغيّرش الناتج، والأرقام الغريبة بتتقص لعدد المشاهد.
set -u
ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
. "$ROOT/tests/lib.sh"
cd "$ROOT" || exit 1
D=/tmp/ck_jobs
rm -rf "$D"; mkdir -p "$D"
RUN=./templates/explainer_ar/run.sh
printf '{"scenes":[{"text":"مشهد أول."},{"text":"مشهد تاني."},{"text":"مشهد تالت."}]}' > "$D/s.json"

h() { ffmpeg -v error -i "$1" -f framemd5 - | grep -v '^#' | md5sum | cut -d' ' -f1; }

$RUN "$D/s.json" "$D/j1.mp4" --silent --no-music --total 6 --jobs 1 >"$D/l1" 2>&1 &&
  pass "رندر --jobs 1" || fail "--jobs 1" "شوف $D/l1"
$RUN "$D/s.json" "$D/j3.mp4" --silent --no-music --total 6 --jobs 3 >"$D/l3" 2>&1 &&
  pass "رندر --jobs 3" || fail "--jobs 3" "شوف $D/l3"

[ "$(h "$D/j1.mp4")" = "$(h "$D/j3.mp4")" ] &&
  pass "التوازي ماغيّرش ولا فريم (نفس framemd5)" ||
  fail "التوازي" "الناتج مختلف بين jobs 1 و3"

# رقم أكبر من عدد المشاهد: بيتقص، مش بيفشل
$RUN "$D/s.json" "$D/j9.mp4" --silent --no-music --total 6 --jobs 9 >"$D/l9" 2>&1 &&
  pass "--jobs 9 (أكبر من المشاهد) شغال" || fail "--jobs 9" "شوف $D/l9"
grep -q "رندر متوازي" "$D/l9" && pass "--jobs 9 طبع سطر التوازي" ||
  fail "--jobs 9" "مفيش سطر توازي"

# صفر أو سالب: بيترجع لمشهد واحد
$RUN "$D/s.json" "$D/j0.mp4" --silent --no-music --total 4 --jobs 0 >"$D/l0" 2>&1 &&
  pass "--jobs 0 بيشتغل كأنه ١" || fail "--jobs 0" "شوف $D/l0"
grep -q "رندر متوازي" "$D/l0" && fail "--jobs 0" "اتعامل كأنه متوازي" ||
  pass "--jobs 0: مفيش توازي"

finish
