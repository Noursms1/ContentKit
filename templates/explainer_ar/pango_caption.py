#!/usr/bin/env python3
"""كابشن بـPango/Cairo — طريق (ب).

ليه: libass 0.17.5 على الستاتيك بيرتّب السطر العربي اللي فيه مقطع لاتيني بترتيب
المنطق (L→R) بدل RTL، والعيب في الـrenderer نفسه مش في التلوين. Pango
(HarfBuzz + FriBidi + RAQM) بيرتّب نفس السطر صح، وده مقيس على الحالات الستة
في tests/qc/caption_order_matrix.json.

الوحدة دي بترسم الكابشن (والكلمة الملونة في الكاريوكي) PNG بنفس الخط والحجم
والدقة اللي هيترندر بيهم، وبترجّع صناديق الكلمات مقيسة من نفس الـlayout — مش
تقدير ولا قسمة على عدد الحروف.

قاعدة صارمة: لو عدد الفراغات في السطر مش N-1 لعدد N كلمة، أو الحدود ملتبسة،
بنرفض (CaptionLayoutError) وبنسجل السبب. ما بنخمّنش صندوق ولا بنلوّن جزء من
كلمة جارة.
"""
import sys
from pathlib import Path

# قياس الخط: Pango بياخد وحدات = 1/1024 من البكسل
SCALE = 1024


class CaptionLayoutError(Exception):
    """السطر ما ينفعش يتقسم لكلمات موثوقة (فراغات مش N-1 أو حدود ملتبسة)."""


def _gi():
    import gi
    gi.require_version("Pango", "1.0")
    gi.require_version("PangoCairo", "1.0")
    from gi.repository import Pango, PangoCairo
    return Pango, PangoCairo


def available():
    """(متاح؟، السبب) — Pango + PangoCairo + cairo باينين في البيئة."""
    try:
        import cairo                                    # noqa: F401
        Pango, PangoCairo = _gi()                       # noqa: F401
    except Exception as e:                              # noqa: BLE001
        return False, f"{type(e).__name__}: {e}"
    return True, ""


def versions():
    """نسخ المكتبات اللي الكابشن بيعتمد عليها — بتتسجل مع كل قياس QC."""
    out = {}
    try:
        Pango, _ = _gi()
        out["pango"] = Pango.version_string()
    except Exception as e:                              # noqa: BLE001
        out["pango"] = f"غير متاح ({type(e).__name__})"
    try:
        import cairo
        out["cairo"] = cairo.version
        out["cairo_library"] = cairo.cairo_version_string()
    except Exception:                                   # noqa: BLE001
        out["cairo"] = None
    try:
        import ctypes
        import ctypes.util
        for lib, sym in (("harfbuzz", "hb_version_string"),
                         ("fribidi", "fribidi_version")):
            path = ctypes.util.find_library(lib)
            if not path:
                out[lib] = None
                continue
            try:
                handle = ctypes.CDLL(path)
                fn = getattr(handle, sym, None)
                if fn is None:
                    out[lib] = "موجود (نسخة مش مقروءة)"
                else:
                    fn.restype = ctypes.c_char_p
                    out[lib] = fn().decode("utf-8", "replace")
            except Exception as e:                      # noqa: BLE001
                out[lib] = f"موجود ({type(e).__name__})"
    except Exception:                                   # noqa: BLE001
        pass
    return out


def _font_desc(Pango, family, size_px, bold=False):
    desc = Pango.FontDescription()
    desc.set_family(family)
    desc.set_absolute_size(float(size_px) * SCALE)
    if bold:
        desc.set_weight(Pango.Weight.BOLD)
    return desc


def _layout(Pango, PangoCairo, ctx, text, family, size_px, width_px, bold=False):
    layout = PangoCairo.create_layout(ctx)
    layout.set_font_description(_font_desc(Pango, family, size_px, bold))
    layout.set_text(text, -1)
    layout.set_width(max(1, int(width_px)) * SCALE)
    layout.set_alignment(Pango.Alignment.CENTER)
    layout.set_auto_dir(True)          # الاتجاه من أول حرف قوي (UBA)
    return layout


