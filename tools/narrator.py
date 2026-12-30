#!/usr/bin/env python3
"""بروفايل الحكّاء: DNA التعبير كبيانات، والقالب بيقراه بدل ما يكون جوّه برومبت.

الطريقة متاخدة من مهارة Nuwa (github.com/alchaincyf/nuwa-skill، MIT): بتستخلص
إزاي الشخص بيفكّر — نماذج عقلية، قواعد قرار، DNA تعبير، أنماط بيرفضها، وحدود
صريحة — وتطلّعها حاجة بتشتغل، مش وصف.

هنا البروفايل ملف JSON في templates/explainer_ar/profiles/، والموديول ده بيقراه،
وبيلاقي السطور اللي بتكسر قواعده قبل ما الفيديو يتعمل:

  python3 tools/narrator.py check script.json --profile egy-shabi
  python3 tools/narrator.py show  --profile egy-shabi

اللي الكود بيقيسه: فصحى، طول السطر، إن التعليق يزوّد معلومة على الكابشن،
الحشو، الكلام عن الصورة بدل الحكاية. اللي مابيقيسهوش: لو النكتة مضحكة،
ولو اللهجة مظبوطة ١٠٠٪ — ده في حدود البروفايل نفسها، وبيتحكم بالودن.
"""
import argparse
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PROFILE_DIR = REPO / "templates" / "explainer_ar" / "profiles"

# الحركات والتطويل: بنشيلهم قبل المقارنة عشان "حكاية" و"حكايه" يتحسبوا كلمة واحدة
HARAKAT = set("\u064B\u064C\u064D\u064E\u064F\u0650\u0651\u0652\u0670\u0640")
WORD_RE = re.compile(r"[\u0621-\u064A\u0671-\u06D3]+")
SENTENCE_RE = re.compile(r"[.!؟?…]+")

REQUIRED = ["id", "name", "language", "expression", "anti_patterns", "boundaries"]
REQUIRED_EXPRESSION = ["rhythm", "voice", "captions"]
CAPTION_SOURCES = ("text", "narration")


class BadProfile(Exception):
    """بروفايل غلط أو مش موجود، برسالة عربية واضحة."""


# ===== قراءة البروفايل والتحقق من شكله =====
def resolve(name_or_path):
    """اسم بروفايل من المجلد، أو مسار ملف. بيرجع المسار."""
    raw = str(name_or_path or "").strip()
    if not raw:
        raise BadProfile("مفيش اسم بروفايل. المتاح: "
                         + (", ".join(sorted(p.stem for p in PROFILE_DIR.glob("*.json")))
                            or "مفيش ولا بروفايل"))
    p = Path(raw).expanduser()
    if p.is_file():
        return p
    cand = PROFILE_DIR / (raw if raw.endswith(".json") else raw + ".json")
    if cand.is_file():
        return cand
    avail = ", ".join(sorted(x.stem for x in PROFILE_DIR.glob("*.json"))) or "مفيش"
    raise BadProfile(f'مفيش بروفايل حكّاء بالاسم "{raw}".\n'
                     f"   المتاح: {avail}\n"
                     f"   أو حط مسار ملف JSON كامل.")


