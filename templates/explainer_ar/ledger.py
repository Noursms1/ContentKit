#!/usr/bin/env python3
"""دفتر المدد وبوابة القص الصامت.

كل بناء بيطلّع دفتر مدد: الصوت الخام، الصمت المقصوص، tail_pause، طول الـtimeline،
وطول الناتج. أي فقد غير مفسّر أكبر من TOL بيوقف البناء قبل الرندر، فمفيش MP4
بيطلع من بناء ناقص من غير ما حد يعرف.

محاسبة كل مشهد فيه صوت:

    raw_s ≈ lead_s + trimmed_s + tail_s          (الصمت المقصوص = المقيس)
    speech_end_s = trimmed_s                     (آخر الكلام في المشهد)
    loss_s = trimmed_s - last_word_end_s         (لو فيه توقيتات كلمات)

TOL = 0.25 ثانية: الحد اللي بيتفسّر بفروق ffmpeg والقص نفسه.

المقاس اللي وقف قدامه ده (في القياس الخارجي): صوت خام 24.72s، توقيتات بتخلص
عند 15.16s، ومطابقة 0 من 39 كلمة — النتيجة هنا فشل صريح قبل الرندر، مش فيديو
16.27s بيتكلم بصوت مقطوع.
"""
import json
import re
import time
from difflib import SequenceMatcher

SCHEMA = "contentkit.durations/1"

# الفرق اللي بيتفسّر بحدود الـmilliseconds بتاعة ffmpeg والقص.
TOL = 0.25

# تحت النسبة دي التوقيتات مش لنص المشهد (الحالة المقيسة كانت ٠٪).
MIN_MATCH_RATIO = 0.5
# بين الاتنين: تحذير في الدفتر، مش وقف (أرقام بتتقرا كلام، تشكيل، إلخ).
WARN_MATCH_RATIO = 0.9

_ARABIC_MARKS = re.compile(
    "[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u0640\u200c\u200d\ufeff]")
_ARABIC_DIGITS = {ord(c): str(i) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩")}
_EXT_DIGITS = {ord(c): str(i) for i, c in enumerate("۰۱۲۳۴۵۶۷۸۹")}


def normalize_word(word):
    """توحيد شكل الكلمة للمطابقة: من غير تشكيل ولا ترقيم ولا فروق ألف/يا/ه."""
    w = str(word).translate(_ARABIC_DIGITS).translate(_EXT_DIGITS)
    w = _ARABIC_MARKS.sub("", w)
    for a, b in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ٱ", "ا"), ("ى", "ي"),
                 ("ة", "ه"), ("ؤ", "و"), ("ئ", "ي")):
        w = w.replace(a, b)
    w = "".join(ch for ch in w if ch.isalnum())
    return w.lower()


def words_of(text):
    """كلمات النص بعد التوحيد (اللي المفروض التوقيتات تغطيها)."""
    return [w for w in (normalize_word(t) for t in str(text or "").split()) if w]


def match_timings(timings, text):
    """مطابقة كلمات التوقيت بكلمات السكريبت: matched/expected/ratio.

    ratio = 0 يعني التوقيتات مش للنص ده خالص — ودي حالة فشل، مش تحذير.
    """
    spoken = [normalize_word(w) for (_a, _b, w) in (timings or [])]
    spoken = [w for w in spoken if w]
    script = words_of(text)
    out = {"expected": len(script), "spoken": len(spoken), "matched": 0, "ratio": None}
    if not script:
        return out
    blocks = SequenceMatcher(a=script, b=spoken, autojunk=False).get_matching_blocks()
    out["matched"] = sum(b.size for b in blocks)
    out["ratio"] = round(out["matched"] / len(script), 4)
    return out


def new(video, mode, tolerance=TOL):
    """دفتر فاضي لبناء واحد."""
    return {
        "schema": SCHEMA,
        "built_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "video": str(video),
        "mode": mode,
        # prepared → rendered | failed | stopped. الدفتر ما يفضلش بيقول عدّى
        # لو البناء وقف بعده لأي سبب.
        "status": "prepared",
        "tolerance_s": float(tolerance),
        "scenes": [],
        "audio": {"raw_s": 0.0, "trimmed_s": 0.0, "silence_trimmed_s": 0.0,
                  "tail_pause_s": 0.0},
        "timeline": {"scene_s": 0.0, "holds_s": 0.0, "gaps_s": 0.0,
                     "timeline_s": 0.0, "target_s": None},
        "output": {"duration_s": None, "delta_s": None, "bytes": None},
        "gate": {"ok": False, "failures": [], "warnings": []},
    }


