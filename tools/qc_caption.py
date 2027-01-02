#!/usr/bin/env python3
"""QC اتجاه وترتيب الكابشن، مش صندوق بس.

بيشتغل على نفس الكابشن اللي بيتطبع فعلًا: بيستدعي build_ass() من make.py،
ويحرقه بـffmpeg/libass على خلفية سودا، وبعدين **يقيس البكسل**:

  * مكان كل كلمة على الشاشة (مطابقة شكل الكلمة على صورة السطر)،
  * ترتيب الكلمات من الشمال لليمين مقابل مصفوفة الترتيب المتوقعة،
  * اتجاه الحروف داخل الكلمة (لاتيني/أرقام: بالمقارنة مع نسخة معكوسة)،
  * صندوق الكابشن (تحت/فوق/يمين/شمال) مقابل هوامش الستايل وهامش المنصة.

مصفوفة التوقعات (tests/qc/caption_order_matrix.json) بتتكتب **قبل** التشغيل
من قاعدة الاتجاه (Unicode Bidirectional Algorithm)، مش من صورة طلعت من الأداة.
الأداة ما بتعدّلش المصفوفة أبدًا: القياس بيروح في تقرير منفصل.

  python3 tools/qc_caption.py --matrix tests/qc/caption_order_matrix.json \
      --report /tmp/qc/report.json [--repo .] [--keep DIR] [--require-expected]

بترجع 0 لو كل الحالات زي المتوقع، 1 لو فيه اختلاف، 2 لو الأداة نفسها وقعت.
--require-expected بيخلّي أي حالة مش مطابقة للتوقع (حتى لو معكوسة بالكامل)
تفشل: تستخدمه بعد ما اتجاه النص يتصلّح.
"""
import argparse
import importlib.util
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SCHEMA = "contentkit.caption_qc/1"
INK_THRESHOLD = 40          # فوق كده = بكسل فيه حبر (الكابشن أبيض على أسود)
DOWNSCALE = 2               # الصورة بتتصغّر قبل القياس (سرعة مع الاحتفاظ بالشكل)
_LEVELS = bytes(0 if i < INK_THRESHOLD else 1 for i in range(256))
# ترقيم بنشيله من طرف الكلمة قبل مطابقة الشكل: مكان الترقيم بيتغير مع اتجاه
# السطر، وحبره جنب الكلمة بيخلي المطابقة أقل دقة.
_EDGE_PUNCT = "«»\"'()[]{}<>!?:.,;،؛؟-–—…"

# مسار الرسم اللي بيتقاس: libass (الافتراضي في CK) أو pango (طريق ب).
RENDERER = "libass"
_PANGO_SIZE = {}            # حجم معاير لكل ثيم، بيتحسب مرة واحدة


def core_of(token):
    """الكلمة من غير ترقيم الأطراف (لو فضيت، نرجّع الكلمة زي ما هي)."""
    core = str(token).strip(_EDGE_PUNCT).strip()
    return core or str(token)


def load_make(repo):
    """تحميل make.py عشان نستخدم نفس build_ass اللي الرندر بيستخدمه."""
    p = Path(repo).resolve() / "templates" / "explainer_ar" / "make.py"
    if not p.exists():
        sys.exit(f"مفيش make.py على المسار {p}")
    sys.path.insert(0, str(p.parent))
    spec = importlib.util.spec_from_file_location("ck_make", p)
    mk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mk)
    return mk


def run(cmd, cwd=None):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, cwd=cwd)
    if r.returncode != 0:
        raise RuntimeError(f"{' '.join(str(c) for c in cmd)[:200]}\n"
                           f"{r.stderr.decode('utf-8', 'replace')[:400]}")
    return r


def binary_frame(png, w, h):
    """صورة PNG -> ماسك ثنائي (١ = حبر) مصغّر DOWNSCALE مرة."""
    r = run(["ffmpeg", "-v", "error", "-i", str(png),
             "-vf", f"scale=iw/{DOWNSCALE}:ih/{DOWNSCALE}:flags=neighbor",
             "-pix_fmt", "gray", "-f", "rawvideo", "-"])
    sw, sh = w // DOWNSCALE, h // DOWNSCALE
    data = r.stdout
    if len(data) != sw * sh:
        raise RuntimeError(f"الصورة المصغّرة مش {sw}x{sh}: {len(data)} بايت")
    return data.translate(_LEVELS), sw, sh


