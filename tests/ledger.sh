#!/usr/bin/env bash
# اختبار دفتر المدد وبوابة القص الصامت.
#
# الحالة اللي وقف عليها القياس الخارجي: صوت خام 24.72s، توقيتات بتخلص عند
# 15.16s، ومطابقة 0 من 39 كلمة. النتيجة المطلوبة: فشل صريح قبل الرندر،
# ومفيش MP4 — مش فيديو 16.27s بيتكلم بصوت مقطوع.
set -u
ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
. "$ROOT/tests/lib.sh"
cd "$ROOT" || exit 1
D=/tmp/ck_ledger
rm -rf "$D"; mkdir -p "$D/audio"
RUN=./templates/explainer_ar/run.sh
FAST="--no-music --encode-preset veryfast"

# سكريبت من ٣٩ كلمة بالظبط + صوت خام 24.72s + توقيتات مزيفة بتخلص عند 15.16s
python3 - "$D" <<'PY'
import hashlib, json, os, sys
d = sys.argv[1]
words = ["الأسطى", "سيد", "بيفتح", "دكانه", "الصبح", "بدري", "وينتظر", "الزباين",
         "اللي", "بتيجي", "من", "الشارع", "وكل", "واحد", "عنده", "حكاية",
         "مختلفة", "عن", "الجزمة", "بتاعته", "ومحتاجة", "تصليح", "بسيط",
         "والراجل", "بيسمع", "ويصلح", "ويضحك", "معاهم", "طول", "اليوم", "لحد",
         "ما", "يجي", "المغرب", "ويقفل", "الدكان", "ويرجع", "البيت", "تعبان"]
assert len(words) == 39, len(words)
text = " ".join(words)
with open(f"{d}/s39.json", "w", encoding="utf-8") as f:
    json.dump({"scenes": [{"text": text}]}, f, ensure_ascii=False)

# ٣٩ توقيت مزيف: من 0.08 لحد 15.16s بكلمات مش من النص خالص
with open(f"{d}/audio/s01.words.jsonl", "w", encoding="utf-8") as f:
    for i in range(39):
        t = 0.08 + i * (15.16 - 0.08) / 39
        f.write(json.dumps({"t": round(t, 3), "d": 0.3, "w": f"fake{i + 1:02d}"}) + "\n")
with open(f"{d}/text.txt", "w", encoding="utf-8") as f:
    f.write(text)
PY

ffmpeg -v error -y -f lavfi -i "sine=f=220:d=23.5:r=48000" \
  -af "adelay=500|500,apad=whole_dur=24.72" -ac 1 "$D/audio/s01.wav"
RAW=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$D/audio/s01.wav")
near "$RAW" 24.72 0.02 && pass "الصوت الخام 24.72s (طلعت ${RAW}s)" \
  || fail "الصوت الخام" "طلعت ${RAW}s"

# بصمة الصوت في الميتا: نفس اللي أداة التوليد بتكتبه
python3 - "$D" <<'PY'
import hashlib, json, sys
d = sys.argv[1]
h = hashlib.sha256(open(f"{d}/audio/s01.wav", "rb").read()).hexdigest()
t = open(f"{d}/text.txt", encoding="utf-8").read()
json.dump({"source": "edge-tts:WordBoundary", "engine": "edge-tts",
           "boundary": "WordBoundary", "audio_sha256": h,
           "text_sha256": hashlib.sha256(t.encode("utf-8")).hexdigest(),
           "events": 39}, open(f"{d}/audio/s01.words.meta.json", "w"),
          ensure_ascii=False)
PY

# ===== ١. الحالة المرجعية: لازم فشل صريح ومفيش MP4 =====
if $RUN "$D/s39.json" "$D/out.mp4" --audio-dir "$D/audio" --karaoke $FAST \
    >"$D/log_fail" 2>&1; then
  fail "حالة القياس (0/39)" "البناء نجح والمفروض يفشل — شوف $D/log_fail"
else
  pass "حالة القياس (0/39): البناء وقف"
