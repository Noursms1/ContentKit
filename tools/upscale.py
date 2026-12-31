#!/usr/bin/env python3
"""تكبير صورة على المعالج.

محرّكين:
  ffmpeg      (افتراضي) تقريب Lanczos. شغال على أي جهاز، مش بيهبد تفاصيل.
  realesrgan  موديل حقيقي (BSD 3-Clause) لو الأدوات متثبتة، وإلا بيقولك.

    python3 tools/upscale.py in.jpg                 # 2x بـffmpeg
    python3 tools/upscale.py in.jpg --target 2048   # لأقرب مقاس 2048 في العرض
    python3 tools/upscale.py in.jpg --engine realesrgan

مش Upscayl: ده AGPL-3.0 ومش مناسب كمكتبة جوه مستودع MIT.
"""
import argparse
import resource
import shutil
import subprocess
import sys
import time
from pathlib import Path


def die(msg):
    sys.exit(f"upscale: {msg}")


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                          "-show_entries", "stream=width,height", "-of", "csv=p=0",
                          str(path)], capture_output=True, text=True)
    if out.returncode != 0:
        die(f"ffprobe فشل على {path}")
    w, h = out.stdout.strip().split(",")[:2]
    return int(w), int(h)


def run(cmd):
    t0 = time.time()
    r = subprocess.run(cmd, capture_output=True, text=True)
    dt = time.time() - t0
    rss = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024.0   # ميجا
    if r.returncode != 0:
        die(f"{cmd[0]} فشل: {r.stderr.strip()[:300]}")
    return dt, rss


def upscale_ffmpeg(src, dst, w, h):
    return run(["ffmpeg", "-y", "-v", "error", "-i", str(src),
                "-vf", f"scale={w}:{h}:flags=lanczos", str(dst)])


def upscale_realesrgan(src, dst, scale):
    exe = shutil.which("realesrgan-ncnn-vulkan")
    if not exe:
        die("مفيش realesrgan-ncnn-vulkan في PATH. نزّله من مشروع Real-ESRGAN "
            "(BSD 3-Clause) أو استخدم --engine ffmpeg")
    return run([exe, "-i", str(src), "-o", str(dst), "-s", str(scale)])


def main():
    ap = argparse.ArgumentParser(description="تكبير صورة على المعالج")
    ap.add_argument("image")
    ap.add_argument("-o", "--out", default=None)
    ap.add_argument("--engine", choices=["ffmpeg", "realesrgan"], default="ffmpeg")
    ap.add_argument("--scale", type=int, default=2)
    ap.add_argument("--target", type=int, default=None, help="عرض نهائي بالبكسل (بدل --scale)")
    a = ap.parse_args()

    src = Path(a.image).expanduser()
    if not src.exists():
        die(f"مفيش صورة على المسار {src}")
    w, h = probe(src)
    if a.target:
        scale = max(1.0, a.target / float(w))
        ow, oh = int(round(w * scale)), int(round(h * scale))
    else:
        ow, oh = w * a.scale, h * a.scale
    dst = Path(a.out).expanduser() if a.out else src.with_name(f"{src.stem}@{ow}x{oh}.png")

    if a.engine == "realesrgan":
        dt, rss = upscale_realesrgan(src, dst, max(2, int(round(ow / w))))
    else:
        dt, rss = upscale_ffmpeg(src, dst, ow, oh)

    got_w, got_h = probe(dst)
    print(f"{src.name} {w}x{h} -> {dst.name} {got_w}x{got_h}  "
          f"({dt:.2f} ثانية، ذروة ذاكرة {rss:.0f} ميجا، محرّك {a.engine})")
    if (got_w, got_h) != (ow, oh):
        die(f"المقاس الناتج مش زي المطلوب: {got_w}x{got_h} بدل {ow}x{oh}")


if __name__ == "__main__":
    main()