def ink_bbox(bin_img, w, h):
    """أصغر مستطيل حوالين الحبر: (x0, y0, x1, y1) أو None."""
    x0, y0, x1, y1 = w, h, -1, -1
    for y in range(h):
        row = bin_img[y * w:(y + 1) * w]
        if max(row) == 0:
            continue
        if y < y0:
            y0 = y
        y1 = y
        first = row.find(b"\x01")
        last = row.rfind(b"\x01")
        if first < x0:
            x0 = first
        if last > x1:
            x1 = last
    if x1 < 0:
        return None
    return (x0, y0, x1, y1)


def crop(bin_img, w, box):
    """قص مستطيل من الماسك -> (بايتات مسطّحة، عرض، ارتفاع)."""
    x0, y0, x1, y1 = box
    cw, ch = x1 - x0 + 1, y1 - y0 + 1
    out = bytearray(cw * ch)
    for y in range(ch):
        src = (y0 + y) * w + x0
        out[y * cw:(y + 1) * cw] = bin_img[src:src + cw]
    return bytes(out), cw, ch


def col_profile(flat, w, h):
    prof = [0] * w
    for y in range(h):
        base = y * w
        for x in range(w):
            if flat[base + x]:
                prof[x] += 1
    return prof


def dice(line, lw, lh, ref, rw, rh, x, y):
    """معامل Dice + تغطية المرجع في المكان (x, y) من السطر.

    التغطية (inter / حبر المرجع) هي الأساس: الكلمة اللي جنبها ترقيم أو كلمة
    تانية ما تتفشلش بسبب حبر زيادة في الصندوق.
    """
    if x < 0 or y < 0 or x + rw > lw or y + rh > lh:
        return 0.0, 0.0
    inter = extra = ref_ink = 0
    for ry in range(rh):
        lbase = (y + ry) * lw + x
        rbase = ry * rw
        for rx in range(rw):
            b = ref[rbase + rx]
            if b:
                ref_ink += 1
                if line[lbase + rx]:
                    inter += 1
            elif line[lbase + rx]:
                extra += 1
    if not ref_ink:
        return 0.0, 0.0
    coverage = inter / ref_ink
    d = 2.0 * inter / (ref_ink + inter + extra)
    return coverage, d


def find_token(line, lw, lh, ref, rw, rh):
    """مكان الكلمة في السطر: ترشيح بعمود الحبر ثم تغطية/Dice ثنائي الأبعاد.

    بيرجع (تغطية، Dice، x، y) لأحسن مكان.
    """
    lp = col_profile(line, lw, lh)
    rp = col_profile(ref, rw, rh)
    total = sum(rp) or 1
    cands = []
    for x in range(0, max(1, lw - rw + 1)):
        hit = 0
        for i in range(rw):
            a = lp[x + i]
            b = rp[i]
            hit += a if a < b else b
        cands.append((hit / total, x))
    cands.sort(reverse=True)
    best = (0.0, 0.0, 0, 0)
    for _score, x in cands[:8]:
        for y in range(0, max(1, lh - rh + 1)):
            cov, d = dice(line, lw, lh, ref, rw, rh, x, y)
            if (cov, d) > (best[0], best[1]):
                best = (cov, d, x, y)
    return best


def mirror(flat, w, h):
    out = bytearray(len(flat))
    for y in range(h):
        base = y * w
        row = flat[base:base + w]
        out[base:base + w] = row[::-1]
    return bytes(out)


def karaoke_of(mk, text, theme):
    """سطر كاريوكي (\\k) من كلمات النص، بتوقيت متساوي يبدأ عند صفر.

    المسار ده بيتقاس لوحده لأن الرندر بيستخدمه مع --karaoke.
    """
    words = [(i * 0.6, i * 0.6 + 0.5, w) for i, w in enumerate(text.split())]
    line = mk.karaoke_line(words, 0.0, max(3.0, len(words) * 0.6),
                           theme["accent"], theme["sub_color"])
    return {0: line}