fi
[ ! -e "$D/out.mp4" ] && pass "مفيش MP4 من البناء الفاشل" \
  || fail "مفيش MP4" "الفيديو اتعمل رغم الفشل"

if [ -f "$D/out.durations.json" ]; then
  pass "الدفتر اتكتب حتى مع الفشل"
  python3 - "$D/out.durations.json" <<'PY' && pass "الدفتر بيشرح الفقد والمطابقة" \
    || fail "محتوى الدفتر" "الأرقام مش زي الحالة المرجعية"
import json, sys
led = json.load(open(sys.argv[1], encoding="utf-8"))
s = led["scenes"][0]
ok = (led["gate"]["ok"] is False
      and abs(s["raw_s"] - 24.72) < 0.1
      and s["coverage"]["loss_s"] > 8.0
      and s["match"]["matched"] == 0 and s["match"]["expected"] == 39
      and any("فقد" in f for f in led["gate"]["failures"])
      and any("مطابقة" in f for f in led["gate"]["failures"])
      and not any("الصمت المقصوص" in f for f in led["gate"]["failures"]))
sys.exit(0 if ok else 1)
PY
else
  fail "الدفتر" "مفيش دفتر جنب الفيديو"
fi

# ===== ٢. توقيتات من غير بصمة صوت: مرفوضة، والكاريوكي بيتقفل =====
rm -f "$D/audio/s01.words.meta.json" "$D/out2.mp4" "$D/out2.durations.json"
if $RUN "$D/s39.json" "$D/out2.mp4" --audio-dir "$D/audio" --karaoke $FAST \
    >"$D/log_nometa" 2>&1; then
  pass "توقيتات من غير بصمة: البناء كمّل بكابشن جمل"
  V=$(d "$D/out2.mp4" 2>/dev/null || echo 0)
  near "$V" 24 1.0 && pass "الطول كامل (${V}s) — مفيش قص صامت" \
    || fail "الطول كامل" "طلعت ${V}s"
  python3 - "$D/out2.durations.json" <<'PY' && pass "الدفتر بيقول إن التوقيتات مرفوضة" \
    || fail "سبب الرفض" "الدفتر مش موضح الرفض"
import json, sys
led = json.load(open(sys.argv[1], encoding="utf-8"))
s = led["scenes"][0]
sys.exit(0 if (s["timing_source"] is None and s["words"] is None
               and "بصمة" in (s["timing_note"] or "")) else 1)
PY
else
  fail "توقيتات من غير بصمة" "البناء فشل من غير داعي — شوف $D/log_nometa"
fi

# ===== ٣. --require-word-timing: وقوف صريح بدل كابشن جمل =====
rm -f "$D/out3.mp4"
if $RUN "$D/s39.json" "$D/out3.mp4" --audio-dir "$D/audio" --karaoke \
    --require-word-timing $FAST >"$D/log_req" 2>&1; then
  fail "--require-word-timing" "البناء نجح والمفروض يقف"
else
  pass "--require-word-timing: وقف صريح"
fi
[ ! -e "$D/out3.mp4" ] && pass "مفيش MP4 مع الوقوف الصريح" \
  || fail "مفيش MP4 (require)" "الفيديو اتعمل"

# ===== ٤. بناء سليم: الدفتر مطابق للـtimeline والناتج =====
printf '{"scenes":[{"text":"مشهد قصير للاختبار."}]}' > "$D/ok.json"
if $RUN "$D/ok.json" "$D/ok.mp4" --silent $FAST >"$D/log_ok" 2>&1; then
  python3 - "$D/ok.durations.json" "$D/ok.mp4" <<'PY' && pass "الدفتر متسق في البناء السليم" \
    || fail "الدفتر في البناء السليم" "الـtimeline والناتج مش متسقين"
import json, subprocess, sys
led = json.load(open(sys.argv[1], encoding="utf-8"))
out = float(subprocess.check_output(
    ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
     sys.argv[2]]).decode().strip())
