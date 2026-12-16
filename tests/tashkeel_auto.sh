#!/usr/bin/env bash
# اختبار التشكيل التلقائي: اختياري بالكامل — من غير المكتبة بيدي رسالة عربية
# فيها أمر التثبيت، ومع مكتبة (بديل هنا) بيشكّل الكلمات العربية بس ويسيب الترقيم.
set -u
ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
. "$ROOT/tests/lib.sh"
cd "$ROOT" || exit 1
D=/tmp/ck_tashkeel_auto
rm -rf "$D"; mkdir -p "$D/stub"
RUN=./templates/explainer_ar/run.sh

printf '{"scenes":[{"text":"ده اختبار بسيط."}]}' > "$D/s.json"

# ١) من غير المكتبة: فشل برسالة عربية فيها أمر التثبيت
if $RUN "$D/s.json" "$D/o.mp4" --tts --tashkeel auto >"$D/log" 2>&1; then
  fail "من غير المكتبة" "المفروض يفشل ويقول إزاي يثبتها"
else
  grep -q "pip install catt-tashkeel" "$D/log" &&
    pass "رسالة عربية فيها أمر التثبيت" ||
    fail "رسالة التثبيت" "مفيش سطر pip install catt-tashkeel"
  grep -q "اختيارية" "$D/log" && pass "الرسالة بتقول إنها اختيارية" ||
    fail "الرسالة" "مش موضّحة إنها اختيارية"
  [ -f "$D/o.mp4" ] && fail "من غير المكتبة" "طلع فيديو رغم الفشل" ||
    pass "مفيش فيديو اتعمل"
fi

# ٢) القالب شغال عادي من غير المكتبة (الافتراضي)
if $RUN "$D/s.json" "$D/plain.mp4" --silent >"$D/log_plain" 2>&1; then
  pass "الافتراضي شغال من غير أي مكتبة تشكيل"
else
  fail "الافتراضي" "القالب باظ من غير المكتبة"; tail -3 "$D/log_plain"
fi

# ٣) مع مكتبة (بديل بيعلّم الكلمات): الترقيم والأرقام بتفضل زي ما هي
cat > "$D/stub/catt_tashkeel.py" <<'PY'
import json, os
class CATTEncoderDecoder:
    def do_tashkeel(self, text):
        with open(os.environ["STUB_LOG"], "a", encoding="utf-8") as f:
            f.write(json.dumps(text, ensure_ascii=False) + "\n")
        return " ".join(w + "\u0652" for w in text.split())
PY
STUB_LOG="$D/calls.jsonl" PYTHONPATH="$D/stub" python3 - "$D" <<'PY'
import sys, os
d = sys.argv[1]
sys.path.insert(0, "tools")
import tashkeel
src = "جملة أولى، وبعدها 123 رقم! وبعدين كلام عربي."
out = tashkeel.auto_vocalise(src)
print("IN :", src)
print("OUT:", out)
ok = True
if "،" not in out or "!" not in out or "123" not in out or "." not in out:
    print("FAIL الترقيم أو الأرقام ضاعت")
    ok = False
calls = open(os.path.join(d, "calls.jsonl"), encoding="utf-8").read()
import json
runs = [json.loads(x) for x in calls.splitlines()]
for r in runs:
    if any(c in r for c in "،!.") or any(c.isdigit() for c in r):
        print("FAIL اتبعت لل مكتبة نص فيه ترقيم/أرقام:", r)
        ok = False
if "\u0652" not in out:
    print("FAIL مفيش تشكيل في المخرج")
    ok = False
print("RUNS:", runs)
sys.exit(0 if ok else 1)
PY
if [ $? -eq 0 ]; then
  pass "التشكيل التلقائي بيشكّل العربي بس ويسيب الترقيم والأرقام"
else
  fail "التشكيل التلقائي" "شوف فوق"
fi

# ٤) --tashkeel auto مع صوت جاهز: تنبيه عربي بدل ما يقع
mkdir -p "$D/audio"
ffmpeg -v error -y -f lavfi -i "sine=f=300:d=1.5" -ar 48000 -ac 1 "$D/audio/s01.wav"
if $RUN "$D/s.json" "$D/ad.mp4" --audio-dir "$D/audio" --tashkeel auto >"$D/log_ad" 2>&1; then
  grep -q "مفيش تعليق هنا" "$D/log_ad" && pass "--audio-dir: تنبيه عربي واضح" ||
    fail "--audio-dir" "مفيش تنبيه"
else
  fail "--audio-dir" "وقع بدل ما ينبّه"
fi

finish
