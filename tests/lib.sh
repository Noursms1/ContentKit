#!/usr/bin/env bash
# أدوات مشتركة للاختبارات. مش اختبار بنفسه: بيتعمله source.
PASS_N=0
FAIL_N=0
pass() { PASS_N=$((PASS_N + 1)); echo "PASS $1"; }
fail() {
  FAIL_N=$((FAIL_N + 1))
  echo "FAIL $1 :: $2"
  # على GitHub Actions بنطلّع الخطأ كـannotation عشان يبان في الـAPI من غير لوجات
  if [ -n "${GITHUB_ACTIONS:-}" ]; then
    echo "::error::FAIL $1 :: $(echo "$2" | head -1)"
  fi
}
finish() {
  echo
  echo "نجح $PASS_N · فشل $FAIL_N"
  [ "$FAIL_N" -eq 0 ]
}
# مدة الملف بالثواني
d() { ffprobe -v error -show_entries format=duration -of csv=p=0 "$1"; }
# مقارنة برقم قريب. لو أي قيمة فاضية أو مش رقم بنفشل بصوت عالي،
# بدل ما awk يطلع خطأ syntax والاختبار يعدّي كإنه نجح.
near() {
  local a="${1:-}" b="${2:-}" c="${3:-}" v
  for v in "$a" "$b" "$c"; do
    case "$v" in
      "" | *[!0-9.,-]*)
        echo "FAIL near :: قيمة فاضية أو مش رقم: '$a' '$b' '$c'"
        return 1
        ;;
    esac
  done
  awk "BEGIN{exit !(($a-$b)<$c && ($b-$a)<$c)}"
}
# متوسط الصوت في نافذة زمنية، بالـdB (رقم سالب، الأكبر = أعلى)
vol() {
  ffmpeg -hide_banner -ss "$2" -t "$3" -i "$1" -af volumedetect -f null - 2>&1 |
    sed -n 's/.*mean_volume: //p' | sed 's/ dB//'
}
# مسار مجلد الشغل اللي بيطبعه make.py مع --keep
workdir() { sed -n 's/^ملفات الشغل: //p' "$1" | tail -1; }