tl = led["timeline"]["timeline_s"]
sys.exit(0 if (led["gate"]["ok"] and abs(out - tl) <= 0.25
               and abs(led["output"]["duration_s"] - out) <= 0.25) else 1)
PY
else
  fail "البناء السليم" "فشل — شوف $D/log_ok"
fi

# ===== ٥. --ledger على مسار الملف الناتج: يترفض قبل الكتابة والملف ما يتغيرش =====
if [ -f "$D/ok.mp4" ]; then
  H1=$(sha256sum "$D/ok.mp4" | cut -d' ' -f1)
  if $RUN "$D/ok.json" "$D/ok.mp4" --silent --ledger "$D/ok.mp4" $FAST \
      >"$D/log_ledgerpath" 2>&1; then
    fail "--ledger على MP4" "البناء نجح والمفروض يرفض"
  else
    grep -q "مسار الدفتر" "$D/log_ledgerpath" && pass "مسار دفتر = MP4 اترفض برسالة" \
      || fail "رسالة رفض الدفتر" "مفيش رسالة واضحة — شوف $D/log_ledgerpath"
  fi
  H2=$(sha256sum "$D/ok.mp4" | cut -d' ' -f1)
  [ "$H1" = "$H2" ] && pass "ملف الفيديو الأصلي ما اتغيرش" \
    || fail "ملف الفيديو اتغير" "الـsha256 اتغير بعد محاولة الكتابة"
else
  fail "--ledger على MP4" "مفيش فيديو من الاختبار السابق"
fi

# ===== ٦. تكميم الفواصل والمشاهد على شبكة الفريمات =====
python3 - "$ROOT" > "$D/quant.txt" 2>&1 <<'PYQ'
import importlib.util, sys
spec = importlib.util.spec_from_file_location(
    "mk", sys.argv[1] + "/templates/explainer_ar/make.py")
mk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mk)
# الخاصية المطلوبة: أقرب شبكة فريمات (فرق ≤ نص فريم) والنتيجة فريم كامل
bad = []
for g in (0.35, 0.34, 0.04, 0.12, 0.9, 0.32, 0.37):
    q = mk.quantize(g)
    frames = q * 25
    if abs(frames - round(frames)) > 1e-6 or abs(q - g) > 0.0201:
        bad.append((g, q))
print("OK" if not bad else f"BAD {bad}")
PYQ
grep -q "^OK" "$D/quant.txt" && pass "تكميم الفواصل على 25fps صح (الفرق ≤ نص فريم والنتيجة فريم كامل)" \
  || fail "تكميم الفواصل" "$(head -2 "$D/quant.txt")"

# ===== ٧. speech_offset: ملف بيبدأ بكلام ما يتزحلقش =====
ffmpeg -v error -y -f lavfi -i "sine=f=220:d=2.0:r=48000" -af "apad=pad_dur=1.0" -ac 1 \
  "$D/speech_first.wav"
ffmpeg -v error -y -f lavfi -i "anullsrc=r=48000:cl=mono:d=0.5" -f lavfi -i "sine=f=220:d=1.5:r=48000" \
  -filter_complex "[0:a][1:a]concat=n=2:v=0:a=1[a]" -map "[a]" -ac 1 "$D/silence_first.wav"
python3 - "$ROOT" "$D" > "$D/offset.txt" 2>&1 <<'PYO'
import importlib.util, sys
spec = importlib.util.spec_from_file_location(
    "mk", sys.argv[1] + "/templates/explainer_ar/make.py")
mk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mk)
a = mk.speech_offset(sys.argv[2] + "/speech_first.wav")
b = mk.speech_offset(sys.argv[2] + "/silence_first.wav")
ok = abs(a) < 1e-6 and 0.3 < b < 0.55
print("OK" if ok else f"BAD speech_first={a} silence_first={b}")
PYO
grep -q "^OK" "$D/offset.txt" && pass "speech_offset صفر لملف بيبدأ بكلام، و≈0.42 لملف بصمت أول" \
  || fail "speech_offset" "$(head -2 "$D/offset.txt")"

