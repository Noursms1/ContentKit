#!/usr/bin/env bash
# اختبار: بيشغّل القالب ويقيس الناتج.
set -u
ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
cd "$ROOT"
pass(){ echo "PASS $1"; }; fail(){ echo "FAIL $1 :: $2"; }
command -v python3 >/dev/null && pass "python3" || fail python3 "مش موجود"
command -v ffmpeg  >/dev/null && pass "ffmpeg"  || fail ffmpeg  "مش موجود"
command -v ffprobe >/dev/null && pass "ffprobe" || fail ffprobe "مش موجود"
mkdir -p /tmp/ci_smoke
if ./templates/explainer_ar/run.sh templates/explainer_ar/script.example.json /tmp/ci_smoke/demo.mp4 >/tmp/ci_smoke/log 2>&1; then
  pass "القالب: فيديو $(ffprobe -v error -show_entries format=duration -of csv=p=0 /tmp/ci_smoke/demo.mp4)s"
else
  fail "القالب" "شوف /tmp/ci_smoke/log"; tail -5 /tmp/ci_smoke/log
fi