def render_text(mk, text, theme, out_png, work, karaoke=False):
    """كابشن CK نفسه: build_ass -> ffmpeg/libass -> صورة، أو Pango لو اتطلب."""
    if RENDERER == "pango":
        import pango_caption as pc
        key = theme.get("name") or "theme"
        if key not in _PANGO_SIZE:
            _PANGO_SIZE[key] = mk.calibrate_pango_size(theme, work)
        size, _calib = _PANGO_SIZE[key]
        pc.render_line(text, out_png, theme.get("sub_font") or mk.SUB_FAMILY,
                       size, mk.W, mk.H, int(theme["sub_margin_v"]),
                       width_margin=int(theme.get("sub_margin_side")
                                        or mk.SUB_MARGIN_L),
                       color=mk._rgb01(theme["sub_color"]))
        return out_png
    lines = karaoke_of(mk, text, theme) if karaoke else None
    ass = mk.build_ass([{"text": text}], [0.0], [3.0], theme, lines)
    ass_p = work / f"{out_png.stem}.ass"
    ass_p.write_text(ass, encoding="utf-8")
    run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
         "-i", f"color=c=black:s={mk.W}x{mk.H}:d=0.2",
         "-vf", f"subtitles={ass_p.name}", "-frames:v", "1", str(out_png)],
        cwd=str(work))
    return out_png


def theme_of(mk, spec):
    """ثيم من المصفوفة: اسم جاهز أو كائن تعديلات، وبنفس تحجيم main()."""
    base = dict(mk.DEFAULT_THEME)
    if isinstance(spec, str):
        base.update(mk.THEMES.get(spec) or {})
    elif isinstance(spec, dict):
        name = spec.get("base") or "night"
        base.update(mk.THEMES.get(name) or {})
        base.update({k: v for k, v in spec.items() if k != "base" and v is not None})
    base["sub_size"] = max(18, round(float(base["sub_size"]) * mk.H / 1920))
    base["sub_margin_v"] = max(10, round(float(base["sub_margin_v"]) * mk.H / 1920))
    return base


