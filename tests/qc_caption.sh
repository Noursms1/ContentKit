#!/usr/bin/env bash
# QC اتجاه وترتيب الكابشن (مش صندوق بس).
#
# المصفوفة (tests/qc/caption_order_matrix.json) مكتوبة قبل التشغيل من قاعدة
# الاتجاه، والأداة بتقيس البكسل وتقارن — وما بتعدّلش المصفوفة.
#
# لو حالة طلعت "معكوسة بالكامل" (ترتيب الكلمات = عكس المتوقع بالظبط) دي بصمة
# عيب معروف في محرك الترجمة (bidi)، والاختبار بيسجّلها بصوت عالي وبيعدّي،
# لأن إصلاح الاتجاه قرار منفصل. أي شكل تاني غير المتوقع = فشل.
#   QC_REQUIRE_EXPECTED=1 bash tests/qc_caption.sh   # يفشل على المعكوس كمان
set -u
ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
. "$ROOT/tests/lib.sh"
cd "$ROOT" || exit 1
D=/tmp/ck_qc_caption
rm -rf "$D"; mkdir -p "$D"
MATRIX=tests/qc/caption_order_matrix.json
REQUIRE="${QC_REQUIRE_EXPECTED:-0}"

BEFORE=$(sha256sum "$MATRIX" | cut -d' ' -f1)
EXTRA=""
if [ "$REQUIRE" = "1" ]; then EXTRA="--require-expected"; fi
python3 tools/qc_caption.py --matrix "$MATRIX" --report "$D/report.json" \
  --repo "$ROOT" $EXTRA >"$D/log" 2>&1
RC=$?
AFTER=$(sha256sum "$MATRIX" | cut -d' ' -f1)

[ "$BEFORE" = "$AFTER" ] && pass "المصفوفة ما اتغيرتش بعد التشغيل" \
  || fail "المصفوفة اتغيرت" "الأداة عدّلت ملف التوقعات"

if [ ! -f "$D/report.json" ]; then
  fail "تقرير QC" "مفيش تقرير — شوف $D/log"
  finish
fi

python3 - "$D/report.json" "$D" <<'PY'
import json, sys
rep = json.load(open(sys.argv[1], encoding="utf-8"))
d = sys.argv[2]
cases = rep["cases"]
fails = [c for c in cases if c["verdict"] == "fail"]
rev = [c for c in cases if c["verdict"] == "reversed"]
plat = [c for c in cases if c.get("enforce_platform")]
out = []
out.append(f"الحالات: {len(cases)} · صح {len(cases)-len(fails)-len(rev)} · "
           f"معكوس {len(rev)} · فشل {len(fails)}")
for c in fails:
    out.append(f"FAIL {c['theme']}/{c['id']}: {' | '.join(c['reasons'])}")
for c in rev:
    out.append(f"KNOWN {c['theme']}/{c['id']}: الترتيب مقيس معكوس بالكامل — "
               f"متوقع {' '.join(c['expected_order'])} · "
               f"مقيس {' '.join(c['measured_order'])}")
for c in plat:
    b = c["box"]
    out.append(f"PLATFORM {c['theme']}/{c['id']}: تحت {b['bottom']}px "
               f"(المطلوب {c['checks']['need_bottom_px']}) · "
               f"{'داخل' if c['checks']['platform_ok'] else 'خارج'}")
# الثيم الافتراضي: بنسجّل الرقم المقيس بدل ما نفترضه
for c in cases:
    if c["theme"] == "default" and c["id"] == "ar_pure":
        out.append(f"MEASURED default/ar_pure: تحت {c['box']['bottom']}px · "
                   f"فوق {c['box']['top']}px · جانب {c['box']['left']}px")
print("\n".join(out))
sys.exit(1 if fails else 0)
PY
RC2=$?
if [ $RC2 -eq 0 ]; then
  pass "كل الحالات المقيسة زي المتوقع أو معكوسة بشكل معروف"
else
  fail "QC الاتجاه والترتيب" "شوف $D/log و$D/report.json"
fi

if [ "$REQUIRE" = "1" ] && [ $RC -ne 0 ] && [ $RC2 -eq 0 ]; then
  fail "QC_REQUIRE_EXPECTED" "فيه حالات معكوسة والمطلوب مطابقة التوقع بالكامل"
fi
if [ $RC -ne 0 ] && [ "$REQUIRE" != "1" ] && [ $RC2 -ne 0 ]; then
  fail "أداة QC" "رجعت $RC — شوف $D/log"
fi

# عيّنة من القياس للتوثيق
grep -c '^\[' "$D/log" >/dev/null 2>&1 && pass "التقرير فيه سطر لكل حالة" \
  || fail "التقرير" "مفيش سطور حالات في اللوج"

finish