def scene(i, text, raw_s=None, trimmed_s=None, lead_s=0.0, tail_s=0.0,
          tail_pause_s=None, hold_s=0.0, timings=None, timing_meta=None,
          match=None):
    """سطر مشهد في الدفتر ومعاه محاسبته."""
    meta = timing_meta or {}
    s = {
        "i": int(i),
        "text": str(text or ""),
        "raw_s": None if raw_s is None else round(float(raw_s), 4),
        "trimmed_s": None if trimmed_s is None else round(float(trimmed_s), 4),
        "lead_s": round(float(lead_s or 0.0), 4),
        "tail_s": round(float(tail_s or 0.0), 4),
        "tail_pause_s": None if tail_pause_s is None else round(float(tail_pause_s), 4),
        "hold_s": round(float(hold_s or 0.0), 4),
        "silence_trimmed_s": None,
        "residual_s": None,
        "timing_source": meta.get("source"),
        "timing_fingerprint": meta.get("audio_sha256"),
        "timing_note": meta.get("note"),
        "words": None,
        "coverage": None,
        "match": match,
    }
    if raw_s is not None and trimmed_s is not None:
        s["silence_trimmed_s"] = round(float(raw_s) - float(trimmed_s), 4)
        # الفرق بين اللي اتشال فعلاً واللي اتقاس كصمت: لازم يكون صفر تقريبًا.
        s["residual_s"] = round(abs(s["silence_trimmed_s"]
                                    - (s["lead_s"] + s["tail_s"])), 4)
    if timings:
        last_end = max(float(b) for (_a, b, _w) in timings)
        s["words"] = {
            "count": len(timings),
            "first_s": round(min(float(a) for (a, _b, _w) in timings), 3),
            "last_end_s": round(last_end, 3),
        }
        if trimmed_s is not None:
            s["coverage"] = {
                "speech_end_s": round(float(trimmed_s), 3),
                "loss_s": round(float(trimmed_s) - last_end, 4),
            }
    return s


def finalize(led, entries, gaps, target=None):
    """يلف سطور المشاهد والفواصل في دفتر واحد بمجاميع."""
    led["scenes"] = list(entries)
    aud = [(e["trimmed_s"] or 0.0) for e in entries]
    holds = [e["hold_s"] for e in entries]
    led["audio"] = {
        "raw_s": round(sum((e["raw_s"] or 0.0) for e in entries), 4),
        "trimmed_s": round(sum(aud), 4),
        "silence_trimmed_s": round(sum((e["silence_trimmed_s"] or 0.0) for e in entries), 4),
        "tail_pause_s": round(sum((e["tail_pause_s"] or 0.0) for e in entries), 4),
    }
    led["timeline"] = {
        "scene_s": round(sum(aud) + sum(holds), 4),
        "holds_s": round(sum(holds), 4),
        "gaps_s": round(sum(float(g) for g in gaps), 4),
        "timeline_s": round(sum(aud) + sum(holds) + sum(float(g) for g in gaps), 4),
        "target_s": None if target is None else round(float(target), 4),
    }
    return led


def gate(led):
    """بوابة ما قبل الرندر: أي فقد غير مفسّر > TOL = فشل صريح."""
    fails, warns = [], []
    tol = float(led.get("tolerance_s", TOL))
    for e in led.get("scenes", []):
        tag = f"مشهد {e['i']:02d}"
        if e.get("residual_s") is not None and e["residual_s"] > tol:
            fails.append(
                f"{tag}: الصمت المقصوص مش مطابق للمقيس — خام {e['raw_s']:.2f}s، "
                f"مقصوص {e['silence_trimmed_s']:.2f}s، مقيس "
                f"{e['lead_s'] + e['tail_s']:.2f}s (فرق {e['residual_s']:.2f}s > "
                f"{tol:.2f}s)")
        cov = e.get("coverage")
        if cov:
            if cov["loss_s"] > tol:
                fails.append(
                    f"{tag}: توقيتات الكلمات بتخلص عند {e['words']['last_end_s']:.2f}s "
                    f"والصوت {cov['speech_end_s']:.2f}s — فقد غير مفسّر "
                    f"{cov['loss_s']:.2f}s (الحد {tol:.2f}s)")
            elif cov["loss_s"] < -tol:
                fails.append(
                    f"{tag}: توقيتات الكلمات بعد نهاية الصوت بـ{-cov['loss_s']:.2f}s "
                    f"(آخر كلمة {e['words']['last_end_s']:.2f}s، الصوت "
                    f"{cov['speech_end_s']:.2f}s)")
        m = e.get("match") or {}
        if m.get("ratio") is not None:
            if m["ratio"] < MIN_MATCH_RATIO:
                fails.append(
                    f"{tag}: مطابقة الكلمات {m['matched']} من {m['expected']} "
                    f"({m['ratio'] * 100:.0f}%) — التوقيتات مش لنص المشهد")
            elif m["ratio"] < WARN_MATCH_RATIO:
                warns.append(
                    f"{tag}: مطابقة الكلمات {m['matched']} من {m['expected']} "
                    f"({m['ratio'] * 100:.0f}%) — تحت {WARN_MATCH_RATIO * 100:.0f}%، "
                    f"راجع الكاريوكي")
    tl = led.get("timeline") or {}
    if tl.get("timeline_s") is not None:
        total = sum(((e["trimmed_s"] or 0.0) + e["hold_s"]) for e in led["scenes"]) \
            + tl.get("gaps_s", 0.0)
        if abs(total - tl["timeline_s"]) > 0.001:
            fails.append(f"حساب الـtimeline مش متسق: {tl['timeline_s']:.3f}s "
                         f"مقابل {total:.3f}s من المشاهد والفواصل")
    led["gate"] = {"ok": not fails, "failures": fails, "warnings": warns}
    return led["gate"]


