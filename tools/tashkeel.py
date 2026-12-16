#!/usr/bin/env python3
"""تشكيل النص قبل التعليق الصوتي: قاموس + فحص تغطية.

edge-tts مابيديش أي تحكم في النطق (مفيش SSML ولا phoneme، الخيارات بس:
صوت، سرعة، مستوى، نغمة). فالحل الوحيد إننا نبعت النص مشكول، والقاموس ده
بيخليك تصلّح كلمة مرة واحدة وتخلص.

  python3 tools/tashkeel.py check script.json
  python3 tools/tashkeel.py apply in.txt out.txt --lexicon tashkeel.json
"""
import json
import re
import sys
from pathlib import Path

# الحركات والتشكيل: تنوين + فتحة/ضمة/كسرة + شدة + سكون + ألف خنجرية
HARAKAT = set("\u064B\u064C\u064D\u064E\u064F\u0650\u0651\u0652\u0670")
# الكلمة بمعناها هنا: حروف عربية + الحركات جوّاها (عشان "حاجَة" تتحسب كلمة واحدة)
WORD_RE = re.compile(r"[\u0621-\u064A\u0671-\u06D3\u064B-\u0652\u0670]+")
# مجموعة كلمات عربية متصلة بمسافات — الوحدة اللي بنبعتها للتشكيل التلقائي
ARABIC_RUN = re.compile(r"[\u0621-\u064A\u0671-\u06D3\u064B-\u0652\u0670]+"
                        r"(?:[ \t]+[\u0621-\u064A\u0671-\u06D3\u064B-\u0652\u0670]+)*")


def has_haraka(word):
    return any(ch in HARAKAT for ch in word)


def words_of(text):
    return WORD_RE.findall(text)


def coverage(text):
    """نسبة الكلمات المشكولة، وأكتر الكلمات اللي مفيهاش تشكيل."""
    words = words_of(text)
    if not words:
        return {"total": 0, "vocalised": 0, "percent": 0.0, "missing": []}
    missing = {}
    vocalised = 0
    for w in words:
        if has_haraka(w):
            vocalised += 1
        else:
            missing[w] = missing.get(w, 0) + 1
    top = sorted(missing.items(), key=lambda kv: (-kv[1], kv[0]))
    return {"total": len(words), "vocalised": vocalised,
            "percent": 100.0 * vocalised / len(words),
            "missing": top}


# --- تشكيل تلقائي (اختياري تمامًا) ---------------------------------------
# المكتبة مش جزء من اعتماديات القالب: اللي عايزها بيثبتها لوحده.
AUTO_HINT = ("التشكيل التلقائي محتاج مكتبة CATT (اختيارية، مش جزء من القالب):\n"
             "   pip install catt-tashkeel\n"
             "   وبعدها شغّل نفس الأمر تاني. من غيرها كل حاجة تانية شغالة عادي.")
AUTO_MODEL = None


def auto_available():
    try:
        import catt_tashkeel  # noqa: F401
    except ImportError:
        return False
    return True


def auto_vocalise(text):
    """بيشكّل النص بمكتبة CATT. بيرفع SystemExit برسالة عربية لو المكتبة مش مثبتة.

    CATT بيشيل أي حاجة مش عربية (ترقيم، أرقام، إنجليزي)، فبنبعتله كل مجموعة
    كلمات عربية لوحدها وبنسيب باقي النص زي ما هو بالحرف.
    """
    global AUTO_MODEL
    try:
        from catt_tashkeel import CATTEncoderDecoder
    except ImportError:
        raise SystemExit(AUTO_HINT)
    if AUTO_MODEL is None:
        AUTO_MODEL = CATTEncoderDecoder()
    out = []
    pos = 0
    for m in ARABIC_RUN.finditer(text):
        out.append(text[pos:m.start()])
        out.append(AUTO_MODEL.do_tashkeel(m.group(0)))
        pos = m.end()
    out.append(text[pos:])
    return "".join(out)


def load_lexicon(path):
    """قاموس بسيط: {"كلمة": "الكلمة مشكولة"}."""
    p = Path(path)
    if not p.exists():
        raise SystemExit(f"مفيش ملف قاموس على المسار {p}")
    try:
        data = json.loads(p.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as e:
        raise SystemExit(f"قاموس التشكيل مش JSON سليم: {p}\n"
                         f"   السطر {e.lineno}، العمود {e.colno}: {e.msg}")
    if not isinstance(data, dict):
        raise SystemExit(f"قاموس التشكيل لازم يكون كائن JSON: {p}")
    clean = {}
    for k, v in data.items():
        if k.startswith("_"):
            continue
        if not isinstance(k, str) or not isinstance(v, str) or not v.strip():
            raise SystemExit(f"قاموس التشكيل: المفتاح والقيمة لازم يكونوا نصوص — "
                             f"عند \"{k}\"")
        clean[k] = v
    return clean


def apply_lexicon(text, lexicon):
    """بيستبدل الكلمات بالنسخة المشكولة من القاموس، وبيعيد النص + عدد الاستبدالات."""
    if not lexicon:
        return text, 0
    count = 0

    def sub(m):
        nonlocal count
        w = m.group(0)
        if w in lexicon:
            count += 1
            return lexicon[w]
        return w

    return WORD_RE.sub(sub, text), count


def report(text, lexicon=None):
    """ملخص تغطية التشكيل، بالنص الأصلي وبعد القاموس."""
    before = coverage(text)
    after = before
    applied = 0
    if lexicon:
        new_text, applied = apply_lexicon(text, lexicon)
        after = coverage(new_text)
    lines = [f"   تشكيل: {before['vocalised']}/{before['total']} كلمة مشكولة "
             f"({before['percent']:.0f}%) قبل القاموس"]
    if lexicon:
        lines.append(f"   القاموس: {applied} استبدال → "
                     f"{after['vocalised']}/{after['total']} "
                     f"({after['percent']:.0f}%)")
    if after["missing"]:
        sample = "، ".join(w for w, _ in after["missing"][:12])
        lines.append(f"   كلمات من غير تشكيل (خطر نطق): {sample}")
        lines.append("   صلّحها في القاموس لو نطقها غلط.")
    return "\n".join(lines)


def main(argv):
    if len(argv) < 3:
        sys.exit("الاستخدام: tashkeel.py check FILE [--lexicon L] | "
                 "apply IN OUT [--lexicon L]")
    cmd, src = argv[1], Path(argv[2])
    lex_path = None
    if "--lexicon" in argv:
        lex_path = argv[argv.index("--lexicon") + 1]
    lexicon = load_lexicon(lex_path) if lex_path else {}

    if not src.exists():
        sys.exit(f"مفيش ملف على المسار {src}")
    raw = src.read_text(encoding="utf-8-sig")
    if src.suffix == ".json":
        try:
            data = json.loads(raw)
            texts = [str(sc.get("text", "")) for sc in data.get("scenes", [])]
        except json.JSONDecodeError as e:
            sys.exit(f"الملف مش JSON سليم: {src} ({e.lineno}:{e.colno})")
    else:
        texts = [ln for ln in raw.splitlines() if ln.strip() and not ln.startswith("#")]

    text = "\n".join(texts)
    if cmd == "check":
        print(report(text, lexicon))
        return
    if cmd == "apply":
        out = Path(argv[3])
        new_text, applied = apply_lexicon(text, lexicon)
        out.write_text(new_text, encoding="utf-8")
        print(f"اتكتب {out} ({applied} استبدال)")
        return
    sys.exit(f"أمر مش معروف: {cmd}")


if __name__ == "__main__":
    main(sys.argv)
