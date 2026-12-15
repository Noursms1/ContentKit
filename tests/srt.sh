#!/usr/bin/env bash
# اختبار ملف الترجمة SRT: بيتكتب، توقيتاته مطابقة للمشاهد، ونصه UTF-8 عربي سليم.
set -u
ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
. "$ROOT/tests/lib.sh"
cd "$ROOT" || exit 1
D=/tmp/ck_srt
rm -rf "$D"; mkdir -p "$D"
RUN=./templates/explainer_ar/run.sh

printf '# سطر تعليق مش هيطلع\nالمشهد الأول كلام.\n\nالمشهد التاني كلام أطول شوية.\nالمشهد التالت والأخير.\n' > "$D/n.txt"

if $RUN --from-text "$D/n.txt" "$D/out.mp4" --silent --no-music --total 9 >"$D/log" 2>&1; then
  pass "رندر بـ--from-text"
else
  fail "رندر بـ--from-text" "شوف $D/log"; tail -3 "$D/log"
fi

SRT="$D/out.srt"
[ -f "$SRT" ] && pass "ملف SRT اتكتب جنب الفيديو" || fail "ملف SRT" "مش موجود"

CUES=$(grep -c -- ' --> ' "$SRT" 2>/dev/null || true)
[ "$CUES" = "3" ] && pass "عدد السطور في الترجمة ٣ (زي المشاهد)" ||
  fail "عدد السطور" "المتوقع ٣، طلع ${CUES:-0}"

iconv -f UTF-8 -t UTF-8 "$SRT" >/dev/null 2>&1 && pass "الملف UTF-8 سليم" ||
  fail "UTF-8" "الملف مش UTF-8 سليم"

if [ "$(head -c 3 "$SRT" | od -An -tx1 | tr -d ' \n')" = "efbbbf" ]; then
  fail "من غير BOM" "الملف فيه BOM"
else
  pass "من غير BOM"
fi

grep -q "المشهد الأول" "$SRT" && pass "النص العربي زي ما هو" ||
  fail "النص العربي" "مش لاقي نص المشهد الأول"

# أول توقيت، آخر توقيت، والترتيب — بمحلل صغير
TIMES=$(python3 - "$SRT" "$(d "$D/out.mp4")" <<'PY'
import re, sys
raw = open(sys.argv[1], encoding="utf-8").read()
dur = float(sys.argv[2])
def s2f(x):
    h, m, rest = x.split(":")
    s, ms = rest.split(",")
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000
cues = [(s2f(a), s2f(b)) for a, b in
        re.findall(r"(\d\d:\d\d:\d\d,\d\d\d) --> (\d\d:\d\d:\d\d,\d\d\d)", raw)]
print("first=%.3f" % cues[0][0])
print("last=%.3f" % cues[-1][1])
print("count=%d" % len(cues))
print("ordered=%d" % int(all(a < b for a, b in cues) and
                        all(cues[i][1] <= cues[i + 1][0] for i in range(len(cues) - 1))))
print("dur=%.3f" % dur)
PY
)
F=$(echo "$TIMES" | sed -n 's/^first=//p')
L=$(echo "$TIMES" | sed -n 's/^last=//p')
ORD=$(echo "$TIMES" | sed -n 's/^ordered=//p')
V=$(echo "$TIMES" | sed -n 's/^dur=//p')

[ "$F" = "0.000" ] && pass "أول سطر يبدأ من 00:00:00,000" ||
  fail "بداية الترجمة" "بدأت من ${F}s"
[ "$ORD" = "1" ] && pass "التوقيتات متزايدة ومفيش تداخل" ||
  fail "ترتيب التوقيتات" "مش متزايد أو فيه تداخل"
near "$L" "$V" 0.2 && pass "آخر سطر ينتهي عند مدة الفيديو (${L}s ≈ ${V}s)" ||
  fail "نهاية الترجمة" "الترجمة خلصت ${L}s والفيديو ${V}s"

# --no-srt ما بيكتبش ملف
$RUN --from-text "$D/n.txt" "$D/out2.mp4" --silent --no-music --total 6 --no-srt >"$D/log2" 2>&1
[ -f "$D/out2.srt" ] && fail "--no-srt" "كتب ملف ترجمة برضه" || pass "--no-srt: مفيش ملف ترجمة"

# --srt بمسار مخصص
$RUN --from-text "$D/n.txt" "$D/out3.mp4" --silent --no-music --total 6 \
     --srt "$D/sub/custom.srt" >"$D/log3" 2>&1
[ -f "$D/sub/custom.srt" ] && pass "--srt: المسار المخصص اتكتب" ||
  fail "--srt" "الملف مش موجود على المسار المخصص"

finish
