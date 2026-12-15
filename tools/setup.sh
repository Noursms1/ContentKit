#!/usr/bin/env bash
# مفيش تثبيت. السكربت ده بيتأكد إن المتطلبات موجودة وبس.
#   bash tools/setup.sh
set -euo pipefail
echo "== فحص المتطلبات =="
command -v python3 >/dev/null || { echo "محتاج python3 (3.10+)" >&2; exit 1; }
python3 -c 'import sys; assert sys.version_info >= (3,10), sys.version' || {
  echo "محتاج Python 3.10 أو أحدث" >&2; exit 1; }
command -v ffmpeg  >/dev/null || { echo "محتاج ffmpeg على PATH" >&2; exit 1; }
command -v ffprobe >/dev/null || { echo "محتاج ffprobe على PATH" >&2; exit 1; }
echo "   $(python3 -V)"
echo "   $(ffmpeg -version | head -1)"
echo "   libass: $(ffmpeg -hide_banner -filters 2>/dev/null | grep -c ' subtitles ') (لازم 1 على الأقل)"
echo
echo "== مفيش أي تثبيت pip، ولا ملفات تنفيذية، ولا تحميل موديلات =="
echo "== جرّب: bash tests/smoke.sh =="
