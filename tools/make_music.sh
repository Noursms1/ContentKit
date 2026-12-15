#!/usr/bin/env bash
# موسيقى خلفية مولّدة بالكامل بـFFmpeg: مفيش ملفات لطرف تالت، ومفيش تراخيص.
#   bash tools/make_music.sh                        # كل النغمات الثلاثة
#   bash tools/make_music.sh DIR                    # في مجلد معيّن
#   bash tools/make_music.sh DIR calm               # نغمة واحدة بس
#
# الطول ١٢٠ ثانية، وكل تردد فيها مضاعف لـ 1/120 هرتز، يعني الموجة بتتكرر بالظبط
# كل ١٢٠ ثانية: لما الفيديو يلف الملف مابيبانش قطع ولا كليك.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${1:-$ROOT/templates/explainer_ar/assets/music}"
if [ $# -gt 0 ]; then shift; fi
NAMES=("$@")
if [ ${#NAMES[@]} -eq 0 ]; then NAMES=(calm warm pulse); fi

command -v ffmpeg >/dev/null || { echo "محتاج ffmpeg على PATH" >&2; exit 1; }
mkdir -p "$OUT"
L=120

gen() {  # gen الاسم التعبير الفلاتر
  local name="$1" expr="$2" af="$3" f="$OUT/bed-$1.wav"
  ffmpeg -v error -y -f lavfi -i "aevalsrc=${expr}:s=48000:d=${L}" -af "$af" \
         -c:a pcm_s16le "$f"
  local peak
  peak=$(ffmpeg -hide_banner -i "$f" -af volumedetect -f null - 2>&1 | sed -n 's/.*max_volume: //p')
  echo "  $(basename "$f")  ${L}s  أقصى مستوى ${peak}"
}

for n in "${NAMES[@]}"; do
  case "$n" in
    calm)
      # باد هادي: لا مينور واسع مع اهتزاز بطيء (٠.٠٨ هرتز) وتنافر خفيف
      gen calm \
        '(0.75+0.25*sin(2*PI*0.0833333*t))*(0.14*sin(2*PI*220*t)+0.10*sin(2*PI*261.6333*t)+0.08*sin(2*PI*329.6333*t)+0.05*sin(2*PI*110*t)+0.04*sin(2*PI*330.0583*t))' \
        'lowpass=f=2600,volume=0.75'
      ;;
    warm)
      # أوكتاف أوطى، أنسب لحكاية شخصية أو مشهد داخلي
      gen warm \
        '(0.7+0.3*sin(2*PI*0.05*t))*(0.16*sin(2*PI*146.8333*t)+0.11*sin(2*PI*174.6167*t)+0.07*sin(2*PI*220*t)+0.05*sin(2*PI*293.6667*t)+0.04*sin(2*PI*147.2583*t))' \
        'lowpass=f=1500,volume=0.8'
      ;;
    pulse)
      # نبض خفيف ١٠٠ بيت في الدقيقة: أنسب لمقطع قصير أو إعلان
      gen pulse \
        'pow(0.55+0.45*sin(2*PI*1.6666667*t)\,3)*(0.14*sin(2*PI*110*t)+0.10*sin(2*PI*164.5*t)+0.08*sin(2*PI*220*t))+0.10*sin(2*PI*55*t)' \
        'lowpass=f=1900,volume=0.75'
      ;;
    *)
      echo "اسم مش معروف: $n (المتاح: calm warm pulse)" >&2; exit 2
      ;;
  esac
done

echo
echo "الموسيقى دي مولّدة بالكود اللي فوق، مش مسجّلة ولا مشتراة: مفيش حقوق لطرف تالت"
echo "ومفيش حاجة تتحمّل من الإنترنت. عدّلها براحتك."