def word_boxes(text, family, size_px, width_px, bold=False):
    """صناديق الكلمات من نفس الـlayout: [(كلمة، x، y، عرض، ارتفاع)] بوحدات البكسل.

    بيرمي CaptionLayoutError لو عدد الفراغات مش N-1، أو لو كلمتين طلعوا نفس
    الصندوق (حدود ملتبسة).
    """
    Pango, PangoCairo = _gi()
    import cairo
    words = text.split()
    if not words:
        raise CaptionLayoutError("السطر فاضي")
    gaps = len(text) - len(text.replace(" ", ""))
    if gaps != len(words) - 1:
        raise CaptionLayoutError(
            f"عدد الفراغات {gaps} مش {len(words) - 1} لـ{len(words)} كلمة — "
            f"مش هنقسم السطر بالتخمين")
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 8, 8)
    ctx = cairo.Context(surf)
    layout = _layout(Pango, PangoCairo, ctx, text, family, size_px, width_px, bold)
    boxes, idx = [], 0
    for w in words:
        start = text.index(w, idx)
        idx = start + len(w)
        xs, ys = [], []
        # Pango بياخد فهارس بايت (UTF-8) مش فهارس حروف
        b0 = len(text[:start].encode("utf-8"))
        b1 = len(text[:start + len(w)].encode("utf-8"))
        for i in range(b0, b1):
            pos = layout.index_to_pos(i)
            # x/y/width/height بوحدات Pango
            xs.append((pos.x, pos.x + pos.width))
            ys.append((pos.y, pos.y + pos.height))
        if not xs:
            raise CaptionLayoutError(f"كلمة بلا حدود: {w!r}")
        x0 = min(a for a, _b in xs) / SCALE
        x1 = max(b for _a, b in xs) / SCALE
        y0 = min(a for a, _b in ys) / SCALE
        y1 = max(b for _a, b in ys) / SCALE
        boxes.append((w, x0, y0, x1 - x0, y1 - y0))
    # حدود ملتبسة: بنفحص الجيران في الترتيب البصري (يسار→يمين)، لأن ترتيب
    # الكلمات المنطقي في العربي بيتحرك من اليمين للشمال.
    for _w, x0, _y, wd, _h in boxes:
        if wd <= 0:
            raise CaptionLayoutError(f"صندوق بعرض صفر: {_w!r}")
    # السطر الملتف على سطرين بيخلي كلمات في سطور مختلفة تتداخل في x، وده مش
    # تداخل حقيقي. فبنجمّع الكلمات في سطور الأول (بمركز y) وبعدين نفحص كل سطر.
    by_y = sorted(boxes, key=lambda b: b[2] + b[4] / 2.0)
    lines, cur, last = [], [], None
    for b in by_y:
        cy, hh = b[2] + b[4] / 2.0, max(1.0, b[4])
        if last is not None and abs(cy - last) > 0.6 * hh:
            lines.append(cur)
            cur = []
        cur.append(b)
        last = cy
    if cur:
        lines.append(cur)
    for group in lines:
        visual = sorted(group, key=lambda b: b[1])
        for a, b in zip(visual, visual[1:]):
            overlap = (a[1] + a[3]) - b[1]
            if overlap > 2.0:
                raise CaptionLayoutError(
                    f"صناديق متداخلة ({overlap:.1f}px): {a[0]!r} و{b[0]!r}")
    return boxes, layout.get_pixel_size()