def load_profile(name_or_path):
    """بيقرا البروفايل ويتأكد إن كل اللي الكود محتاجه موجود. بيرمي BadProfile."""
    path = resolve(name_or_path)
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as e:
        raise BadProfile(f"ملف البروفايل مش JSON سليم: {path}\n"
                         f"   السطر {e.lineno}، العمود {e.colno}: {e.msg}")
    except OSError as e:
        raise BadProfile(f"مش قادر أقرا البروفايل {path}: {e}")
    if not isinstance(data, dict):
        raise BadProfile(f"البروفايل {path.name} لازم يكون كائن JSON.")
    missing = [k for k in REQUIRED if k not in data]
    if missing:
        raise BadProfile(f"البروفايل {path.name} ناقصه: {', '.join(missing)}\n"
                         f"   شوف templates/explainer_ar/profiles/README.md للشكل.")
    exp = data["expression"]
    if not isinstance(exp, dict):
        raise BadProfile(f"البروفايل {path.name}: \"expression\" لازم يكون كائن.")
    missing = [k for k in REQUIRED_EXPRESSION if k not in exp]
    if missing:
        raise BadProfile(f"البروفايل {path.name}: \"expression\" ناقصه: "
                         f"{', '.join(missing)}")
    rhythm = exp["rhythm"]
    max_words = rhythm.get("max_words_per_line") if isinstance(rhythm, dict) else None
    if not isinstance(max_words, int) or max_words < 4:
        raise BadProfile(f"البروفايل {path.name}: rhythm.max_words_per_line لازم رقم "
                         f"صحيح ٤ أو أكتر (طلع {max_words!r}).")
    src = (exp["captions"] or {}).get("source", "text")
    if src not in CAPTION_SOURCES:
        raise BadProfile(f"البروفايل {path.name}: captions.source لازم واحد من "
                         f"{', '.join(CAPTION_SOURCES)} (طلع \"{src}\").")
    if not isinstance(data["anti_patterns"], list) or not data["anti_patterns"]:
        raise BadProfile(f"البروفايل {path.name}: \"anti_patterns\" لازم قائمة فيها "
                         f"قاعدة واحدة على الأقل.")
    for ap in data["anti_patterns"]:
        if not isinstance(ap, dict) or not ap.get("id"):
            raise BadProfile(f"البروفايل {path.name}: كل نمط مرفوض لازم يكون كائن "
                             f"فيه \"id\".")
        kind = ap.get("kind", "regex")
        if kind == "regex":
            pats = ap.get("detect")
            if not isinstance(pats, list) or not pats:
                raise BadProfile(f'البروفايل {path.name}: النمط "{ap["id"]}" محتاج '
                                 f'"detect" فيه تعبير نمطي واحد على الأقل.')
            for pat in pats:
                try:
                    re.compile(pat)
                except re.error as e:
                    raise BadProfile(f'البروفايل {path.name}: النمط "{ap["id"]}" فيه '
                                     f"تعبير نمطي غلط ({pat}): {e}")
        elif kind == "advance":
            if not isinstance(ap.get("min_new_content_words", 1), int):
                raise BadProfile(f'البروفايل {path.name}: "{ap["id"]}": '
                                 f"min_new_content_words لازم رقم صحيح.")
        elif kind == "source":
            fields = ap.get("fields", ["facts", "scene"])
            if not isinstance(fields, list) or not fields or \
                    not all(isinstance(f, str) and f for f in fields):
                raise BadProfile(f'البروفايل {path.name}: "{ap["id"]}": '
                                 f'"fields" لازم قائمة أسماء حقول في المشهد.')
        else:
            raise BadProfile(f'البروفايل {path.name}: النمط "{ap["id"]}" نوعه '
                             f'"{kind}" مش معروف (regex أو advance أو source).')
    if not isinstance(data["boundaries"], list) or not data["boundaries"]:
        raise BadProfile(f"البروفايل {path.name}: \"boundaries\" لازم قائمة — الحدود "
                         f"جزء من البروفايل مش حاشية.")
    data["_path"] = str(path)
    return data


# ===== أدوات نص =====
def _norm(word):
    """تطبيع بسيط: شيل الحركات، ووحّد الألف والياء والتاء المربوطة."""
    w = "".join(ch for ch in str(word) if ch not in HARAKAT)
    return (w.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
             .replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و")
             .replace("ئ", "ي"))


def words_of(text):
    return WORD_RE.findall(str(text or ""))


def _cmp(word):
    """تطبيع للمقارنة: شيل «ال» التعريف.

    «و»/«ف» مش بتتشال هنا: «ولاد» لو اتشالت منها الواو تبقى «لاد» وتتحسب كلمة
    جديدة، وده غلط في الاتجاه التاني. الواو بتتشال وقت المقارنة بس، ولما يكون
    الباقي موجود فعلًا في النص اللي بنقارن بيه — شوف _matches.
    """
    w = _norm(word)
    if len(w) > 3 and w.startswith("ال"):
        w = w[2:]
    return w


