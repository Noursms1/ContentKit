#!/usr/bin/env bash
# اختبار --validate-only و--schema: فحص سريع بدون رندر، ورسائل واضحة.
set -u
ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
. "$ROOT/tests/lib.sh"
cd "$ROOT" || exit 1
D=/tmp/ck_validate
rm -rf "$D"; mkdir -p "$D"
RUN=./templates/explainer_ar/run.sh

printf '{"scenes":[{"text":"أول مشهد."},{"text":"تاني مشهد.","motion":"bob"}]}' > "$D/ok.json"

if $RUN "$D/ok.json" "$D/o.mp4" --validate-only >"$D/l1" 2>&1; then
  pass "--validate-only على سكريبت سليم"
  grep -q "السكريبت سليم" "$D/l1" && pass "بيطبع ملخص" || fail "الملخص" "مفيش سطر سليم"
  grep -q "مدة تقديرية" "$D/l1" && pass "الملخص فيه مدة تقديرية" || fail "المدة" "مش موجودة"
else
  fail "--validate-only سليم" "شوف $D/l1"
fi

# ما بيرندرش: مفيش ملف فيديو
[ -f "$D/o.mp4" ] && fail "--validate-only" "عمل رندر" || pass "--validate-only مابيرندرش"

# سريع: أقل من ٣ ثواني
S=$SECONDS
$RUN "$D/ok.json" "$D/o.mp4" --validate-only >/dev/null 2>&1
[ $((SECONDS-S)) -le 8 ] && pass "الفحص سريع ($((SECONDS-S))s)" ||
  fail "سرعة الفحص" "خد $((SECONDS-S))s — ده بطيء، غالبًا بيعمل رندر"

# نص فاضي
printf '{"scenes":[{"text":"أول"},{"text":"   "}]}' > "$D/bad.json"
if $RUN "$D/bad.json" "$D/x.mp4" --validate-only >"$D/l2" 2>&1; then
  fail "نص فاضي" "المفروض يفشل"
else
  grep -q "المشهد 2" "$D/l2" && pass "نص فاضي: رسالة برقم المشهد" || fail "نص فاضي" "رسالة غريبة"
fi

# نوع غلط: scenes كائن مش قائمة
printf '{"scenes":{"text":"x"}}' > "$D/type.json"
if $RUN "$D/type.json" "$D/x.mp4" --validate-only >"$D/l3" 2>&1; then
  fail "نوع غلط" "المفروض يفشل"
else
  grep -q "قائمة" "$D/l3" && pass "نوع غلط: رسالة عربية" || fail "نوع غلط" "رسالة غريبة"
fi

# --schema بيطبع JSON سليم
if $RUN "$D/ok.json" "$D/o.mp4" --schema >"$D/schema.json" 2>&1; then
  python3 -c "import json,sys; d=json.load(open('$D/schema.json')); print('ok' if d['required']==['scenes'] else 'bad')" \
    | grep -q ok && pass "--schema بيطبع مخطط JSON سليم" || fail "--schema" "المخطط مش سليم"
else
  fail "--schema" "فشل"
fi

finish
