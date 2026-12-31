#!/usr/bin/env python3
"""صورة -> SVG (فيكتور) بدون شبكة، بـvtracer (MIT).

    python3 tools/vectorize.py image.jpg              # -> image.svg
    python3 tools/vectorize.py image.jpg -o out.svg
    python3 tools/vectorize.py --check                 # هل المكتبة متثبتة؟

مش potrace: ده GPL-2.0 ومش مناسب لمستودع MIT.
"""
import argparse
import sys
from pathlib import Path


def die(msg):
    sys.exit(f"vectorize: {msg}")


def load():
    try:
        import vtracer
    except ImportError:
        die("محتاج vtracer. ثبّته: pip install vtracer")
    return vtracer


def convert(src, dst, mode="spline", colors=16):
    """vtracer 1.x: Config + convert_file. بنحط اللي المكتبة بتقبله وبس."""
    vtracer = load()
    cfg = vtracer.Config()
    wanted = {"mode": mode, "hierarchical": "stacked", "filter_speckle": 4,
              "color_precision": 6, "layer_difference": 16, "corner_threshold": 60,
              "length_threshold": 4.0, "max_iterations": 10, "splice_threshold": 45,
              "path_precision": 3, "max_colors": colors}
    for k, v in wanted.items():
        try:
            setattr(cfg, k, v)
        except Exception:
            pass
    vtracer.convert_file(str(src), str(dst), cfg)
    return dst


def main():
    ap = argparse.ArgumentParser(description="تحويل صورة لـSVG بـvtracer (MIT)، بدون شبكة")
    ap.add_argument("image", nargs="?", help="صورة PNG أو JPG")
    ap.add_argument("-o", "--out", default=None, help="ملف SVG الناتج")
    ap.add_argument("--mode", choices=["spline", "polygon"], default="spline")
    ap.add_argument("--check", action="store_true", help="يتأكد إن المكتبة متثبتة وخلاص")
    a = ap.parse_args()

    if a.check:
        vtracer = load()
        print(f"vtracer {getattr(vtracer, '__version__', '')} متثبت")
        return
    if not a.image:
        ap.error("محتاج صورة (أو --check)")

    src = Path(a.image).expanduser()
    if not src.exists():
        die(f"مفيش صورة على المسار {src}")
    dst = Path(a.out).expanduser() if a.out else src.with_suffix(".svg")
    convert(src, dst, a.mode)
    size = dst.stat().st_size if dst.exists() else 0
    print(f"{src.name} -> {dst}  ({size // 1024} كيلو)")
    if size < 200:
        die("الـSVG طلع فاضي تقريبًا")
    sys.exit(0)


if __name__ == "__main__":
    main()
