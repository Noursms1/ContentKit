#!/usr/bin/env bash
# حرق ترجمة. بنستخدم ASS لأنه بيحدد مقاس الشاشة، وSRT مابيعرفهاش.
set -euo pipefail
ffmpeg -y -v error -i "$1" -vf "subtitles=$2" -c:v libx264 -crf 20 -pix_fmt yuv420p \
  -c:a copy -movflags +faststart "$3"