# ===== ٨. مشاهد كتير: الـtimeline يطابق الناتج بعد التكميم =====
python3 - "$D" <<'PYJ'
import json, sys
d = sys.argv[1]
scenes = [{"text": f"مشهد رقم {i} في اختبار الفواصل المتعددة."} for i in range(1, 9)]
json.dump({"scenes": scenes}, open(f"{d}/many.json", "w", encoding="utf-8"), ensure_ascii=False)
PYJ
if $RUN "$D/many.json" "$D/many.mp4" --silent $FAST >"$D/log_many" 2>&1; then
  python3 - "$D/many.durations.json" "$D/many.mp4" <<'PYM' && pass "8 مشاهد: timeline = طول الناتج (±0.05s)" \
    || fail "مشاهد كتير" "الـtimeline والناتج مش متسقين"
import json, subprocess, sys
led = json.load(open(sys.argv[1], encoding="utf-8"))
out = float(subprocess.check_output(
    ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
     sys.argv[2]]).decode().strip())
tl = led["timeline"]["timeline_s"]
sys.exit(0 if abs(out - tl) <= 0.05 else 1)
PYM
else
  fail "مشاهد كتير" "البناء فشل — شوف $D/log_many"
fi

# ===== ٩. --require-word-timing: الدفتر ما يفضلش بيقول عدّى =====
if [ -f "$D/out3.durations.json" ]; then
  python3 - "$D/out3.durations.json" <<'PYR' && pass "الدفتر بعد الوقوف الصريح: status=stopped والبوابة فاشلة بالسبب" \
    || fail "دفتر الوقوف الصريح" "الدفتر لسه بيقول عدّى أو السبب مش مسجل"
import json, sys
led = json.load(open(sys.argv[1], encoding="utf-8"))
g = led.get("gate") or {}
ok = (led.get("status") == "stopped"
      and g.get("ok") is False
      and "require-word-timing" in (led.get("stopped") or {}).get("reason", "")
      and any("require-word-timing" in f for f in g.get("failures", [])))
sys.exit(0 if ok else 1)
PYR
else
  fail "دفتر الوقوف الصريح" "مفيش دفتر"
fi

# ===== ١٠. منتج توقيتات مقطوع أو بلا مانيفست مكتمل: يترفض =====
python3 - "$ROOT" "$D" > "$D/complete.txt" 2>&1 <<'PYP'
import hashlib, importlib.util, json, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location(
    "mk", sys.argv[1] + "/templates/explainer_ar/make.py")
mk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mk)
d = Path(sys.argv[2]) / "complete"
d.mkdir(exist_ok=True)
mp3 = d / "a.mp3"
mp3.write_bytes(b"ID3" + b"\x00" * 500)
words = d / "a.words.jsonl"
words.write_text("".join(json.dumps({"t": i * 0.3, "d": 0.25, "w": f"w{i}"}) + "\n"
                         for i in range(4)), encoding="utf-8")
stamp = hashlib.sha256(mp3.read_bytes()).hexdigest()
base = {"source": mk.TIMING_SOURCE, "mp3_sha256": stamp, "events": 4,
        "complete": True}
cases = {
    "كامل": (base, True),
    "بلا مانيفست": (None, False),
    "complete=false": (dict(base, complete=False), False),
    "بصمة غلط": (dict(base, mp3_sha256="0" * 64), False),
    "أحداث مش مطابقة": (dict(base, events=9), False),
    "مصدر غلط": (dict(base, source="interpolated:0.3s"), False),
}
bad = []
for name, (meta, want) in cases.items():
    ok, why = mk.timings_complete(meta, mp3, words)
    if ok != want:
        bad.append((name, ok, why))
print("OK" if not bad else f"BAD {bad}")
PYP
grep -q "^OK" "$D/complete.txt" && pass "فحص اكتمال المنتج: المانيفست والهاش وعدد الأحداث (6 حالات)" \
  || fail "فحص اكتمال المنتج" "$(head -3 "$D/complete.txt")"

finish
