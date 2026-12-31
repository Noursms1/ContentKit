#!/usr/bin/env python3
"""فصل الخلفية (background removal) بدون شبكة.

الموديل: U-2-Net (Apache 2.0، github.com/xuebinqin/U-2-Net) بصيغة ONNX.
الموديل نفسه مش في المستودع (176 ميجا): نزّله مرة بـ --download أو حط مساره
في CONTENTKIT_U2NET.

    python3 tools/cutout.py image.jpg                 # -> image.cutout.png
    python3 tools/cutout.py a.jpg b.jpg -o out/       # دفعة
    python3 tools/cutout.py --download                # تنزيل الموديل بس

بيشتغل على المعالج. لو onnxruntime مش متثبت، بيقولك السطر اللي يثبته.
"""
import argparse
import hashlib
import os
import sys
import urllib.request
from pathlib import Path

MODEL_URL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2net.onnx"
MODEL_SHA256 = ""          # بيتسجل بعد أول تنزيل، ومطبوع في --download
SIZE = 320                 # مقاس إدخال U-2-Net


def die(msg, code=2):
    sys.exit(f"cutout: {msg}")


def model_path(a):
    p = a.model or os.environ.get("CONTENTKIT_U2NET") or ""
    if not p:
        here = Path(__file__).resolve().parent.parent
        p = here / "models" / "u2net.onnx"
    return Path(p).expanduser()


def download(dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    print(f"بننزّل الموديل من {MODEL_URL}")
    with urllib.request.urlopen(MODEL_URL, timeout=300) as r, dst.open("wb") as f:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
    h = hashlib.sha256(dst.read_bytes()).hexdigest()
    print(f"خلص: {dst} ({dst.stat().st_size // (1 << 20)} ميجا)")
    print(f"sha256: {h}")
    return dst


def load_session(path):
    try:
        import onnxruntime as ort
    except ImportError:
        die("محتاج onnxruntime. ثبّته: pip install onnxruntime")
    if not path.exists():
        die(f"مفيش موديل على المسار {path}. نزّله: python3 tools/cutout.py --download")
    so = ort.SessionOptions()
    so.intra_op_num_threads = max(1, (os.cpu_count() or 1))
    so.log_severity_level = 3
    return ort.InferenceSession(str(path), so, providers=["CPUExecutionProvider"])


def remove(session, src, dst):
    import numpy as np
    from PIL import Image

    im = Image.open(src).convert("RGB")
    w, h = im.size
    small = im.resize((SIZE, SIZE), Image.BILINEAR)
    x = np.asarray(small, dtype=np.float32) / 255.0
    x = (x - np.array([0.485, 0.456, 0.406], dtype=np.float32)) / \
        np.array([0.229, 0.224, 0.225], dtype=np.float32)
    x = x.transpose(2, 0, 1)[None, ...]

    name = session.get_inputs()[0].name
    out = session.run(None, {name: x})[0][0][0]
    lo, hi = float(out.min()), float(out.max())
    mask = (out - lo) / (hi - lo) if hi > lo else out
    mask = (mask * 255.0).astype("uint8")

    m = Image.fromarray(mask, mode="L").resize((w, h), Image.BILINEAR)
    rgba = im.convert("RGBA")
    rgba.putalpha(m)
    dst.parent.mkdir(parents=True, exist_ok=True)
    rgba.save(dst)
    return dst


def main():
    ap = argparse.ArgumentParser(description="فصل الخلفية بـU-2-Net (Apache 2.0)، على المعالج")
    ap.add_argument("images", nargs="*", help="صورة أو أكتر")
    ap.add_argument("-o", "--outdir", default=None, help="مجلد الناتج (افتراضي: جنب الأصل)")
    ap.add_argument("--model", default=None, help="مسار u2net.onnx")
    ap.add_argument("--download", action="store_true", help="تنزيل الموديل وخلاص")
    a = ap.parse_args()

    mp = model_path(a)
    if a.download:
        download(mp)
        return
    if not a.images:
        ap.error("محتاج صورة واحدة على الأقل (أو --download)")

    session = load_session(mp)
    outdir = Path(a.outdir).expanduser() if a.outdir else None
    ok = 0
    for raw in a.images:
        src = Path(raw).expanduser()
        if not src.exists():
            print(f"مفيش صورة: {src}")
            continue
        dst = (outdir / f"{src.stem}.cutout.png") if outdir else src.with_suffix(".cutout.png")
        remove(session, src, dst)
        print(f"{src.name} -> {dst}  (خلفية شفافة)")
        ok += 1
    print(f"خلص: {ok}/{len(a.images)}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
