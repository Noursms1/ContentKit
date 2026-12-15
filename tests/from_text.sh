#!/usr/bin/env bash
# اختبار --from-text: سطر لكل مشهد، والسطور الفاضية والتعليقات بتتجاهل.
set -u
ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
. "$ROOT/tests/lib.sh"
cd "$ROOT" || exit 1
D=/tmp/ck_fromtext
rm -rf "$D"; mkdir -p "$D"
RUN=./templates/explainer_ar/run.sh

printf '# عنوان مش مشهد\nالسطر الأول.\n\nالسطر التاني.\n   \nالسطر التالت.\n' > "$D/n.txt"

if $RUN --from-text "$D/n.txt" "$D/out.mp4" --silent --no-music --total 7 >"$D/log" 2>&1; then
  pass "رندر من ملف نص"
else
  fail "رندر من ملف نص" "شوف $D/log"; tail -3 "$D/log"
fi

C=$(grep -c -- ' --> ' "$D/out.srt" 2>/dev/null || true)
[ "$C" = "3" ] && pass "٣ مشاهد من ٣ سطور (التعليق والسطر الفاضي اتجاهلوا)" ||
  fail "عدد المشاهد" "المتوقع ٣، طلع ${C:-0}"

# ملف نص فاضي
printf '# كله تعليقات\n\n' > "$D/empty.txt"
if $RUN --from-text "$D/empty.txt" "$D/e.mp4" --silent >"$D/log_e" 2>&1; then
  fail "نص فاضي" "المفروض يفشل"
else
  grep -q "ملف النص فاضي" "$D/log_e" && pass "نص فاضي: رسالة عربية" ||
    fail "نص فاضي" "رسالة غريبة"
fi

# ملف نص مش موجود
if $RUN --from-text "$D/nope.txt" "$D/x.mp4" --silent >"$D/log_n" 2>&1; then
  fail "نص مش موجود" "المفروض يفشل"
else
  grep -q "مفيش ملف النص" "$D/log_n" && pass "نص مش موجود: رسالة عربية" ||
    fail "نص مش موجود" "رسالة غريبة"
fi

# الاتنين مع بعض: مرفوض
if $RUN "$D/n.txt" "$D/y.mp4" --from-text "$D/n.txt" --silent >"$D/log_b" 2>&1; then
  fail "سكريبت + نص" "المفروض يرفض"
else
  grep -q "مش الاتنين" "$D/log_b" && pass "سكريبت ونص مع بعض: مرفوض برسالة" ||
    fail "سكريبت + نص" "رسالة غريبة"
fi

finish