def _matches(word, reference):
    """هل الكلمة موجودة في المرجع، مع اعتبار «و»/«ف» الملزوقة في الأول؟

    «وزيادة» بتتحسب تكرار لـ«زيادة» لو «زيادة» موجودة في المرجع، و«ولاد»
    مابتتحولش لـ«لاد» لأن «لاد» مش موجودة.
    """
    if word in reference or _cmp(word) in reference:
        return True
    if len(word) > 3 and word[0] in "وف":
        rest = word[1:]
        if rest in reference or _cmp(rest) in reference:
            return True
    return False


def content_words(text, stopwords):
    """كلمات فيها معنى: من غير أدوات الربط، ومطبوعة للتجميع والمقارنة."""
    stop = {_cmp(w) for w in stopwords}
    out = []
    for w in words_of(text):
        c = _cmp(w)
        if len(c) <= 1 or c in stop:
            continue
        # «وعشان» و«وبعد»: واو ملزوقة على أداة ربط، مش كلمة معنى
        if len(c) > 3 and c[0] in "وف" and _cmp(c[1:]) in stop:
            continue
        out.append(c)
    return out


def spoken_line(scene, profile=None):
    """السطر اللي بيتقال بصوت: narration لو موجود، وإلا الكابشن نفسه."""
    narr = str((scene or {}).get("narration") or "").strip()
    return narr or str((scene or {}).get("text") or "").strip()


def caption_line(scene, profile):
    """السطر اللي بيتحرق على الفيديو، حسب سياسة الكابشن في البروفايل."""
    src = ((profile or {}).get("expression", {}).get("captions") or {}).get("source", "text")
    if src == "narration":
        return spoken_line(scene, profile)
    return str((scene or {}).get("text") or "").strip()


def _stopwords(profile):
    adv = (profile.get("expression", {}).get("advance") or {})
    return adv.get("stopwords") or []


def _finding(rule, level, scene, message, sample=""):
    return {"rule": rule, "level": level, "scene": scene,
            "message": message, "sample": str(sample)}


def _compiled(profile):
    out = []
    for ap in profile["anti_patterns"]:
        kind = ap.get("kind", "regex")
        pats = [re.compile(x) for x in ap.get("detect", [])] if kind == "regex" else []
        out.append((ap, kind, pats))
    return out


# ===== الفحص =====
def check_line(profile, line, scene=None):
    """سطر واحد ضد كل قواعد البروفايل. بيرجع قائمة ملاحظات."""
    findings = []
    text = " ".join(str(line or "").split())
    if not text:
        return [_finding("empty_line", "error", scene, "السطر فاضي.")]
    words = words_of(text)
    rhythm = profile["expression"]["rhythm"]
    max_words = rhythm["max_words_per_line"]
    if len(words) > max_words:
        findings.append(_finding(
            "rhythm", "error", scene,
            f"{len(words)} كلمة في سطر واحد، والحد {max_words}. "
            f"اقطع الجملة على مشهدين، أو شيل اللي مش لازم.",
            text))
    min_words = rhythm.get("min_words_per_line")
    if isinstance(min_words, int) and len(words) < min_words:
        findings.append(_finding(
            "rhythm_short", "warn", scene,
            f"سطر قصير ({len(words)} كلمة) — ساعات ده أحسن حاجة، بس اتأكد إنه "
            f"بيقول حاجة.", text))
    max_sent = rhythm.get("max_sentences")
    if isinstance(max_sent, int):
        n = len([s for s in SENTENCE_RE.split(text) if s.strip()])
        if n > max_sent:
            findings.append(_finding(
                "rhythm", "error", scene,
                f"{n} جمل في مشهد واحد، والحد {max_sent}. فكرة واحدة لكل مشهد.",
                text))

    for ap, kind, pats in _compiled(profile):
        if kind != "regex":
            continue
        for pat in pats:
            m = pat.search(text)
            if m:
                findings.append(_finding(
                    ap["id"], ap.get("level", "error"), scene,
                    ap.get("message") or f"مخالف لقاعدة {ap['id']}.",
                    m.group(0)))
                break

    avoid = (profile["expression"].get("vocabulary") or {}).get("avoid") or []
    if avoid:
        avoid_n = {_norm(w) for w in avoid}
        hits = sorted({w for w in words if _norm(w) in avoid_n})
        if hits:
            findings.append(_finding(
                "msa_word", "warn", scene,
                f"كلمات فصحى: {'، '.join(hits)} — بدّلها بكلمة من العامية اللي "
                f"الحكّاء بيقولها.", "، ".join(hits)))
    return findings


