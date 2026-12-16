#!/usr/bin/env bash
# اختبار الكاريوكي: بناء سطر ASS بالـ\k من توقيتات كلمات (بدون شبكة)،
# ورسالة واضحة لو طُلب من غير --tts.
set -u
ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
. "$ROOT/tests/lib.sh"
cd "$ROOT" || exit 1
D=/tmp/ck_karaoke
rm -rf "$D"; mkdir -p "$D"
RUN=./templates/explainer_ar/run.sh

python3 - "$ROOT" > "$D/unit.txt" 2>&1 <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location(
    "mk", sys.argv[1] + "/templates/explainer_ar/make.py")
mk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mk)
words = [(1.0, 1.4, "الأسطى"), (1.4, 1.9, "سيد"), (1.9, 2.6, "بيفتح")]
start, end, body = mk.karaoke_line(words, 0.8, 3.0, "0xF0B43C", "&H00FFFFFF")
ok = (body.count("\\k") == 3 and body.startswith("{\\k40}الأسطى")
      and abs(start - 1.0) < 1e-6 and abs(end - 2.6) < 1e-6)
print("OK" if ok else f"BAD {start} {end} {body!r}")
PY
if grep -q "^OK" "$D/unit.txt"; then
  pass "بناء سطر الكاريوكي: ٣ كلمات، \\k لكل واحدة، والتوقيت صح"
else
  fail "بناء سطر الكاريوكي" "$(head -2 "$D/unit.txt")"
fi

# --karaoke من غير --tts: تنبيه ورندر عادي
printf '{"scenes":[{"text":"مشهد."}]}' > "$D/s.json"
if $RUN "$D/s.json" "$D/out.mp4" --silent --no-music --karaoke >"$D/log" 2>&1; then
  grep -q "الكاريوكي محتاج توقيتات" "$D/log" && pass "تنبيه الكاريوكي مع --silent" ||
    fail "تنبيه الكاريوكي" "مفيش تنبيه"
  [ -s "$D/out.mp4" ] && pass "رندر عادي بعد التنبيه" || fail "رندر" "مفيش فيديو"
else
  fail "الكاريوكي مع --silent" "الرندر فشل"
fi

finish
