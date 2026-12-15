#!/usr/bin/env bash
# يولّد صور الأمثلة (من صنعنا، مفيش مواد حد تاني) بالـFFmpeg بس.
#   bash samples/make_images.sh
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
mk() { # اسم، لون1، لون2، شكل
  ffmpeg -y -v error -f lavfi -i "gradients=s=1080x1920:c0=$2:c1=$3:d=1:speed=0" \
    -vf "$4" -frames:v 1 "$1.jpg"
  echo "  $1.jpg"
}
mk sample_coffee 0x2B1B12 0xC28E4B \
  "drawgrid=w=90:h=90:t=2:c=0xFFFFFF@0.06,drawbox=x=140:y=760:w=800:h=520:color=0x3E2723@0.9:t=fill,drawbox=x=140:y=760:w=800:h=16:color=0xF0B43C@1:t=fill,drawbox=x=470:y=620:w=140:h=140:color=0xFFFFFF@0.25:t=fill"
mk sample_street 0x102A43 0x2F6F8F \
  "drawgrid=w=72:h=72:t=2:c=0xFFFFFF@0.07,drawbox=x=0:y=1180:w=1080:h=740:color=0x0B1E2D@0.95:t=fill,drawbox=x=120:y=980:w=180:h=200:color=0xF0B43C@0.85:t=fill,drawbox=x=380:y=900:w=180:h=280:color=0x4ECDC4@0.8:t=fill,drawbox=x=640:y=1020:w=180:h=160:color=0xFFFFFF@0.55:t=fill"
mk sample_envelope 0x1B2A1B 0x3F6B4A \
  "drawgrid=w=120:h=120:t=2:c=0xFFFFFF@0.06,drawbox=x=250:y=700:w=580:h=380:color=0xF5F0E6@0.95:t=fill,drawbox=x=250:y=700:w=580:h=380:color=0x8B5E34@1:t=6,drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:text='10':fontsize=180:fontcolor=0x8B5E34:x=(w-text_w)/2:y=790"
echo "الصور جاهزة."