def render_line(text, out_png, family, size_px, W, H, margin_v, width_margin=80,
                color=(1.0, 1.0, 1.0), bold=False):
    """رسم سطر كابشن على خلفية شفافة، مع صناديق كلماته (بالبكسل)."""
    Pango, PangoCairo = _gi()
    import cairo
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, int(W), int(H))
    ctx = cairo.Context(surf)
    ctx.set_source_rgba(0, 0, 0, 0)
    ctx.paint()
    layout = _layout(Pango, PangoCairo, ctx, text, family, size_px,
                     W - 2 * width_margin, bold)
    lw, lh = layout.get_pixel_size()
    x = width_margin
    y = max(0, int(H) - int(margin_v) - lh)
    ctx.move_to(x, y)
    ctx.set_source_rgba(*color)
    PangoCairo.show_layout(ctx, layout)
    surf.write_to_png(out_png)
    return {"png": str(out_png), "x": x, "y": y, "w": lw, "h": lh,
            "layout_origin": (x, y)}


def render_word_clips(text, out_dir, family, size_px, W, H, margin_v, color,
                      width_margin=80, pad=8, bold=False):
    """كلمة كلمة بنفس الـlayout: PNG صغير لكل كلمة ملونة في صندوقها.

    القصّ من نفس السطر المرسوم (مش رسم الكلمة لوحدها) عشان شكل الحروف
    المتصلة ما يتغيرش. بيرجّع [{word, png, x, y, w, h}] بإحداثيات الكادر.
    """
    Pango, PangoCairo = _gi()
    import cairo
    boxes, (lw, lh) = word_boxes(text, family, size_px, W - 2 * width_margin, bold)
    ox = width_margin
    oy = max(0, int(H) - int(margin_v) - lh)
    out = []
    for n, (word, bx, by, bw, bh) in enumerate(boxes):
        cw = max(1, int(round(bw)) + 2 * pad)
        ch = max(1, int(round(bh)) + 2 * pad)
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, cw, ch)
        ctx = cairo.Context(surf)
        ctx.set_source_rgba(0, 0, 0, 0)
        ctx.paint()
        layout = _layout(Pango, PangoCairo, ctx, text, family, size_px,
                         W - 2 * width_margin, bold)
        ctx.translate(-(ox + bx) + pad, -(oy + by) + pad)
        ctx.move_to(ox, oy)
        ctx.set_source_rgba(*color)
        PangoCairo.show_layout(ctx, layout)
        png = str(Path(out_dir) / f"word{n:02d}.png")
        surf.write_to_png(png)
        out.append({"word": word, "png": png,
                    "x": int(round(ox + bx)) - pad, "y": int(round(oy + by)) - pad,
                    "w": cw, "h": ch})
    return out


def main():
    import argparse
    import json
    ap = argparse.ArgumentParser(description="كابشن Pango: فحص التوفر والنسخ")
    ap.add_argument("--check", action="store_true", help="اطبع النسخ والتوفر")
    ap.add_argument("--line", default=None, help="سطر للرسم")
    ap.add_argument("--out", default=None, help="ملف PNG الناتج")
    ap.add_argument("--family", default="Noto Naskh Arabic")
    ap.add_argument("--size", type=int, default=84)
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--height", type=int, default=1920)
    ap.add_argument("--margin-v", type=int, default=700)
    a = ap.parse_args()
    ok, why = available()
    if a.check or not a.line:
        print(json.dumps({"available": ok, "reason": why, "versions": versions()},
                         ensure_ascii=False, indent=2))
        return 0 if ok else 2
    if not ok:
        print(f"Pango مش متاح: {why}", file=sys.stderr)
        return 2
    boxes, size = word_boxes(a.line, a.family, a.size, a.width - 160)
    out = render_line(a.line, a.out or "/tmp/pango_line.png", a.family, a.size,
                      a.width, a.height, a.margin_v)
    print(json.dumps({"line": a.line, "line_size": size,
                      "words": [{"w": b[0], "x": round(b[1], 2),
                                 "y": round(b[2], 2), "w_px": round(b[3], 2),
                                 "h_px": round(b[4], 2)} for b in boxes],
                      "render": out}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