def stop(led, reason, stage="pre-render"):
    """البناء وقف صريح بعد ما الدفتر اتكتب: الدفتر يتكتب تاني بحالة stopped."""
    led["status"] = "stopped"
    led["stopped"] = {"stage": stage, "reason": str(reason)}
    led.setdefault("gate", {})
    led["gate"]["ok"] = False
    led["gate"].setdefault("failures", []).append(f"وقوف صريح: {reason}")
    return led


def record_output(led, seconds, size=None):
    """طول الناتج بعد الرندر، ومقارنته بالـtimeline."""
    tl = float(led["timeline"]["timeline_s"])
    led["output"] = {
        "duration_s": None if seconds is None else round(float(seconds), 3),
        "delta_s": None if seconds is None else round(float(seconds) - tl, 3),
        "bytes": size,
    }
    if seconds is None:
        led["status"] = "failed"
        led["gate"]["ok"] = False
        led["gate"]["failures"].append("مش قادر أقيس طول الناتج (ffprobe فشل)")
        return led["gate"]
    tol = float(led.get("tolerance_s", TOL))
    if abs(float(seconds) - tl) > tol:
        led["status"] = "failed"
        led["gate"]["ok"] = False
        led["gate"]["failures"].append(
            f"طول الناتج {float(seconds):.2f}s مش مطابق للـtimeline {tl:.2f}s "
            f"(فرق {float(seconds) - tl:+.2f}s > {tol:.2f}s)")
    else:
        led["status"] = "rendered"
    return led["gate"]


def summary_lines(led):
    """ملخص الدفتر بالعربي للطرفية."""
    a = led.get("audio") or {}
    tl = led.get("timeline") or {}
    out = led.get("output") or {}
    lines = ["دفتر المدد:"]
    if led.get("mode") == "silent":
        lines.append("   صوت: مفيش (بناء صامت) — الأطوال مقدّرة من عدد الكلمات")
    else:
        lines.append(f"   صوت: خام {a.get('raw_s', 0):.2f}s · "
                     f"صمت مقصوص {a.get('silence_trimmed_s', 0):.2f}s · "
                     f"tail_pause {a.get('tail_pause_s', 0):.2f}s · "
                     f"بعد القص {a.get('trimmed_s', 0):.2f}s")
    for e in led.get("scenes", []):
        if e.get("raw_s") is None:
            continue
        bit = [f"مشهد {e['i']:02d}: خام {e['raw_s']:.2f}s",
               f"بعد القص {e['trimmed_s']:.2f}s"]
        if e.get("words"):
            cov = e.get("coverage") or {}
            bit.append(f"توقيتات لآخر {e['words']['last_end_s']:.2f}s")
            if cov.get("loss_s") is not None:
                bit.append(f"فقد {cov['loss_s']:.2f}s")
            m = e.get("match") or {}
            if m.get("ratio") is not None:
                bit.append(f"كلمات {m['matched']}/{m['expected']}")
        lines.append("   " + " · ".join(bit))
    lines.append(f"   timeline: مشاهد {tl.get('scene_s', 0):.2f}s + فواصل "
                 f"{tl.get('gaps_s', 0):.2f}s = {tl.get('timeline_s', 0):.2f}s"
                 + (f" (وقفات مضافة {tl['holds_s']:.2f}s)" if tl.get("holds_s") else ""))
    if out.get("duration_s") is not None:
        lines.append(f"   الناتج: {out['duration_s']:.2f}s "
                     f"(فرق {out['delta_s']:+.2f}s)")
    g = led.get("gate") or {}
    if g.get("ok"):
        lines.append(f"   البوابة: تمام (حد الفقد {led.get('tolerance_s', TOL):.2f}s)")
    else:
        lines.append("   البوابة: فشل")
        lines += [f"      - {f}" for f in g.get("failures", [])]
    for w in g.get("warnings", []):
        lines.append(f"      ! {w}")
    return lines


def write(path, led):
    """كتابة الدفتر جنب الفيديو (JSON)."""
    from pathlib import Path
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(led, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return p
