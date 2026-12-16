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
  fail "--validate-only سليم" "$(head -3 "$D/l1" | tr '\n' ' ')"
fi

# ما بيرندرش: مفيش ملف فيديو
[ -f "$D/o.mp4" ] && fail "--validate-only" "عمل رندر" || pass "--validate-only مابيرندرش"

# سريع: أقل من ٨ ثواني (الرندر بياخد ١٥+)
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

# --schema: نستخرج الـJSON من أول { لآخر } عشان أي سطر زيادة مايكسرش التحليل
if $RUN "$D/ok.json" "$D/o.mp4" --schema >"$D/schema.raw" 2>&1; then
  python3 -c '
import json, sys
raw = open(sys.argv[1], encoding="utf-8").read()
a, b = raw.find("{"), raw.rfind("}")
if a < 0 or b < a:
    print("BAD no-json " + raw[:200].replace("\n", " ")); sys.exit(0)
try:
    d = json.loads(raw[a:b + 1])
except json.JSONDecodeError as e:
    print("BAD bad-json " + str(e)); sys.exit(0)
ok = d.get("required") == ["scenes"] and "scenes" in d.get("properties", {})
print("ok" if ok else "BAD required")
' "$D/schema.raw" > "$D/schema.check" 2>&1
  if grep -q "^ok" "$D/schema.check"; then
    pass "--schema بيطبع مخطط JSON سليم"
  else
    fail "--schema" "$(head -2 "$D/schema.check" | tr '\n' ' ')"
  fi
else
  fail "--schema" "فشل: $(head -3 "$D/schema.raw" | tr '\n' ' ')"
fi

finish
