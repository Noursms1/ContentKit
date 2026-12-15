#!/usr/bin/env bash
# تجهيز التعليق الصوتي (مرة واحدة). بيبني venv جوّه المستودع ويثبّت edge-tts.
#   bash tools/tts_setup.sh
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV="$ROOT/.venv-tts"
VER="${EDGE_TTS_VERSION:-7.4.2}"
command -v python3 >/dev/null || { echo "محتاج python3" >&2; exit 1; }
python3 -m venv "$VENV"
"$VENV/bin/pip" install --quiet --upgrade pip
"$VENV/bin/pip" install --quiet "edge-tts==$VER"
echo "تمام. التعليق الصوتي جاهز: $VENV/bin/edge-tts"
echo "التزامن: اضبط EDGE_TTS_VERSION لو عايز نسخة تانية."
echo
echo "الترخيص: كود edge-tts تحت LGPL-3.0 (شوف صفحة المشروع)."
echo "الصوت نفسه بيتولد من خدمة القراءة المستضافة بتاعة مايكروسوفت، واستخدامه"
echo "بيخضع لشروط الخدمة بتاعتهم، ومحتاج إنترنت وقت التوليد."
echo "لو مش عايز أي خدمة خارجية: استخدم --audio-dir بتسجيلك انت."
