#!/usr/bin/env bash
# أدوات مشتركة للاختبارات. مش اختبار بنفسه: بيتعمله source.
PASS_N=0
FAIL_N=0
pass() { PASS_N=$((PASS_N + 1)); echo "PASS $1"; }
fail() { FAIL_N=$((FAIL_N + 1)); echo "FAIL $1 :: $2"; }
finish() {
  echo
  echo "نجح $PASS_N · فشل $FAIL_N"
  [ "$FAIL_N" -eq 0 ]
}
# مدة الملف بالثواني
d() { ffprobe -v error -show_entries format=duration -of csv=p=0 "$1"; }
# مقارنة برقم قريب
near() { awk "BEGIN{exit !(($1-$2)<$3 && ($2-$1)<$3)}"; }
# متوسط الصوت في نافذة زمنية، بالـdB (رقم سالب، الأكبر = أعلى)
vol() {
  ffmpeg -hide_banner -ss "$2" -t "$3" -i "$1" -af volumedetect -f null - 2>&1 |
    sed -n 's/.*mean_volume: //p' | sed 's/ dB//'
}
# مسار مجلد الشغل اللي بيطبعه make.py مع --keep
workdir() { sed -n 's/^ملفات الشغل: //p' "$1" | tail -1; }
