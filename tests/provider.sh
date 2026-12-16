#!/usr/bin/env bash
# اختبار مزوّد الصور: OpenAI-compatible عن طريق سيرفر وهمي، none، واسم غلط.
set -u
ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
. "$ROOT/tests/lib.sh"
cd "$ROOT" || exit 1
D=/tmp/ck_provider
rm -rf "$D"; mkdir -p "$D"
RUN=./templates/explainer_ar/run.sh
PORT=8731

printf '{"scenes":[{"text":"مشهد بصورة مولّدة.","shot":"medium","scene":"a wooden workbench"}]}' > "$D/s.json"
# صورة فيها ضوضاء عشان تبقى أكبر من حد الـ8000 بايت اللي is_image بيتطلبه
ffmpeg -v error -y -f lavfi -i "color=c=0x336699:s=576x1024,noise=alls=60:allf=t" -frames:v 1 "$D/fake.png"

python3 "$ROOT/tests/mock_images.py" "$PORT" "$D/fake.png" &
MOCK=$!
trap 'kill $MOCK 2>/dev/null' EXIT
sleep 1

CONTENTKIT_IMAGE_API="http://127.0.0.1:$PORT/v1" CONTENTKIT_IMAGE_KEY="test" \
CONTENTKIT_IMAGE_MODEL="test-model" \
  $RUN "$D/s.json" "$D/o.mp4" --silent --no-music --total 3 --images-only \
       --image-provider openai --image-cache "$D/cache" >"$D/l1" 2>&1
if [ -f "$D/cache/manifest.json" ]; then
  N=$(grep -c '"file": "' "$D/cache/manifest.json" || true)
  [ "${N:-0}" -ge 1 ] && pass "مزوّد openai رجّع صورة واتخزنت" ||
    fail "مزوّد openai" "مفيش صورة في المانيفست"
  grep -q "openai" "$D/l1" && pass "المزوّد مطبوع في اللوج" || fail "اللوج" "مفيش سطر مزوّد"
else
  fail "مزوّد openai" "شوف $D/l1"
fi

# none: مفيش توليد، والمشهد بياخد خلفية متدرجة
$RUN "$D/s.json" "$D/n.mp4" --silent --no-music --total 3 --images-only \
     --image-provider none --image-cache "$D/cache2" >"$D/l2" 2>&1
if grep -q "صور من الخدمة: 0/" "$D/l2"; then
  pass "--image-provider none: مفيش توليد"
else
  fail "none" "شوف $D/l2"
fi

# اسم غلط
if $RUN "$D/s.json" "$D/x.mp4" --silent --images-only --image-provider nope >"$D/l3" 2>&1; then
  fail "مزوّد غلط" "المفروض يفشل"
else
  grep -q "مش معروف" "$D/l3" && pass "مزوّد غلط: رسالة عربية" || fail "مزوّد غلط" "رسالة غريبة"
fi

# openai من غير عنوان
if env -u CONTENTKIT_IMAGE_API $RUN "$D/s.json" "$D/y.mp4" --silent --images-only \
     --image-provider openai >"$D/l4" 2>&1; then
  fail "openai بدون API" "المفروض يفشل"
else
  grep -q "CONTENTKIT_IMAGE_API" "$D/l4" && pass "openai بدون عنوان: رسالة واضحة" ||
    fail "openai بدون API" "رسالة غريبة"
fi

finish