def _advance_findings(profile, ap, scene, index):
    """هل التعليق بيزوّد معلومة على الكابشن، ولا بيقراه؟"""
    level = ap.get("level", "error")
    caption = str((scene or {}).get("text") or "").strip()
    narration = str((scene or {}).get("narration") or "").strip()
    if not narration:
        if ap.get("require_narration", True):
            return [_finding(
                ap["id"], level, index,
                ap.get("message_missing")
                or "مفيش \"narration\": التعليق هيقرا الكابشن بالحرف. اكتب سطر "
                   "الحكّاء في \"narration\"، وسيب \"text\" كابشن قصير.",
                caption)]
        return []
    stop = _stopwords(profile)
    ref = set(content_words(caption, stop))
    new = [w for w in content_words(narration, stop) if not _matches(w, ref)]
    need = int(ap.get("min_new_content_words", 2))
    if len(new) < need:
        return [_finding(
            ap["id"], level, index,
            ap.get("message")
            or f"التعليق بيقول نفس كلام الكابشن (معلومة جديدة: {len(new)}، "
               f"المطلوب {need}). زوّد سبب، نتيجة، اعتراض، أو تفصيلة مش في الصورة.",
            f"كابشن: {caption} · تعليق: {narration}")]
    return []


def _scene_sources(scene, fields):
    """نص المصادر المعلنة للمشهد: قائمة facts، أو وصف المشهد، أو غيرهما."""
    parts = []
    for f in fields:
        v = (scene or {}).get(f)
        if isinstance(v, list):
            parts.extend(str(x) for x in v if str(x).strip())
        elif isinstance(v, str) and v.strip():
            parts.append(v)
    return " ".join(parts)


def _source_findings(profile, ap, scene, index):
    """كل معلومة جديدة في السطر لازم يكون لها مصدر في المشهد."""
    narration = str((scene or {}).get("narration") or "").strip()
    if not narration:
        return []
    stop = _stopwords(profile)
    caption = str((scene or {}).get("text") or "")
    ref = set(content_words(caption, stop))
    new = [w for w in content_words(narration, stop) if not _matches(w, ref)]
    have = set(content_words(_scene_sources(scene, ap.get("fields")
                                           or ["facts", "scene"]), stop))
    missing = []
    for w in new:
        if not _matches(w, have) and w not in missing:
            missing.append(w)
    if not missing:
        return []
    return [_finding(
        ap["id"], ap.get("level", "error"), index,
        (ap.get("message") or "السطر فيه معلومة مالهاش مصدر في السكربت.")
        + f" (بلا مصدر: {'، '.join(missing)})",
        "، ".join(missing))]


def check_script(profile, scenes):
    """كل المشاهد: السطور + قاعدة التقدّم + البداية والنهاية."""
    findings = []
    for i, sc in enumerate(scenes, 1):
        findings.extend(check_line(profile, spoken_line(sc, profile), i))
        for ap, kind, _ in _compiled(profile):
            if kind == "advance":
                findings.extend(_advance_findings(profile, ap, sc, i))
            elif kind == "source":
                findings.extend(_source_findings(profile, ap, sc, i))
    exp = profile["expression"]
    if scenes:
        first = spoken_line(scenes[0], profile)
        last = spoken_line(scenes[-1], profile)
        op = exp.get("openers") or {}
        if op.get("values") and not any(first.startswith(v) for v in op["values"]):
            findings.append(_finding(
                "opening", op.get("level", "warn"), 1,
                op.get("message")
                or f"البداية مش من أشكال البداية اللي الحكّاء بيفتح بيها: "
                   f"{'، '.join(op['values'][:6])}…", first))
        cl = exp.get("closers") or {}
        if cl.get("values") and not any(v in last for v in cl["values"]):
            findings.append(_finding(
                "closing", cl.get("level", "warn"), len(scenes),
                cl.get("message")
                or "النهاية مابتقفلش بقفلة: سؤال، حكم قصير، أو لفة. مش تلخيص.",
                last))
    return findings


