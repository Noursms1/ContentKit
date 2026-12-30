#!/usr/bin/env bash
# بيشغّل كل الاختبارات ويجمع النتيجة. بيرجع 0 لو كله نجح.
#   bash tests/run.sh
set -u
ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
cd "$ROOT" || exit 1

TESTS=(smoke duration render srt theme format karaoke jobs provider validate_only tashkeel tashkeel_auto narrator narrator_ignored music from_text validation edit)
FAILED=()
for t in "${TESTS[@]}"; do
  echo "=================== $t ==================="
  if bash "tests/$t.sh" "$ROOT"; then
    echo "---- $t: تمام"
  else
    echo "---- $t: فشل"
    FAILED+=("$t")
  fi
  echo
done

echo "=========================================="
if [ ${#FAILED[@]} -eq 0 ]; then
  echo "كله نجح: ${#TESTS[@]} ملفات اختبار"
  exit 0
fi
echo "فشل: ${FAILED[*]}"
if [ -n "${GITHUB_ACTIONS:-}" ]; then
  echo "::error::ملفات اختبار فشلت: ${FAILED[*]}"
fi
exit 1