def measure_case(mk, case, theme, matrix, work):
    """قياس حالة: ترتيب الكلمات، اتجاهها، وصندوقها — من البكسل."""
    w, h = mk.W, mk.H
    kara = case.get("style") == "karaoke"
    line_png = render_text(mk, case["text"], theme,
                           work / f"line_{theme.get('name','t')}_{case['id']}.png", work,
                           karaoke=kara)
    line_bin, lw, lh = binary_frame(line_png, w, h)
    full = ink_bbox(line_bin, lw, lh)
    if full is None:
        # الحالة دي فشل بسببها، والتشغيل بيكمل لباقي الحالات (ما بيقعش).
        return {"id": case["id"], "text": case["text"], "verdict": "fail",
                "reasons": ["مفيش كابشن ظاهر في الكادر"], "tokens": [],
                "expected_order": case["visual_order"], "measured_order": [],
                "box": None}
    # حشو ٤px حوالين صندوق السطر: مرجع الكلمة المعزولة ممكن يطلع أطول بـpx
    # أو اتنين من السطر (حافة الحبر/الـantialiasing)، وساعتها dice بيرجع صفر
    # لكل المواضع والكلمة تتفشل من غير عيب حقيقي.
    pad = 4
    full = (max(0, full[0] - pad), max(0, full[1] - pad),
            min(lw - 1, full[2] + pad), min(lh - 1, full[3] + pad))
    line, cw, ch = crop(line_bin, lw, full)

    tokens = []
    for n, tok in enumerate(case["tokens"]):
        ref_text = core_of(tok)
        tok_png = render_text(mk, ref_text, theme,
                              work / f"tok_{theme.get('name','t')}_{case['id']}_{n}.png", work)
        tok_bin, tw, th = binary_frame(tok_png, w, h)
        tbox = ink_bbox(tok_bin, tw, th)
        if tbox is None:
            tokens.append({"token": tok, "score": 0.0, "error": "الكلمة مش ظاهرة"})
            continue
        ref, rw, rh = crop(tok_bin, tw, tbox)
        cov, dsc, fx, fy = find_token(line, cw, ch, ref, rw, rh)
        mcov, mdsc, _mx, _my = find_token(line, cw, ch, mirror(ref, rw, rh), rw, rh)
        direction = (case.get("dirs") or {}).get(tok) or case.get("direction", "rtl")
        entry = {
            "token": tok,
            "match_text": ref_text,
            "score": round(cov, 3),
            "dice": round(dsc, 3),
            "score_mirrored": round(mcov, 3),
            "x": (full[0] + fx + rw / 2.0) * DOWNSCALE,
            "y": (full[1] + fy + rh / 2.0) * DOWNSCALE,
            "w": rw * DOWNSCALE,
            "h": rh * DOWNSCALE,
            "dir": direction,
        }
        if direction in ("ltr", "digits"):
            # الاتجاه داخل الكلمة مقيس فعلًا: المرجع لازم يغلب نسخته المعكوسة
            margin = float(matrix.get("direction_margin", 0.05))
            entry["dir_verified"] = True
            entry["dir_ok"] = cov > mcov + margin
        else:
            # العربي: ترتيب الحروف جوّه الكلمة ما يتقاسش من غير مرجع متصحّح بالـbidi
            entry["dir_verified"] = False
            entry["dir_ok"] = None
        tokens.append(entry)

    matched = [t for t in tokens if "error" not in t]
    # السطور: تجميع بمركز y مع تسامح نص ارتفاع الكلمة. السطر الملتف مسموح
    # لحالة مسماة بس (expected_lines)، والترتيب بيتقاس جوه كل سطر وبعدين
    # السطور من فوق لتحت — مش ترتيب x عام يقدر يخلط سطرين.
    # تسامح السطر = نص حجم خط الكابشن: كلمات السطر الواحد بتختلف مراكزها
    # بحسب نزلاتها وعلوّها، والسطرين بينهم أكتر من كده بكتير.
    row_tol = max(12.0, 0.5 * float(theme["sub_size"]))
    rows = []
    for t in sorted(matched, key=lambda t: t["y"]):
        tol = row_tol
        if rows and abs(t["y"] - rows[-1][0]) <= tol:
            rows[-1][1].append(t)
        else:
            rows.append((t["y"], [t]))
    order = []
    for _y, row in rows:
        order += [t["token"] for t in sorted(row, key=lambda t: t["x"])]
    expected = case["visual_order"]
    min_score = float(matrix.get("min_token_score", 0.55))
    # أقصى عدد سطور مسموح للحالة: الافتراضي سطر واحد، وحالة مسماة تقدر
    # تسمح بسطرين. سطر واحد مش عيب أبدًا، والتجاوز فوق المسموح فشل.
    want_rows = int(case.get("max_lines") or matrix.get("max_rows", 1))
    reasons = []
    verdict = "pass"
    if len(matched) != len(case["tokens"]):
        verdict = "fail"
        reasons.append("مش كل الكلمات اتلقت في الكادر")
    weak = [t["token"] for t in matched if t["score"] < min_score]
    if weak:
        verdict = "fail"
        reasons.append(f"مطابقة ضعيفة ({min_score}): {'، '.join(weak)}")
    if any(t.get("dir_ok") is False for t in matched):
        verdict = "fail"
        reasons.append("اتجاه حروف كلمة (لاتيني/أرقام) مقلوب")
    if len(rows) > want_rows:
        verdict = "fail"
        reasons.append(f"الكابشن نزل على {len(rows)} سطر والمسموح {want_rows}")
    # تداخل: كلمتين في نفس السطر صناديقهم فوق بعض
    for _y, row in rows:
        visual = sorted(row, key=lambda t: t["x"])
        for a, b in zip(visual, visual[1:]):
            overlap = (a["x"] + a.get("w", 0) / 2.0) - (b["x"] - b.get("w", 0) / 2.0)
            if overlap > 2.0:
                verdict = "fail"
                reasons.append(f"تداخل {overlap:.0f}px بين {a['token']} و{b['token']}")
    order_ok = order == expected
    reversed_ok = order == list(reversed(expected))
    if not order_ok:
        if reversed_ok:
            # العيب المعروف: ترتيب معكوس بالكامل — بس ما بيغطّيش على فشل تاني
            # (مطابقة ضعيفة، اتجاه مقلوب، سطور زيادة).
            if verdict == "pass":
                verdict = "reversed"
        else:
            verdict = "fail"
            reasons.append("الترتيب مش زي المتوقع ولا معكوس بالكامل")

    lay = mk.ass_layout(theme)
    return {
        "id": case["id"],
        "text": case["text"],
        "expected_order": expected,
        "measured_order": order,
        "lines_measured": len(rows),
        "max_lines": want_rows,
        "lines": [[t["token"] for t in sorted(r, key=lambda t: t["x"])]
                  for _y, r in rows],
        "order_ok": order_ok,
        "order_reversed": (not order_ok) and reversed_ok,
        "tokens": tokens,
        "verdict": verdict,
        "reasons": reasons,
        "box": {
            "left": full[0] * DOWNSCALE,
            "right": (lw - 1 - full[2]) * DOWNSCALE,
            "top": full[1] * DOWNSCALE,
            "bottom": (lh - 1 - full[3]) * DOWNSCALE,
            "ink_w": (full[2] - full[0] + 1) * DOWNSCALE,
            "ink_h": (full[3] - full[1] + 1) * DOWNSCALE,
            "declared_margin_v": lay["margin_v"],
            "declared_margin_side": lay["margin_l"],
        },
    }