def report(profile, scenes):
    """تقرير مقروء: البروفايل، كل مشهد، ومعلومة كل سطر."""
    exp = profile["expression"]
    stop = _stopwords(profile)
    lines = [f"الحكّاء: {profile['name']} ({profile['id']}) · {profile['language']} · "
             f"{profile.get('register', '')}"]
    lines.append(f"   الملف: {profile.get('_path', '')}")
    lines.append(f"   حدود السطر: {exp['rhythm']['max_words_per_line']} كلمة · "
                 f"الكابشن من: {exp['captions'].get('source', 'text')} · "
                 f"الصوت: {exp['voice'].get('preferred', '؟')}")
    findings = check_script(profile, scenes)
    for i, sc in enumerate(scenes, 1):
        cap = caption_line(sc, profile)
        spk = spoken_line(sc, profile)
        ref = set(content_words(cap, stop))
        new = [w for w in content_words(spk, stop) if not _matches(w, ref)]
        mine = [f for f in findings if f.get("scene") == i]
        errs = sum(1 for f in mine if f["level"] == "error")
        lines.append(f"   مشهد {i}: {len(words_of(spk))} كلمة · "
                     f"{len(new)} معلومة زيادة على الكابشن · "
                     f"{'تمام' if not errs else str(errs) + ' خطأ'}")
        for f in mine:
            tag = "خطأ" if f["level"] == "error" else "تنبيه"
            lines.append(f"      {tag} · {f['rule']}: {f['message']}")
    script_level = [f for f in findings if f.get("scene") is None]
    for f in script_level:
        tag = "خطأ" if f["level"] == "error" else "تنبيه"
        lines.append(f"   {tag} · {f['rule']}: {f['message']}")
    errs = sum(1 for f in findings if f["level"] == "error")
    warns = sum(1 for f in findings if f["level"] == "warn")
    lines.append(f"النتيجة: {errs} خطأ · {warns} تنبيه"
                 + ("  — التعليق مطابق للبروفايل" if not errs else ""))
    if profile.get("boundaries"):
        lines.append("حدود البروفايل (الكود مابيقيسهاش):")
        lines.extend(f"   - {b}" for b in profile["boundaries"])
    return "\n".join(lines)


# ===== CLI =====
def main(argv):
    ap = argparse.ArgumentParser(
        description="بروفايل الحكّاء: فحص سطور التعليق قبل الرندر.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="افحص ملف سكريبت أو ملف نص")
    c.add_argument("script", help="ملف السكريبت JSON أو ملف نص (سطر لكل مشهد)")
    c.add_argument("--profile", required=True, help="اسم بروفايل أو مسار JSON")
    s = sub.add_parser("show", help="اطبع محتوى البروفايل")
    s.add_argument("--profile", required=True, help="اسم بروفايل أو مسار JSON")
    a = ap.parse_args(argv)

    try:
        profile = load_profile(a.profile)
    except BadProfile as e:
        raise SystemExit(f"خطأ: {e}")

    if a.cmd == "show":
        print(json.dumps({k: v for k, v in profile.items() if not k.startswith("_")},
                         ensure_ascii=False, indent=2))
        return 0

    p = Path(a.script).expanduser()
    if not p.exists():
        raise SystemExit(f"خطأ: مفيش ملف على المسار {p}")
    raw = p.read_text(encoding="utf-8-sig")
    scenes = None
    try:
        data = json.loads(raw)
        if isinstance(data, dict) and isinstance(data.get("scenes"), list):
            scenes = data["scenes"]
    except json.JSONDecodeError:
        scenes = None
    if scenes is None:      # ملف نص: سطر لكل مشهد، زي --from-text
        scenes = [{"text": ln.strip()} for ln in raw.splitlines()
                  if ln.strip() and not ln.strip().startswith("#")]
    if not scenes:
        raise SystemExit(f"خطأ: مفيش مشاهد في {p}")
    print(report(profile, scenes))
    findings = check_script(profile, scenes)
    return 1 if any(f["level"] == "error" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