def box_checks(res, theme, matrix):
    """صندوق الكابشن: مطابق للستايل؟ وداخل هامش المنصة؟"""
    b = res["box"]
    lay_v = b["declared_margin_v"]
    lay_s = b["declared_margin_side"]
    size = int(theme["sub_size"])
    # الـASS بيحط قاع الصندوق عند MarginV؛ الحبر بيقعد فوقه بقليل
    style_ok = (lay_v - 12 <= b["bottom"] <= lay_v + round(size * 0.6)
                and b["left"] >= lay_s - 12 and b["right"] >= lay_s - 12)
    plat = matrix.get("platform") or {}
    side_safe = (b["left"] >= plat.get("side_px", 0)
                 and b["right"] >= plat.get("side_px", 0))
    plat_ok = (b["bottom"] >= plat.get("bottom_px", 0)
               and b["left"] >= plat.get("side_px", 0)
               and b["right"] >= plat.get("side_px", 0)
               and b["top"] >= plat.get("top_px", 0))
    return {"style_ok": style_ok, "platform_ok": plat_ok, "side_safe": side_safe,
            "platform": plat.get("name"),
            "need_bottom_px": plat.get("bottom_px"),
            "need_side_px": plat.get("side_px"),
            "need_top_px": plat.get("top_px")}


def ffmpeg_build():
    try:
        out = subprocess.run(["ffmpeg", "-version"], capture_output=True,
                             text=True).stdout.splitlines()
    except OSError:
        return {"version": None, "libass": None}
    head = out[0] if out else ""
    libass = any("libass" in ln for ln in out[:12])
    return {"version": head.strip(), "libass": libass}


def main():
    ap = argparse.ArgumentParser(description="QC اتجاه وترتيب الكابشن")
    ap.add_argument("--matrix", required=True, help="ملف مصفوفة الترتيب المتوقع")
    ap.add_argument("--report", default=None, help="مسار تقرير القياس (JSON)")
    ap.add_argument("--repo", default=".", help="جذر المستودع")
    ap.add_argument("--keep", default=None, help="مجلد نحفظ فيه الصور الوسيطة")
    ap.add_argument("--renderer", choices=["libass", "pango"], default="libass",
                    help="مسار الرسم اللي بيتقاس: libass أو pango")
    ap.add_argument("--require-expected", action="store_true",
                    help="أي حالة مش مطابقة للتوقع تفشل (حتى المعكوسة بالكامل)")
    a = ap.parse_args()

    global RENDERER
    RENDERER = a.renderer
    matrix = json.loads(Path(a.matrix).read_text(encoding="utf-8"))
    if matrix.get("frozen") is not True:
        sys.exit("المصفوفة لازم تكون frozen: true — توقعات مكتوبة قبل التشغيل")
    if any("measured_order" in c or "box" in c for c in matrix.get("cases", [])):
        sys.exit("المصفوفة فيها قياسات. القياس بيتكتب في تقرير منفصل، مش هنا")

    mk = load_make(a.repo)
    mk.SUB_FAMILY = mk.arabic_font_family()
    fmt = matrix.get("format", "9:16")
    mk.W, mk.H, mk.IMG_W, mk.IMG_H = mk.FORMATS[fmt]

    work = Path(a.keep) if a.keep else Path(tempfile.mkdtemp(prefix="ck_qc_"))
    work.mkdir(parents=True, exist_ok=True)
    results = []
    for theme_spec in matrix.get("themes", [{"id": "default", "theme": "night"}]):
        theme = theme_of(mk, theme_spec.get("theme", "night"))
        for case in matrix["cases"]:
            res = measure_case(mk, case, theme, matrix, work)
            res["theme"] = theme_spec["id"]
            res["enforce_platform"] = bool(theme_spec.get("enforce_platform"))
            if res.get("box"):
                res["checks"] = box_checks(res, theme, matrix)
                if not res["checks"]["style_ok"]:
                    res["verdict"] = "fail"
                    res["reasons"].append("صندوق الكابشن مش مطابق لهوامش الستايل")
                # الهوامش الجانبية: لو الثيم مش مفروض عليه فحص المنصة (compact)
                # وبرضه طلع بره المنطقة الآمنة جانبيًا، التقرير لازم يقولها —
                # مش يعدّي ساكت.
                if not res["checks"]["side_safe"]:
                    res.setdefault("warnings", []).append(
                        f"بره منطقة الأمان الجانبية: شمال {res['box']['left']}px · "
                        f"يمين {res['box']['right']}px "
                        f"(المطلوب {res['checks'].get('need_side_px')}px)")
                if res["enforce_platform"] and not res["checks"]["platform_ok"]:
                    res["verdict"] = "fail"
                    res["reasons"].append("صندوق الكابشن خارج هامش المنصة")
            else:
                # مفيش كابشن = مفيش صندوق يتقاس: الحالة تفشل، والباقي يكمل
                res["checks"] = {"style_ok": False, "platform_ok": False,
                                 "side_safe": False,
                                 "platform": (matrix.get("platform") or {}).get("name"),
                                 "need_bottom_px": None, "need_side_px": None,
                                 "need_top_px": None}
                res["verdict"] = "fail"
                if "مفيش كابشن ظاهر في الكادر" not in res.get("reasons", []):
                    res["reasons"].append("مفيش كابشن ظاهر في الكادر")
            results.append(res)

    ok = [r for r in results if r["verdict"] == "pass"]
    rev = [r for r in results if r["verdict"] == "reversed"]
    bad = [r for r in results if r["verdict"] == "fail"]
    report = {
        "schema": SCHEMA,
        "run_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "matrix": str(a.matrix),
        "format": fmt,
        "renderer": a.renderer,
        "pango": (__import__("pango_caption").versions()
                  if a.renderer == "pango" else None),
        "ffmpeg": ffmpeg_build(),
        "summary": {"cases": len(results), "pass": len(ok),
                    "reversed": len(rev), "fail": len(bad)},
        "cases": results,
    }
    if a.report:
        rp = Path(a.report)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                      encoding="utf-8")

    for r in results:
        print(f"[{r['verdict']:8s}] {r['theme']}/{r['id']}")
        print(f"   متوقع: {' '.join(r['expected_order'])}")
        print(f"   مقيس : {' '.join(r['measured_order'])}")
        for t in r["tokens"]:
            if "error" in t:
                print(f"      {t['token']}: {t['error']}")
                continue
            d = ("" if t["dir_ok"] is None
                 else (" · اتجاه صح" if t["dir_ok"] else " · اتجاه مقلوب"))
            print(f"      {t['token']}: تطابق {t['score']:.2f} عند x={t['x']:.0f}{d}")
        b = r.get("box")
        if not b:
            print("   صندوق: مفيش (مفيش كابشن ظاهر)")
        else:
            print(f"   صندوق: تحت {b['bottom']} · فوق {b['top']} · يمين {b['right']} · "
                  f"شمال {b['left']} (الستايل قال MarginV={b['declared_margin_v']})")
        print(f"   هامش المنصة ({r['checks'].get('platform')}): "
              f"{'داخل' if r['checks']['platform_ok'] else 'خارج'}"
              f" — المطلوب تحت {r['checks']['need_bottom_px']} · "
              f"جانب {r['checks']['need_side_px']} · فوق {r['checks']['need_top_px']}")
        for why in r["reasons"]:
            print(f"   ! {why}")
        for w in r.get("warnings", []):
            print(f"   ~ {w}")
    print(f"\nالنتيجة: {len(ok)} صح · {len(rev)} معكوس · {len(bad)} فشل")
    if a.report:
        print(f"التقرير: {a.report}")
    if bad:
        return 1
    if rev and a.require_expected:
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except RuntimeError as e:
        sys.exit(f"أداة QC وقعت: {e}")
