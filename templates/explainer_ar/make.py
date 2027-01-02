#!/usr/bin/env python3
"""قالب فيديو شرح عربي متحرك: سكريبت JSON (+ صور اختيارية) -> فيديو 1080x1920
بترجمة عربية محروقة وتعليق صوتي.

  ./run.sh script.json out.mp4                       # صمت بطول مقدّر
  ./run.sh script.json out.mp4 --tts                 # تعليق صوتي مصري من النص
  ./run.sh script.json out.mp4 --audio-dir my_voice/ # تسجيلك انت
  ./run.sh script.json out.mp4 --tts --total 60
  ./run.sh script.json out.mp4 --tts --source film.mp4

المشهد ممكن يكون نص بس، أو نص + صورة: الصورة بتتحرك (زوم وتحريك) مش ثابتة.
الصور: لو المشهد فيه وصف سينمائي (shot/characters/scene) بنولّد صورة فوتوغرافية من
خدمة مجانية بدون مفتاح (Pollinations)، ولو الخدمة وقعت أو مفيش إنترنت بنرجع للوضع
المرسوم. --image-source drawn بيقفل الخدمة خالص. شوف docs/توليد-الصور.md.
الصوت: --tts بيولّد التعليق من النص (edge-tts، شوف tools/tts_setup.sh)،
و--audio-dir بياخد تسجيلك، ومن غيرهم بيطلع صمت بطول مقدّر.

مدة الفيديو: بطول التعليق افتراضيًا، أو --total، أو --source. بنطوّل بس.
"""
import argparse, concurrent.futures, hashlib, json, os, shutil, subprocess, sys, tempfile, time
import urllib.error, urllib.parse, urllib.request
from pathlib import Path

# أدوات القالب نفسها (دفتر المدد). بنضيف مجلد الملف نفسه عشان الاستيراد يشتغل
# كمان لما make.py يتستدعى كـmodule من أدوات QC أو من الاختبارات.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import ledger          # noqa: E402  (بعد تعديل sys.path)
import pango_caption   # noqa: E402  (طريق ب: كابشن Pango/Cairo)

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/segoeuib.ttf",
]
ARABIC_FAMILIES = ["Noto Naskh Arabic", "Noto Sans Arabic", "Amiri", "Cairo",
                   "Scheherazade New", "DejaVu Sans"]


def find_font():
    """خط العناصر المتحركة: مسار موجود فعلاً، أو مسار من fc-match، أو فاضي.

    FONT=... في البيئة بيغلب، عشان تقدر تختار خطك على أي نظام.
    """
    env = os.environ.get("CONTENTKIT_FONT", "").strip()
    for c in ([env] if env else []) + FONT_CANDIDATES:
        if c and Path(c).exists():
            return c
    try:
        out = subprocess.run(["fc-match", "-f", "%{file}", "sans:bold"],
                             capture_output=True, text=True).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        out = ""
    return out if out and Path(out).exists() else ""


def arabic_font_family():
    """اسم عيلة خط عربي موجود على الجهاز فعلاً، بدل ما نطلب اسم مش متثبت."""
    for fam in ARABIC_FAMILIES:
        try:
            out = subprocess.run(["fc-match", "-f", "%{family}", fam],
                                 capture_output=True, text=True).stdout
        except (OSError, subprocess.SubprocessError):
            return "sans-serif"
        if fam.lower() in (out or "").lower():
            return fam
    return "sans-serif"        # libass هيختار بديل


FONT = find_font()
W, H = 1080, 1920          # بتتغير من --format في main()

# المقاسات المدعومة: العرض والارتفاع، ومقاس صورة التوليد اللي يناسب النسبة
# (الخدمة المجانية حدها 768×768 مساحة، فكل مقاس تحت الحد ده)
FORMATS = {
    "9:16": (1080, 1920, 576, 1024),
    "4:5":  (1080, 1350, 640, 800),
    "1:1":  (1080, 1080, 768, 768),
    "16:9": (1920, 1080, 1024, 576),
}
IMG_W, IMG_H = 576, 1024   # بتتغير مع المقاس
HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
DEFAULT_VOICE = "ar-EG-ShakirNeural"
# أدوات المستودع (التشكيل)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "tools"))
try:
    import tashkeel
except ImportError:            # لو المستودع اتنقل من غير tools/
    tashkeel = None
SUB_FAMILY = "sans-serif"     # بتتحدد من خطوط الجهاز في main()
# ===== الثيمات =====
# كل حاجة بتبان في الكادر بتيجي من هنا: الألوان، الخط، الشعار، وحجم ومكان الترجمة.
DEFAULT_THEME = {
    "name": "night",
    "accent": "0xF0B43C",       # الرقم والسهم والشريط العلوي
    "accent2": "0x4ECDC4",      # شريط التقدم
    "text": "0xFFFFFF",         # لون الرقم الكبير والخط تحت السهم
    "bg0": [10, 28, 44],        # بداية التدرج (كحلي غامق)
    "bg1": [24, 92, 112],       # نهاية التدرج (تركواز)
    "gap": "0x0A1C2C",          # الفاصل بين المشاهد
    "font": None,               # مسار خط العناصر (None = خط النظام)
    "sub_font": None,           # عيلة خط الترجمة (None = خط عربي من الجهاز)
    "sub_size": 84,
    # هامش الكابشن من تحت: منطقة أمان TikTok in-feed (٦٦٠px من ١٩٢٠) + هامش.
    # ثيم "compact" بيرجّع الهامش القديم (٢٣٠) لمنصة تانية باختيار صريح.
    "sub_margin_v": 700,
    # هامش الكابشن من الجانبين: منطقة أمان TikTok ١٢٠px من كل جانب.
    # ثيم compact بيرجّعه ٨٠ (اختيار صريح) وQC بيقول إنه بره المنطقة الآمنة.
    "sub_margin_side": 120,
    "sub_color": "&H00FFFFFF",
    "sub_outline": 4,
    "logo": None,               # مسار صورة الشعار
    "logo_size": 0.12,          # نسبة من عرض الفيديو
    "logo_margin": 48,
    "logo_corner": "tr",        # tr / tl / br / bl
    "number": False,            # رقم المشهد على الكادر (مطفي افتراضيًا)
    "counter": False,           # العدّاد 01 / 06 (مطفي افتراضيًا)
}

THEMES = {
    "night": {},
    # هامش الكابشن القديم (٢٣٠px من تحت) لمنصة تانية أو كادر مش عمودي:
    # على 1080x1920 بيقع جوّه أزرار TikTok، فمش افتراضي.
    "compact": {"name": "compact", "sub_margin_v": 230, "sub_margin_side": 80},
    # المثال ده بيعرض الرقم والعدّاد، عشان يبان الشكل الكامل
    "matrix_example": {"number": True, "counter": True},
    "paper": {
        "name": "paper",
        "accent": "0xB33A2B",       # طوبي
        "accent2": "0x2E7D5B",      # أخضر
        "text": "0x1B2430",
        "bg0": [246, 240, 228],
        "bg1": [214, 226, 222],
        "gap": "0xF6F0E4",
        "sub_color": "&H00101820",
        "sub_outline": 3,
    },
}


def load_theme(a, data):
    """ثيم بالاسم، أو بمسار ملف JSON، أو كائن جوّه السكريبت. بيرجع ثيم كامل."""
    t = dict(DEFAULT_THEME)
    picked = data.get("theme") if isinstance(data.get("theme"), (str, dict)) else None
    src = a.theme or picked
    if isinstance(src, dict):
        extra = src
    elif isinstance(src, str):
        name = src.strip()
        if name in THEMES:
            extra = THEMES[name]
        else:
            f = Path(name).expanduser()
            if not f.is_absolute():
                f = SCRIPT_DIR / f
            if not f.exists():
                raise BadScript(f"مفيش ثيم بالاسم ده ولا ملف على المسار {f}.\n"
                                f"   المتاح جاهز: {', '.join(THEMES)}")
            try:
                extra = json.loads(f.read_text(encoding="utf-8-sig"))
            except json.JSONDecodeError as e:
                raise BadScript(f"ملف الثيم مش JSON سليم: {f}\n"
                                f"   السطر {e.lineno}، العمود {e.colno}: {e.msg}")
            if not isinstance(extra, dict):
                raise BadScript(f"ملف الثيم لازم يكون كائن JSON: {f}")
    else:
        extra = {}
    t.update({k: v for k, v in extra.items() if v is not None})
    for key in ("bg0", "bg1"):
        v = t[key]
        if not (isinstance(v, list) and len(v) == 3):
            raise BadScript(f"الثيم: \"{key}\" لازم تكون ٣ أرقام RGB، زي [10, 28, 44]")
        t[key] = [int(x) for x in v]
    if t["logo_corner"] not in ("tr", "tl", "br", "bl"):
        raise BadScript('الثيم: "logo_corner" لازم tr أو tl أو br أو bl')
    if not (0.02 <= float(t["logo_size"]) <= 0.5):
        raise BadScript('الثيم: "logo_size" نسبة بين ٠.٠٢ و٠.٥ من عرض الفيديو')
    return t


def hex_of(rgb):
    return "0x%02X%02X%02X" % tuple(rgb)


def corner_y(theme=None):
    """مكان الرقم الصغير: فوق شريط الترجمة، بيتحرك مع هامش الكابشن.

    الهامش الافتراضي بقى منطقة أمان المنصة (٧٠٠px)، فمكان الرقم القديم
    (0.64 من الكادر) كان هيقع جوّه الكابشن.
    """
    if theme is not None:
        gap = round(H * 0.115)
        return max(int(H * 0.30), H - int(theme["sub_margin_v"]) - gap)
    return int(H * 0.64)


FPS = 25          # معدل الفريمات لكل المشاهد والفاصل


def quantize(seconds):
    """أقرب مدة ممكنة على شبكة الفريمات (الفيديو بيتقطع فريمات كاملة).

    من غير كده الـtimeline بيحسب 0.35s للفاصل وffmpeg بيرندر 9 فريمات =
    0.36s، فالكابشن بيتزحزح عن الصورة 0.01s لكل فاصل (0.3s على 30 فاصل)
    والدفتر بيقول تمام.
    """
    # نص لفوق بشكل ثابت (round في بايثون بيقرّب للزوجي: 22.5 → 22)
    frames = max(1, int(float(seconds) * FPS + 0.5))
    return round(frames / FPS, 4)


def sh(cmd, **kw):
    return subprocess.run([str(c) for c in cmd], check=True, **kw)


def dur(p):
    return float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(p)]
    ).decode().strip())


# الصمت اللي بنسيبه في أول وآخر المقطع بعد القص (باقي trim_silence).
LEAD_KEEP = 0.08
TAIL_KEEP = 0.12


def trim_silence(src, dst, lead=LEAD_KEEP, tail=TAIL_KEEP):
    """قص الصمت من أول وآخر المقطع الصوتي."""
    sh(["ffmpeg", "-y", "-v", "error", "-i", src, "-af",
        f"silenceremove=start_periods=1:start_threshold=-40dB:start_silence={lead},"
        f"areverse,silenceremove=start_periods=1:start_threshold=-40dB:start_silence={tail},areverse",
        "-ar", "48000", "-ac", "1", dst])


def silence_bounds(wav):
    """الصمت المقيس في الملف الخام، وده اللي القص بيشيله فعلاً.

    بيرجع dict فيه الطول الكلي، ونهاية أول صمت، وبداية آخر صمت، واللي المفروض
    يتشال من الأول والآخر بعد ما نسيب LEAD_KEEP وTAIL_KEEP. دفتر المدد بيقارن
    اللي اتشال فعلاً باللي اتقاس، فأي فرق يبان كفقد غير مفسّر.
    """
    total = dur(wav)
    try:
        out = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(wav), "-af",
                              "silencedetect=noise=-40dB:d=0.05", "-f", "null", "-"],
                             capture_output=True, text=True).stderr
    except (OSError, subprocess.SubprocessError):
        return {"total": total, "lead_trimmed": 0.0, "tail_trimmed": 0.0,
                "lead_end": 0.0, "tail_start": total}
    starts, ends = [], []
    for line in out.splitlines():
        if "silence_start:" in line:
            try:
                starts.append(float(line.split("silence_start:")[1].split("|")[0]))
            except (IndexError, ValueError):
                continue
        elif "silence_end:" in line:
            try:
                ends.append(float(line.split("silence_end:")[1].split("|")[0]))
            except (IndexError, ValueError):
                continue
    lead_end = ends[0] if (starts and ends and abs(starts[0]) < 1e-6) else 0.0
    tail_start = total
    if starts:
        # آخر صمت لو بيوصل لآخر الملف يبقى وقفة بعد الكلام
        last_end = ends[-1] if len(ends) >= len(starts) else total
        if last_end >= total - 0.05:
            tail_start = starts[-1]
    return {
        "total": round(total, 4),
        "lead_end": round(lead_end, 4),
        "tail_start": round(tail_start, 4),
        "lead_trimmed": round(max(0.0, lead_end - LEAD_KEEP), 4),
        "tail_trimmed": round(max(0.0, total - tail_start - TAIL_KEEP), 4),
    }


def sha256_file(p):
    """بصمة الملف: بيها بنربط التوقيتات بالصوت اللي اتقالت عليه."""
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _grow(y, h, color, anim, steps=16, hold=False):
    """شريط بيكبر من الشمال لليمين.

    drawbox في ffmpeg 8 بيحسب w/x مرة واحدة عند البداية (t مش متاح)، فالتعبير
    المتحرك بيدي شريط مش ظاهر. الحل: بنرسم نسخة ثابتة لكل خطوة ونفعّلها فـنافذتها
    الزمنية، وده بيشتغل لأن enable بتتحسب كل فريم.
    """
    out = []
    for k in range(steps):
        w = max(2, round(W * (k + 1) / steps))
        t0 = anim * k / steps
        t1 = anim * (k + 1) / steps
        out.append(f"drawbox=x=0:y={y}:w={w}:h={h}:color={color}@1:t=fill:"
                   f"enable='between(t,{t0:.3f},{t1:.3f})'")
    if hold:  # بعد ما يكبر يفضل ظاهر بعرض كامل
        out.append(f"drawbox=x=0:y={y}:w=iw:h={h}:color={color}@1:t=fill:"
                   f"enable='gte(t,{anim:.3f})'")
    return out


def edge_bin():
    """مكان أداة edge-tts: الـvenv بتاع المستودع الأول، وبعدين PATH."""
    for c in (REPO / ".venv-tts/bin/edge-tts", REPO / "tools/.venv-tts/bin/edge-tts"):
        if c.exists():
            return str(c)
    return shutil.which("edge-tts")


def venv_python():
    """python بتاع الـvenv اللي فيه edge-tts، أو None."""
    for c in (REPO / ".venv-tts/bin/python", REPO / "tools/.venv-tts/bin/python"):
        if c.exists():
            return str(c)
    return None


# مصدر التوقيت الوحيد المسموح. أي حاجة تانية (interpolation بمعدل كلمة/ثانية،
# توقيت مقدّر من عدد الكلمات، أو ملف SRT قديم) مرفوضة: إما WordBoundary
# متخزّن مع بصمة الصوت، أو مفيش توقيتات خالص.
TIMING_SOURCE = "edge-tts:WordBoundary"


def read_words(path):
    """[(start, end, word)] من ملف jsonl بتاع WordBoundary."""
    words = []
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except OSError:
        return words
    for ln in raw.splitlines():
        if not ln.strip():
            continue
        try:
            d = json.loads(ln)
            words.append((float(d["t"]), float(d["t"]) + float(d["d"]), str(d["w"])))
        except (ValueError, KeyError, TypeError):
            continue
    return words


def timings_complete(meta, media, words):
    """هل زوج (صوت + توقيتات) كامل ومطابق؟ وجود الملفات مش دليل.

    الشرط: مانيفست فيه complete: true، ومصدر WordBoundary، وبصمة الصوت مطابقة،
    وعدد الأحداث في المانيفست = عدد سطور التوقيتات. أي اختلاف = مرفوض.
    """
    if not isinstance(meta, dict):
        return False, "مفيش مانيفست"
    if meta.get("complete") is not True:
        return False, "المانيفست مش مكتمل (complete ≠ true)"
    if meta.get("source") != TIMING_SOURCE:
        return False, "المصدر مش edge-tts WordBoundary"
    try:
        stamp = sha256_file(media)
    except OSError:
        return False, "مفيش ملف صوت"
    if meta.get("mp3_sha256") != stamp:
        return False, "بصمة الصوت مش مطابقة للمانيفست"
    got = read_words(words)
    if not got:
        return False, "ملف التوقيتات فاضي"
    events = meta.get("events")
    if not isinstance(events, int) or events != len(got):
        return False, f"عدد أحداث المانيفست ({events}) مش عدد التوقيتات ({len(got)})"
    return True, ""


def tts_cache_dir():
    """مجلد زوج (صوت + توقيتات) المخزّن، عشان فشل الشبكة ما يضيّعش شغل ناجح."""
    p = Path(os.environ.get("CONTENTKIT_TTS_CACHE")
             or (Path.home() / ".cache" / "contentkit" / "tts"))
    try:
        p.mkdir(parents=True, exist_ok=True)
    except OSError:
        return None
    return p


def tts_key(text, voice, rate):
    return hashlib.sha256(f"{voice}|{rate}|{text}".encode("utf-8")).hexdigest()[:32]


def _cache_get(key, text):
    """الزوج المخزّن بنفس الطلب، لو بصمته سليمة. البصمة الغلط = مفيش زوج."""
    d = tts_cache_dir()
    if not d:
        return None
    mp3 = d / f"{key}.mp3"
    wj = d / f"{key}.words.jsonl"
    mj = d / f"{key}.meta.json"
    if not (mp3.exists() and wj.exists() and mj.exists()):
        return None
    try:
        meta = json.loads(mj.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    ok, _why = timings_complete(meta, mp3, wj)
    if not ok:
        return None
    if meta.get("text_sha256") != hashlib.sha256(text.encode("utf-8")).hexdigest():
        return None
    return {"mp3": mp3, "words": read_words(wj), "meta": meta}


def _cache_put(key, out_wav, meta):
    """حفظ الزوج بعد نجاح التوليد (الصوت والتوقيتات والبصمة مع بعض)."""
    d = tts_cache_dir()
    if not d:
        return
    mp3 = out_wav.with_suffix(".mp3")
    words = out_wav.with_suffix(".words.jsonl")
    meta_p = out_wav.with_suffix(".words.meta.json")
    try:
        shutil.copyfile(mp3, d / f"{key}.mp3")
        shutil.copyfile(words, d / f"{key}.words.jsonl")
        shutil.copyfile(meta_p, d / f"{key}.meta.json")
    except OSError:
        pass                      # الكاش رفاهية: فشله ما يوقفش البناء


def synth_words(text, out_wav, voice, rate):
    """صوت + توقيت WordBoundary، ومعاهم بصمة الصوت في ملف ميتا.

    بيرجع (ok, meta, سبب الفشل). التوقيتات ما تنفعش غير مع الصوت اللي اتولدت
    منه: البصمة بتتكتب في الميتا وبتتحقق قبل أي استخدام.
    """
    py = venv_python()
    script = REPO / "tools" / "tts_words.py"
    if not py or not script.exists():
        return False, None, "edge-tts مش متجهّز (bash tools/tts_setup.sh)"
    mp3 = out_wav.with_suffix(".mp3")
    words = out_wav.with_suffix(".words.jsonl")
    meta_p = out_wav.with_suffix(".words.meta.json")
    for p in (mp3, words, meta_p):
        p.unlink(missing_ok=True)
    last = ""
    for attempt in range(1, 4):          # الخدمة بتقطع كتير: ٣ محاولات
        r = subprocess.run([py, str(script), text, voice, rate, str(mp3),
                            str(words), str(meta_p)], capture_output=True)
        if mp3.exists() and mp3.stat().st_size > 0 and words.exists():
            break
        last = ((r.stderr or b"").decode("utf-8", "replace").strip().splitlines()
                or [""])[-1]
        if attempt < 3:
            time.sleep(2 * attempt)
    else:
        return False, None, last or "الخدمة مردّتش صوت"
    meta = {}
    try:
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        meta = {}
    complete, why = timings_complete(meta, mp3, words)
    if not complete:
        for p in (mp3, words, meta_p):
            p.unlink(missing_ok=True)
        return False, None, f"المنتج مرفوض: {why}"
    sh(["ffmpeg", "-y", "-v", "error", "-i", str(mp3), "-ar", "48000", "-ac", "1",
        str(out_wav)])
    meta.update({
        "source": TIMING_SOURCE,
        "mp3_sha256": sha256_file(mp3),
        "wav_sha256": sha256_file(out_wav),
        "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "voice": voice, "rate": rate, "events": len(got),
    })
    meta_p.write_text(json.dumps(meta, ensure_ascii=False) + "\n", encoding="utf-8")
    return True, meta, ""


def synthesize_scene(text, out_wav, voice, rate):
    """(توقيتات, ميتا) للمشهد، ومفيش توقيتات مخترعة في أي مسار.

    لو التوليد فشل: زوج مخزّن بنفس الطلب وبصمة سليمة، وإلا صوت من غير توقيتات
    (كابشن جمل). الكاريوكي بيتقفل لوحده، والـ--require-word-timing بيوقف البناء.
    """
    key = tts_key(text, voice, rate)
    ok, meta, why = synth_words(text, out_wav, voice, rate)
    if ok:
        _cache_put(key, out_wav, meta)
        return read_words(out_wav.with_suffix(".words.jsonl")), meta
    cached = _cache_get(key, text)
    if cached:
        print(f"   تنبيه: التوليد فشل ({why}) — باستخدام الزوج المخزّن بنفس بصمة "
              f"الصوت {cached['meta'].get('wav_sha256', '')[:12]}…")
        sh(["ffmpeg", "-y", "-v", "error", "-i", str(cached["mp3"]), "-ar", "48000",
            "-ac", "1", str(out_wav)])
        meta = dict(cached["meta"], note="من الكاش بعد فشل الشبكة")
        return cached["words"], meta
    synth(text, out_wav, voice, rate)      # صوت بس، وبيفشل بصوت عالي لو الخدمة واقعة
    return [], {"source": None,
                "note": f"مفيش WordBoundary ({why}) — كابشن جمل، من غير توقيتات كلمات"}


def read_sidecar_timings(src_wav, text):
    """توقيتات جاهزة جنب تسجيلك: لازم WordBoundary + بصمة الصوت، وإلا مرفوضة."""
    src_wav = Path(src_wav)
    words_p = src_wav.with_suffix(".words.jsonl")
    meta_p = src_wav.with_suffix(".words.meta.json")
    if not words_p.exists():
        return [], {"source": None, "note": "مفيش توقيتات كلمات جنب التسجيل"}
    words = read_words(words_p)
    if not words:
        return [], {"source": None, "note": "ملف التوقيتات فاضي"}
    try:
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [], {"source": None,
                    "note": "توقيتات من غير بصمة صوت (مفيش .words.meta.json) — مرفوضة"}
    if meta.get("source") != TIMING_SOURCE:
        return [], {"source": None,
                    "note": "مصدر التوقيتات مش WordBoundary — مرفوضة"}
    stamp = meta.get("audio_sha256") or meta.get("wav_sha256")
    if not stamp or stamp != sha256_file(src_wav):
        return [], {"source": None,
                    "note": "بصمة الصوت مش مطابقة للتوقيتات — مرفوضة (الصوت اتغير)"}
    want = meta.get("text_sha256")
    if want and want != hashlib.sha256(str(text).encode("utf-8")).hexdigest():
        return [], {"source": None, "note": "التوقيتات لنص تاني — مرفوضة"}
    return words, meta


def synth(text, out_wav, voice, rate):
    """نص -> ملف WAV بتعليق صوتي (edge-tts ثم ffmpeg).

    الصوت بس: مفيش توقيتات من هنا. التوقيتات من synthesize_scene
    (WordBoundary + بصمة الصوت)، عشان ما يبقاش فيه مصدر توقيت تاني.
    """
    exe = edge_bin()
    if not exe:
        sys.exit("محتاج تعليق صوتي: شغّل  bash tools/tts_setup.sh  مرة واحدة، "
                 "أو استخدم --audio-dir بتسجيلك، أو --silent من غير صوت.")
    txt = out_wav.with_suffix(".txt")
    mp3 = out_wav.with_suffix(".mp3")
    txt.write_text(text, encoding="utf-8")
    last = ""
    for attempt in range(1, 4):          # الخدمة بتقطع أحيانًا: ٣ محاولات
        r = subprocess.run([str(exe), "--voice", voice, "--rate", rate,
                            "--file", str(txt), "--write-media", str(mp3)],
                           capture_output=True)
        if mp3.exists() and mp3.stat().st_size > 0:
            break
        last = (r.stderr or b"").decode("utf-8", "replace").strip().splitlines()[-1:] or [""]
        last = last[0]
        if attempt < 3:
            time.sleep(2 * attempt)
    else:
        txt.unlink(missing_ok=True)
        sys.exit(f"فشل توليد الصوت من الخدمة بعد ٣ محاولات: {last}\n"
                 f"جرّب تاني، أو استخدم --voice ar-EG-SalmaNeural، "
                 f"أو --audio-dir بتسجيلك.")
    sh(["ffmpeg", "-y", "-v", "error", "-i", str(mp3), "-ar", "48000", "-ac", "1",
        str(out_wav)])
    txt.unlink(missing_ok=True)
    mp3.unlink(missing_ok=True)


def bg_gradient(path, seed, theme=None):
    """خلفية متدرجة ثابتة ومتكررة: نفس البذرة = نفس الخلفية بالبكسل.

    بدل فلتر gradients (اللي بيغيّر اتجاهه كل تشغيل)، بنحسب الصورة مرة واحدة
    بمعادلة geq: اتجاه التدرج بيتحدد من البذرة، فالسكريبت بيدي نفس الفيديو دايمًا.
    """
    T = theme or DEFAULT_THEME
    k = (int(seed) * 2654435761) % 1000
    ax = k / 1000.0                       # وزن المحور الأفقي، والباقي للرأسي
    ay = 1.0 - ax
    c0, c1 = T["bg0"], T["bg1"]
    px = f"clip((X/{W})*{ax:.3f}+(Y/{H})*{ay:.3f},0,1)"
    ex = ":".join(f"{ch}='{c0[i]}+{c1[i] - c0[i]}*{px}'" for i, ch in enumerate("rgb"))
    sh(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
        "-i", f"color=c=black:s={W}x{H}",
        "-vf", f"format=rgb24,geq={ex}",
        "-frames:v", "1", path])
    return path


def scene_video(path, idx, total, secs, image=None, motion=0, crop_top=0.0,
                number_style="center", mask=None, seed=0, theme=None,
                fade_in=0.35, fade_out=0.35):
    """مشهد متحرك: خلفية متدرجة، شريط بيكبر، رقم المشهد بيدخل من الشمال،
    عدّاد بيظهر، سهم بيتحرك يمين->شمال، وشريط تقدم بيتملي."""
    T = theme or DEFAULT_THEME
    font = T.get("font") or FONT
    if font and not Path(font).exists():      # اسم عيلة مش مسار: نحلها بالخطوط
        try:
            got = subprocess.run(["fc-match", "-f", "%{file}", font],
                                 capture_output=True, text=True).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            got = ""
        font = got if got and Path(got).exists() else FONT
    font = font if font and Path(font).exists() else ""
    accent, accent2, txt = T["accent"], T["accent2"], T["text"]
    ax0, ax1 = W - 140, 140          # السهم: من 940 لـ140
    f = _grow(0, max(8, round(H * 0.008)), accent, min(0.8, secs), hold=True)
    show_num = bool(T.get("number", False))
    show_cnt = bool(T.get("counter", False))
    if font and number_style == "corner":
        # رقم صغير في الركن فوق شريط الترجمة، والعدّاد جنبه (لو الثيم شغّالهم)
        x_num = round(W * 0.052)
        if show_num:
            f.append(f"drawtext=fontfile={font}:text='{idx:02d}':"
                     f"fontsize={round(H * 0.054)}:"
                     f"fontcolor={accent}:box=1:boxcolor=black@0.35:boxborderw=16:"
                     f"x={x_num}:y={corner_y(T)}:alpha='min(1,t/0.35)'")
        if show_cnt:
            f.append(f"drawtext=fontfile={font}:text='{idx:02d} / {total:02d}':"
                     f"fontsize={round(H * 0.023)}:"
                     f"fontcolor={txt}@0.9:box=1:boxcolor=black@0.35:boxborderw=10:"
                     f"x={x_num + round(W * 0.146)}:y={corner_y(T) + round(H * 0.023)}:"
                     f"alpha='min(1,t/0.5)'")
    elif font and (show_num or show_cnt):
        if show_num:
            # رقم المشهد: بيزحف من بره الشمال لحد النص
            f.append(f"drawtext=fontfile={font}:text='{idx:02d}':"
                     f"fontsize={round(H * 0.135)}:fontcolor={txt}:"
                     f"x='if(lt(t,0.7),-tw+(w/2+tw)*t/0.7,(w-tw)/2)':"
                     f"y=(h-text_h)/2-{round(H * 0.0625)}:"
                     f"alpha='min(1,t/0.45)'")
        if show_cnt:
            f.append(f"drawtext=fontfile={font}:text='{idx:02d} / {total:02d}':"
                     f"fontsize={round(H * 0.028)}:"
                     f"fontcolor={accent}:x=(w-text_w)/2:"
                     f"y=(h-text_h)/2+{round(H * 0.0625)}:"
                     f"alpha='if(lt(t,0.6),0,min(1,(t-0.6)/0.4))'")
        if show_num:
            # السهم: بيتحرك يمين->شمال في 1.4 ثانية
            f.append(f"drawtext=fontfile={font}:text='\u2190':"
                     f"fontsize={round(H * 0.078)}:fontcolor={accent}:"
                     f"x='{ax0}-({ax0 - ax1})*min(1,t/1.4)':y=h*0.66:alpha='min(1,t/0.4)'")
    # خط تحت السهم بيتحرك معاه (نفس المعادلة، خطوة خطوة)
    anim = min(1.4, secs)
    steps = 16 if (number_style != "corner" and show_num) else 0
    for k in range(steps):
        x = int(ax0 - (ax0 - ax1) * (k + 1) / steps)
        t0, t1 = anim * k / steps, anim * (k + 1) / steps
        f.append(f"drawbox=x={x}:y={int(H * 0.66) + round(H * 0.088)}:w=200:h=8:"
                 f"color={txt}@0.8:t=fill:enable='between(t,{t0:.3f},{t1:.3f})'")
    if number_style != "corner" and show_num:
        f.append(f"drawbox=x={ax1}:y={int(H * 0.66) + round(H * 0.088)}:w=200:h=8:"
                 f"color={txt}@0.8:t=fill:enable='gte(t,{anim:.3f})'")
    # شريط التقدم: بيتملي على طول المشهد
    f += _grow(H - max(6, round(H * 0.005)), max(6, round(H * 0.005)), accent2,
               max(secs, 0.1), steps=40)
    if image:
        frames = max(2, int(round(secs * 25)))
        NF = frames
        E = f"(0.5-0.5*cos(PI*on/{NF}))"        # حركة متسارعة في الأول ومتباطئة في الآخر
        preset = motion if isinstance(motion, str) and motion else \
            ["push_in", "push_out", "drift_right", "drift_left"][motion % 4]
        cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
        bob = f"18*sin(2*PI*on/{NF})"
        if preset == "push_in":
            z, x, y = f"1+0.22*{E}", cx, cy
        elif preset == "push_out":
            z, x, y = f"1.22-0.22*{E}", cx, cy
        elif preset == "drift_right":
            z, x, y = "1.12", f"(iw-iw/zoom)*{E}", cy
        elif preset == "drift_left":
            z, x, y = "1.12", f"(iw-iw/zoom)*(1-{E})", cy
        elif preset == "bob":
            z, x, y = f"1+0.10*{E}", cx, f"ih/2-(ih/zoom/2)+{bob}"
        elif preset == "parallax":
            z, x, y = None, None, None
        else:
            z, x, y = f"1+0.22*{E}", cx, cy
        pre = ""
        if crop_top and 0 < crop_top < 0.6:
            pre = f"crop=iw:ih*{1 - crop_top:.4f}:0:ih*{crop_top:.4f},"
        pre += (f"scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,"
                f"crop={W * 2}:{H * 2}")
        # انتقال ناعم بين المشاهد
        fi = max(0.0, min(fade_in, secs / 3))
        fo = max(0.0, min(fade_out, secs / 3))
        f = list(f) + [f"fade=t=in:st=0:d={fi:.2f}",
                       f"fade=t=out:st={max(secs - fo, 0.0):.2f}:d={fo:.2f}"]
        if preset == "parallax":
            # طبقتين: الخلفية بتتحرك ببطء، والموضوع (مقنّع بقناع دائري ناعم)
            # بيتحرك أسرع منه + تنفّس خفيف، فالحركة تبان حركة الشخص مش زوم صورة.
            zb, zf = f"1+0.10*{E}", f"1.06+0.30*{E}"
            yf = f"ih/2-(ih/zoom/2)+12*sin(2*PI*on/{NF})"
            fc = (f"[0:v]{pre},split=2[bgs][fgs];"
                  f"[bgs]zoompan=z='{zb}':x='{cx}':y='{cy}':d={NF}:s={W}x{H}:fps=25[bz];"
                  f"[fgs]zoompan=z='{zf}':x='{cx}':y='{yf}':d={NF}:s={W}x{H}:fps=25[fz];"
                  f"[fz][1:v]alphamerge[fm];"
                  f"[bz][fm]overlay=0:0:format=auto[v0];"
                  f"[v0]{','.join(f)}[vout]")
            sh(["ffmpeg", "-y", "-v", "error", "-i", str(image),
                "-loop", "1", "-i", str(mask), "-filter_complex", fc, "-map", "[vout]",
                "-t", f"{secs:.3f}", "-r", "25", "-c:v", "libx264",
                "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", path])
        else:
            vf = (pre + f",zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={W}x{H}:fps=25,"
                  + ",".join(f))
            sh(["ffmpeg", "-y", "-v", "error", "-i", str(image),
                "-vf", vf, "-t", f"{secs:.3f}", "-r", "25", "-c:v", "libx264",
                "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", path])
        return path
    bg = bg_gradient(path.with_suffix(".bg.png"), seed, T)
    sh(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", str(bg),
        "-vf", ",".join(f), "-t", f"{secs:.3f}", "-r", "25", "-c:v", "libx264",
        "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", path])
    return path


def scene_image(sc):
    """مسار الصورة لو المشهد فيه صورة، وإلا None. المسار نسبي لملف السكريبت."""
    img = sc.get("image")
    if not img:
        return None
    p = Path(img)
    if not p.is_absolute():
        p = SCRIPT_DIR / p
    if not p.exists():
        sys.exit(f"مفيش صورة: {p}")
    return p


# ===== صور من وصف سينمائي (خدمة مجانية بدون مفتاح) =====
IMG_API = "https://image.pollinations.ai/prompt/"
IMG_W, IMG_H = 576, 1024      # الحد المجاني 768×768 مساحة، والنسبة بتتحفظ
IMG_STYLE = ("cinematic film still, photoreal, natural skin texture, realistic hands, "
             "35mm film grain, shallow depth of field, natural light, "
             "no text, no caption, no logo, no watermark")

# القالب بيرسم رقم المشهد في النص (y 710-970) والعدّاد تحته (1080-1134)،
# فالموضوع لازم يقعد في التلت العلوي وسيب الباقي فاضي.
IMG_COMPOSE = ("vertical 9:16 framing, top-heavy composition: the people are placed in the "
               "upper third of the frame with their heads near the top edge, their faces "
               "entirely above the middle line, and the whole lower half of the frame is "
               "empty floor, empty steps or dark empty background with nobody in it")

SHOT_MAP = {
    "wide": "wide establishing shot",
    "لقطة واسعة": "wide establishing shot",
    "medium": "medium shot",
    "متوسطة": "medium shot",
    "close-up": "close-up",
    "closeup": "close-up",
    "قريبة": "close-up",
    "low angle": "low angle shot looking up at the subject",
    "من تحت": "low angle shot looking up at the subject",
    "high angle": "high angle shot looking down at the subject",
    "من فوق": "high angle shot looking down at the subject",
    "over the shoulder": "over-the-shoulder shot",
    "من فوق الكتف": "over-the-shoulder shot",
}


def has_cinematic(sc):
    return any(sc.get(k) for k in ("shot", "scene", "characters", "image_prompt"))


def build_image_prompt(sc, number_style="center", registry=None):
    """وصف سينمائي من حقول المشهد: نوع اللقطة + المشهد + الشخصيات + العدسة + الإضاءة.

    شرط التركيب (الموضوع في التلت العلوي) بيتحط بس مع الرقم الكبير في النص،
    لأنه هو اللي بياكل نص الكادر. مع الرقم الصغير في الركن الكادر كله حر.
    """
    if sc.get("image_prompt"):
        return sc["image_prompt"]
    shot = str(sc.get("shot") or "").strip()
    parts = [SHOT_MAP.get(shot.lower(), shot) or "medium shot"]
    if sc.get("scene"):
        parts.append(str(sc["scene"]))
    chars = []
    registry = registry or {}
    for name in sc.get("cast") or []:
        c = registry.get(name)
        if isinstance(c, dict) and c.get("look"):
            # قفل الشخصية: نفس الكلام بالحرف في كل مشهد، ومفيش حاجة سايبها للموديل
            chars.append(f"the same man in every shot, same face and same clothes: {c['look']}")
        else:
            chars.append(str(name))
    for c in sc.get("characters") or []:
        if isinstance(c, str):
            chars.append(c)
            continue
        role = str(c.get("role") or "").strip()
        look = str(c.get("look") or "").strip()
        chars.append(f"{role} ({look})" if role and look else (role or look))
    if chars:
        parts.append("characters: " + "; ".join(x for x in chars if x))
    if sc.get("lens"):
        parts.append(str(sc["lens"]))
    if sc.get("light"):
        parts.append("lighting: " + str(sc["light"]))
    if number_style != "corner" and H > W:
        parts.append(IMG_COMPOSE)
    parts.append("consistent character appearance across shots, same wardrobe")
    parts.append(IMG_STYLE)
    return ", ".join(p for p in parts if p)


def is_image(data):
    """JPEG أو PNG أو WebP. الخدمة ساعات بترد PNG، والفحص القديم كان بيرفضها."""
    if not data or len(data) < 8000:
        return False
    return (data[:3] == b"\xff\xd8\xff"                      # JPEG
            or data[:8] == b"\x89PNG\r\n\x1a\n"            # PNG
            or (data[:4] == b"RIFF" and data[8:12] == b"WEBP"))  # WebP


def to_jpeg(raw, dst):
    """أي صورة مدعومة -> JPEG عشان باقي الخط بيشتغل على .jpg."""
    sh(["ffmpeg", "-y", "-v", "error", "-i", str(raw), "-q:v", "2", str(dst)])


# ===== مزوّد الصور =====
# auto: لو فيه CONTENTKIT_IMAGE_API يستخدم OpenAI-compatible، وإلا الخدمة المجانية.
# none: مفيش توليد خالص (خلفيات متدرجة أو صورك).
PROVIDERS = ("auto", "pollinations", "openai", "none")


def provider_of(a):
    """المزوّد الفعلي بعد ما نحل auto."""
    p = (a.image_provider or "auto").strip().lower()
    if p not in PROVIDERS:
        raise BadScript(f'مزوّد الصور "{p}" مش معروف. المتاح: {", ".join(PROVIDERS)}')
    if p == "auto":
        return "openai" if os.environ.get("CONTENTKIT_IMAGE_API") else "pollinations"
    return p


def openai_size():
    """مقاس الصورة المطلوب من API متوافق مع OpenAI حسب نسبة الكادر."""
    r = W / H
    if r < 0.85:
        return "1024x1536"
    if r > 1.2:
        return "1536x1024"
    return "1024x1024"


def openai_fetch(prompt, max_wait):
    """صورة من أي API متوافق مع OpenAI (/images/generations)."""
    base = os.environ.get("CONTENTKIT_IMAGE_API", "").rstrip("/")
    key = os.environ.get("CONTENTKIT_IMAGE_KEY", "")
    model = os.environ.get("CONTENTKIT_IMAGE_MODEL", "gpt-image-1")
    if not base:
        raise BadScript("مزوّد openai محتاج CONTENTKIT_IMAGE_API "
                        "(مثال: https://api.openai.com/v1)")
    body = json.dumps({"model": model, "prompt": prompt, "n": 1,
                       "size": openai_size()}).encode("utf-8")
    headers = {"Content-Type": "application/json", "User-Agent": "ContentKit/1.0"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    url = base + "/images/generations"
    try:
        req = urllib.request.Request(url, data=body, headers=headers)
        with urllib.request.urlopen(req, timeout=min(180, max_wait)) as r:
            payload = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read()[:200].decode("utf-8", "replace")
        return None, f"HTTP {e.code}: {detail}"
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"
    items = payload.get("data") or []
    if not items:
        return None, "رد من غير صور"
    item = items[0]
    if item.get("b64_json"):
        import base64
        try:
            return base64.b64decode(item["b64_json"]), url
        except (ValueError, TypeError):
            return None, "b64 غير صالح"
    if item.get("url"):
        try:
            with urllib.request.urlopen(item["url"], timeout=120) as r:
                return r.read(), item["url"]
        except Exception as e:
            return None, f"تحميل الصورة: {type(e).__name__}"
    return None, "رد من غير b64_json ولا url"


def ai_fetch(prompt, seed, max_wait, provider="pollinations"):
    """صورة من المزوّد المختار. بيرجع (bytes, url) أو (None, سبب الفشل)."""
    if provider == "openai":
        return openai_fetch(prompt, max_wait)
    q = urllib.parse.urlencode({"width": IMG_W, "height": IMG_H,
                                "seed": seed, "nologo": "true"})
    url = IMG_API + urllib.parse.quote(prompt, safe="") + "?" + q
    deadline = time.time() + max_wait
    why = "الوقت خلص من غير صورة"
    while time.time() < deadline:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "ContentKit/1.0"})
            with urllib.request.urlopen(req, timeout=120) as r:
                data = r.read()
            if is_image(data):
                return data, url
            why = f"رد مش صورة ({len(data)} بايت)"
        except urllib.error.HTTPError as e:
            if e.code == 402:
                try:
                    wait = float(e.headers.get("Retry-After") or 45)
                except (TypeError, ValueError):
                    wait = 45.0
                left = deadline - time.time()
                if left <= 2:
                    why = "الحد المجاني: صورة كل ٤٥ ثانية"
                    break
                wait = max(5.0, wait) + 1
                print(f"     الحد المجاني: استنى {min(wait, left):.0f}ث")
                time.sleep(min(wait, left))
                continue
            why = f"HTTP {e.code}"
            time.sleep(4)
        except Exception as e:                      # شبكة/مهلة/رد غريب
            why = type(e).__name__
            time.sleep(4)
    return None, why


def _save_manifest(cache, manifest):
    (cache / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")


def resolve_image(sc, idx, a, cache, manifest, registry=None, provider="pollinations"):
    """صورة المشهد: من الخدمة (بالكاش) وإلا صورة المشهد وإلا الوضع المرسوم."""
    style = sc.get("number_style", a.number_style)
    registry = registry or {}
    prompt = build_image_prompt(sc, style, registry) if has_cinematic(sc) else ""
    if a.image_source == "drawn" or not prompt or provider == "none":
        return scene_image(sc)
    seed = (a.image_seed or 1000) + idx
    # شخصية مسجّلة: نفس البذرة في كل مشهد بتستخدمها، عشان الوش يفضل قريب
    for name in sc.get("cast") or []:
        c = registry.get(name)
        if isinstance(c, dict) and c.get("seed"):
            seed = int(c["seed"])
            break
    # البذرة جزء من البصمة: لو غيّرت --image-seed لازم تتولد صورة جديدة
    h = hashlib.sha1(f"{prompt}|seed={seed}|{IMG_W}x{IMG_H}".encode("utf-8")).hexdigest()[:10]
    f = cache / f"{h}.jpg"      # الاسم بالبصمة بس: ترتيب المشاهد مابيبوّظش الكاش
    if f.exists() and f.stat().st_size > 8000:
        print(f"   مشهد {idx:02d}: صورة محفوظة {f.name}")
        return f
    print(f"   مشهد {idx:02d}: بنولّد صورة… ({a.image_source})")
    data, info = ai_fetch(prompt, seed, a.image_max_wait, provider)
    if data:
        if data[:3] == b"\xff\xd8\xff":
            f.write_bytes(data)
        else:                       # PNG/WebP: نحوله JPEG قبل ما نستخدمه
            raw = cache / f"{h}.raw"
            raw.write_bytes(data)
            to_jpeg(raw, f)
            raw.unlink(missing_ok=True)
            data = f.read_bytes()
        manifest[str(idx)] = {"file": f.name, "prompt": prompt, "url": info,
                              "seed": seed, "bytes": len(data),
                              "sha256": hashlib.sha256(data).hexdigest(),
                              "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
        _save_manifest(cache, manifest)
        print(f"   مشهد {idx:02d}: اتولدت ({len(data) // 1024} كيلو)")
        return f
    print(f"   مشهد {idx:02d}: الخدمة فشلت ({info}) — بنرجع للوضع المرسوم")
    manifest[str(idx)] = {"file": None, "prompt": prompt, "error": info,
                          "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    _save_manifest(cache, manifest)
    return scene_image(sc)


def ass_color(hexcolor, alpha="00"):
    """0xF0B43C -> &H003CB4F0 (ASS بياخد BGR)."""
    h = str(hexcolor).replace("0x", "").replace("#", "").strip()
    if len(h) != 6:
        return "&H00FFFFFF"
    return f"&H{alpha}{h[4:6]}{h[2:4]}{h[0:2]}".upper()


def tail_pause(raw_wav, keep_tail=TAIL_KEEP):
    """طول السكوت بعد آخر كلمة في المقطع الأصلي (قبل القص).

    بناخد آخر سكوت في الملف: لو بيمتد لآخره يبقى ده وقفة بعد الكلام.
    trim_silence بيسيب keep_tail في آخر المقطع، فبنطرحه عشان الفاصل النهائي
    يبقى قريب من إيقاع التسجيل الأصلي.
    """
    try:
        total = dur(raw_wav)
        out = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(raw_wav), "-af",
                              "silencedetect=noise=-40dB:d=0.05", "-f", "null", "-"],
                             capture_output=True, text=True).stderr
    except (OSError, subprocess.SubprocessError, ValueError):
        return 0.0
    last = None
    for line in out.splitlines():
        if "silence_start:" in line:
            try:
                last = float(line.split("silence_start:")[1].split("|")[0].strip())
            except (IndexError, ValueError):
                continue
    if last is None:
        return 0.0
    return max(0.0, total - last - keep_tail)


def speech_offset(raw_wav):
    """قد إيه اتقص من أول المقطع، عشان نزحزح توقيتات الكلمات على الصوت النهائي."""
    try:
        out = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(raw_wav), "-af",
                              "silencedetect=noise=-40dB:d=0.05", "-f", "null", "-"],
                             capture_output=True, text=True).stderr
    except (OSError, subprocess.SubprocessError):
        return 0.0
    starts, ends = [], []
    for line in out.splitlines():
        if "silence_start:" in line:
            try:
                starts.append(float(line.split("silence_start:")[1].split("|")[0]))
            except (IndexError, ValueError):
                continue
        elif "silence_end:" in line:
            try:
                ends.append(float(line.split("silence_end:")[1].split("|")[0]))
            except (IndexError, ValueError):
                continue
    # أول silence_end هو نهاية الصمت الأول بس لو الصمت فعلاً بيبدأ من أول
    # الملف. لو الملف بيبدأ بكلام، أول silence_end نهاية وقفة جوّه الكلام،
    # وطرحها بيزحزح كل التوقيتات (وكان بيوقف بناء سليم في البوابة).
    if not (starts and ends and abs(starts[0]) < 1e-6):
        return 0.0
    return max(0.0, ends[0] - LEAD_KEEP)     # trim_silence بيسيب LEAD_KEEP قبل الكلام


def karaoke_line(words, scene_start, scene_end, accent, text_color):
    """سطر ASS بتوقيت كلمة بكلمة باستخدام \k.

    الألوان: قبل ما الكلمة تتقال بلون النص، وبعدها بلون الأكسنت (زي الكاريوكي).
    """
    if not words:
        return None
    parts = []
    for i, (a, b, w) in enumerate(words):
        nxt = words[i + 1][0] if i + 1 < len(words) else b
        dur = max(1, int(round((nxt - a) * 100)))
        parts.append(f"{{\\k{dur}}}{w}")
    body = " ".join(parts)
    start = max(scene_start, words[0][0])
    end = min(scene_end, max(words[-1][1], start + 0.4))
    return start, end, body


def ass_time(x):
    h = int(x // 3600); m = int(x % 3600 // 60); s = x % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def srt_time(x):
    """وقت SRT: HH:MM:SS,mmm"""
    ms = int(round(max(x, 0.0) * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(path, scenes, starts, durs):
    """ملف ترجمة .srt بنفس توقيتات الترجمة المحروقة بالظبط.

    التوقيت جاي من مدة كل مقطع صوتي الحقيقية بعد القص، مش من تقدير، عشان
    الترجمة تفضل متطابقة مع الكلام حتى لو المشهد خد وقفة زيادة.
    """
    cues = []
    for i, sc in enumerate(scenes):
        t0 = starts[i]
        t1 = t0 + max(durs[i], 0.5)
        cues.append(f"{i + 1}\n{srt_time(t0)} --> {srt_time(t1)}\n{sc['text'].strip()}\n")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # UTF-8 من غير BOM: libass وVLC وYouTube بيفهموه، والـBOM بيطلع مربع في الأول
    path.write_text("\n".join(cues), encoding="utf-8", newline="\n")
    return path


# هوامش الترجمة الجانبية في الـASS (المحاذاة ٢ = تحت في النص).
SUB_MARGIN_L = 80
SUB_MARGIN_R = 80


def ass_layout(theme):
    """مواضع الكابشن اللي الـASS بيطلبها: هوامش وقياس ومحاذاة.

    أداة QC بتقارن الصندوق المقيس بالبكسل بالهوامش دي (عشان تتأكد إن الرسم
    بيحترم الستايل)، وبهوامش المنصة، على نفس الكابشن اللي بيتطبع.
    """
    side = int(theme.get("sub_margin_side") or SUB_MARGIN_L)
    return {"margin_l": side, "margin_r": side,
            "margin_v": int(theme["sub_margin_v"]), "size": int(theme["sub_size"]),
            "alignment": 2, "play_w": W, "play_h": H}


def build_ass(scenes, starts, durs, theme, karaoke_lines=None):
    """سطور الترجمة (ASS) من نفس بيانات البناء.

    دي الطريقة الوحيدة اللي الكابشن بيتكتب بيها: الرندر بيستدعيها، وأداة
    QC (tools/qc_caption.py) بتستدعيها كمان عشان تفحص نفس الكابشن اللي بيتطبع،
    مش نسخة تانية منه.
    """
    lay = ass_layout(theme)
    family = theme.get("sub_font") or SUB_FAMILY
    outline = int(theme["sub_outline"])
    margins = f"{lay['margin_l']},{lay['margin_r']},{lay['margin_v']}"
    ass = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}",
        "WrapStyle: 0", "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        (f"Style: Default,{family},{lay['size']},{theme['sub_color']},&H00FFFFFF,"
         f"&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,{outline},0,2,{margins},1"),
        (f"Style: Karaoke,{family},{lay['size']},{ass_color(theme['accent'])},"
         f"{theme['sub_color']},&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,"
         f"{outline},0,2,{margins},1"),
        "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for i, sc in enumerate(scenes):
        # الترجمة تفضل لحد آخر المشهد (بما فيه الوقفة) عشان الشاشة ما تفضلش فاضية
        line = (karaoke_lines or {}).get(i)
        if line:
            a0, b0, body = line
            ass.append(f"Dialogue: 0,{ass_time(a0)},{ass_time(b0)},Karaoke,,0,0,0,,{body}")
        else:
            ass.append(f"Dialogue: 0,{ass_time(starts[i])},"
                       f"{ass_time(starts[i] + durs[i])},Default,,0,0,0,,{sc['text']}")
    return "\n".join(ass)


# ===== كابشن Pango (طريق ب) =====
def _rgb01(colour):
    """لون -> (r, g, b) في 0..1 لـCairo.

    بيقبل "0xRRGGBB" أو رقم RGB (زي accent في الثيم)، و"&HAABBGGRR" (ASS).
    الترتيب مختلف بين الاتنين، وخلطهم بيقلب الأحمر والأزرق في الكابشن.
    """
    s = str(colour).strip()
    try:
        if s.upper().startswith("&H"):
            h = s[2:].zfill(8)[-8:]
            bb, gg, rr = h[2:4], h[4:6], h[6:8]
            return (int(rr, 16) / 255.0, int(gg, 16) / 255.0, int(bb, 16) / 255.0)
        v = int(s, 16) if s.lower().startswith("0x") else int(s, 0)
        return (((v >> 16) & 255) / 255.0, ((v >> 8) & 255) / 255.0, (v & 255) / 255.0)
    except ValueError:
        return (1.0, 1.0, 1.0)


def needs_pango(text):
    """السطر محتاج Pango؟ عربي + حروف لاتينية في نفس السطر (libass بيلخبطه)."""
    t = str(text or "")
    has_ar = any("\u0600" <= ch <= "\u06ff" for ch in t)
    has_latin = any("a" <= ch.lower() <= "z" for ch in t)
    return has_ar and has_latin


def _ink_box(png):
    """صندوق الحبر في صورة رمادية: (x0, y0, x1, y1) أو None."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(png), "-pix_fmt", "gray",
                          "-f", "rawvideo", "-"], capture_output=True).stdout
    if not raw:
        return None
    w = int(subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                            "stream=width", "-of", "csv=p=0", str(png)],
                           capture_output=True, text=True).stdout.strip() or 0)
    if not w:
        return None
    h = len(raw) // w
    rows = [y for y in range(h) if max(raw[y * w:(y + 1) * w]) > 40]
    if not rows:
        return None
    cols = []
    for y in rows:
        row = raw[y * w:(y + 1) * w]
        cols += [x for x in range(w) if row[x] > 40]
    return (min(cols), rows[0], max(cols), rows[-1])


def calibrate_pango_size(theme, work):
    """حجم Pango اللي يخلي ارتفاع الحبر مطابق لـlibass (±1px).

    مش عامل ثابت: بنقيس السطر المرجعي في المسارين ونصحّح، مرتين لو احتاج.
    """
    ref = "الأسطى 2027"
    family = theme.get("sub_font") or SUB_FAMILY
    ass = build_ass([{"text": ref}], [0.0], [3.0], theme)
    ap = work / "calib.ass"
    ap.write_text(ass, encoding="utf-8")
    sh(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
        f"color=c=black:s={W}x{H}:d=0.2", "-vf", f"subtitles={ap.name}",
        "-frames:v", "1", str(work / "calib_libass.png")], cwd=str(work))
    ref_box = _ink_box(work / "calib_libass.png")
    if not ref_box:
        return int(theme["sub_size"]), None
    target = ref_box[3] - ref_box[1] + 1
    size = float(theme["sub_size"])
    for _ in range(3):
        png = work / "calib_pango.png"
        pango_caption.render_line(ref, png, family, size, W, H,
                                  int(theme["sub_margin_v"]))
        box = _ink_box(png)
        if not box:
            break
        got = box[3] - box[1] + 1
        if abs(got - target) <= 1:
            break
        size = max(8.0, size * target / got)
    png = work / "calib_pango.png"
    pango_caption.render_line(ref, png, family, size, W, H, int(theme["sub_margin_v"]))
    box = _ink_box(png)
    factor = (size / float(theme["sub_size"])) if theme["sub_size"] else None
    return int(round(size)), {"libass_ink_h": target,
                              "pango_ink_h": (box[3] - box[1] + 1) if box else None,
                              "factor": round(factor, 3) if factor else None}


def overlay_caption(seg, png, secs, out):
    """طبقة كابشن PNG فوق مقطع المشهد (الوقت محلي للمقطع)."""
    sh(["ffmpeg", "-y", "-v", "error", "-i", str(seg), "-loop", "1", "-i", str(png),
        "-filter_complex", "[0:v][1:v]overlay=0:0:format=auto",
        "-t", f"{secs:.3f}", "-r", "25", "-c:v", "libx264", "-preset", "veryfast",
        "-crf", "20", "-pix_fmt", "yuv420p", str(out)])
    return out


def overlay_caption_words(seg, base_png, words, secs, out):
    """كابشن PNG + كلمات ملونة بصناديقها في أوقاتها (الوقت محلي للمقطع)."""
    args = ["ffmpeg", "-y", "-v", "error", "-i", str(seg),
            "-loop", "1", "-i", str(base_png)]
    for w in words:
        args += ["-loop", "1", "-i", str(w["png"])]
    parts = ["[0:v][1:v]overlay=0:0:format=auto[v0]"]
    for n, w in enumerate(words, start=2):
        parts.append(f"[v{n - 2}][{n}:v]overlay={w['x']}:{w['y']}:format=auto:"
                     f"enable='between(t,{w['t0']:.3f},{w['t1']:.3f})'[v{n - 1}]")
    args += ["-filter_complex", ";".join(parts), "-map", f"[v{len(words)}]",
             "-t", f"{secs:.3f}", "-r", "25", "-c:v", "libx264",
             "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(out)]
    sh(args)
    return out


# ===== موسيقى خلفية =====
BEDS = {"calm": "bed-calm.wav", "warm": "bed-warm.wav", "pulse": "bed-pulse.wav"}
MUSIC_DIR = REPO / "templates" / "explainer_ar" / "assets" / "music"


def music_bed(name):
    """موسيقى مولّدة بالسكربت (مفيش تراخيص لطرف تالت)، وبتتولد لوحدها أول مرة."""
    f = MUSIC_DIR / BEDS[name]
    if not f.exists():
        print(f"   بنولّد موسيقى \"{name}\" أول مرة (FFmpeg بس)…")
        sh(["bash", str(REPO / "tools" / "make_music.sh"), str(MUSIC_DIR), name])
    if not f.exists():
        raise BadScript(f"مش قادر أولّد موسيقى في {MUSIC_DIR}. "
                        f"شغّل  bash tools/make_music.sh  وشوف رسالة الخطأ.")
    return f


def resolve_music(a):
    """موسيقى الخلفية: اسم جاهز، أو مسار ملف، أو مفيش."""
    if a.no_music:
        return None
    m = (a.music or "").strip()
    if m in ("", "none", "no"):
        return None
    if m in ("auto", "default"):
        m = "calm"
    if m in BEDS:
        return music_bed(m)
    p = Path(m).expanduser()
    if not p.is_absolute():
        p = Path.cwd() / p
    if not p.exists():
        raise BadScript(f"مفيش ملف موسيقى على المسار {p}\n"
                        f"   المتاح جاهز: {', '.join(BEDS)} — أو حط مسار ملف عندك، "
                        f"أو --no-music.")
    return p


# ===== تحقق من السكريبت =====
class BadScript(Exception):
    """خطأ في السكريبت، بيتطبع كرسالة عربية واضحة من غير stack trace."""


MOTIONS = {"push_in", "push_out", "drift_right", "drift_left", "bob", "parallax"}

# مخطط السكريبت: بيوصف الشكل المسموح، وبيتطبع بـ--schema لتحرير أسهل في أي محرر.
SCHEMA = {
    "type": "object",
    "required": ["scenes"],
    "properties": {
        "format": {"type": "string", "enum": list(FORMATS)},
        "theme": {"type": ["string", "object"]},
        "characters": {"type": "object"},
        "scenes": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "required": ["text"],
                "properties": {
                    "text": {"type": "string", "minLength": 1},
                    "image": {"type": "string"},
                    "shot": {"type": "string", "enum": sorted(set(SHOT_MAP))},
                    "scene": {"type": "string"},
                    "image_prompt": {"type": "string"},
                    "cast": {"type": "array", "items": {"type": "string"}},
                    "characters": {"type": "array"},
                    "lens": {"type": "string"},
                    "light": {"type": "string"},
                    "motion": {"type": "string", "enum": sorted(MOTIONS)},
                    "number_style": {"type": "string", "enum": ["center", "corner"]},
                    "crop_top": {"type": "number"},
                },
            },
        },
    },
}

TYPE_AR = {"object": "كائن", "array": "قائمة", "string": "نص", "number": "رقم",
           "integer": "رقم صحيح", "boolean": "صح/غلط"}


def schema_check(data):
    """تحقق من الشكل حسب SCHEMA، برسائل عربية فيها المسار بالظبط."""
    errs = []

    def type_ok(v, want):
        want = want if isinstance(want, list) else [want]
        checks = {"object": lambda x: isinstance(x, dict),
                  "array": lambda x: isinstance(x, list),
                  "string": lambda x: isinstance(x, str),
                  "number": lambda x: isinstance(x, (int, float)) and not isinstance(x, bool),
                  "integer": lambda x: isinstance(x, int) and not isinstance(x, bool),
                  "boolean": lambda x: isinstance(x, bool)}
        return any(checks[w](v) for w in want if w in checks)

    for key, spec in SCHEMA["properties"].items():
        if key not in data:
            continue
        if not type_ok(data[key], spec["type"]):
            want = spec["type"] if isinstance(spec["type"], list) else [spec["type"]]
            errs.append(f'"{key}" لازم يكون {" أو ".join(TYPE_AR.get(w, w) for w in want)}')
            continue
        if "enum" in spec and data[key] not in spec["enum"]:
            errs.append(f'"{key}" لازم يكون واحد من: {", ".join(map(str, spec["enum"]))}')

    for miss in SCHEMA.get("required", []):
        if miss not in data:
            errs.append(f'ناقص "{miss}" — السكريبت لازم يكون فيه قائمة مشاهد')

    scenes = data.get("scenes")
    if isinstance(scenes, list):
        if not scenes:
            errs.append('"scenes" فاضية')
        for i, sc in enumerate(scenes, 1):
            if not isinstance(sc, dict):
                errs.append(f"المشهد {i}: لازم يكون كائن")
                continue
            for key, spec in SCHEMA["properties"]["scenes"]["items"]["properties"].items():
                if key not in sc:
                    continue
                if not type_ok(sc[key], spec["type"]):
                    want = spec["type"] if isinstance(spec["type"], list) else [spec["type"]]
                    errs.append(f"المشهد {i}: \"{key}\" لازم يكون "
                                f'{" أو ".join(TYPE_AR.get(w, w) for w in want)}')
                elif "enum" in spec and sc[key] not in spec["enum"]:
                    errs.append(f'المشهد {i}: "{key}" لازم يكون واحد من: '
                                f'{", ".join(map(str, spec["enum"]))}')
            if not str(sc.get("text") or "").strip():
                errs.append(f'المشهد {i}: "text" فاضي أو ناقص')
    return errs


def load_data(a):
    """بيقرا المشاهد من JSON أو من ملف نصي (--from-text)."""
    if a.from_text:
        if a.script:
            raise BadScript("استخدم واحد: ملف السكريبت أو --from-text، مش الاتنين مع بعض.")
        p = Path(a.from_text).expanduser()
        if not p.exists():
            raise BadScript(f"مفيش ملف النص: {p}")
        lines = p.read_text(encoding="utf-8-sig").splitlines()
        texts = [ln.strip() for ln in lines if ln.strip() and not ln.strip().startswith("#")]
        if not texts:
            raise BadScript(f"ملف النص فاضي: {p}\n"
                            f"   كل سطر مش متجاهَل بيتحول لمشهد، والسطور الفاضية "
                            f"واللي بتبدأ بـ# بتتجاهل.")
        print(f"   من نص: {len(texts)} مشهد ({p.name})")
        return {"scenes": [{"text": t} for t in texts]}

    if not a.script:
        raise BadScript("محتاج ملف السكريبت:  ./run.sh script.json out.mp4\n"
                        "   أو ملف نص فيه سطر لكل مشهد:  ./run.sh --from-text n.txt out.mp4")
    p = Path(a.script).expanduser()
    if not p.exists():
        raise BadScript(f"مفيش ملف السكريبت: {p}")
    raw = p.read_text(encoding="utf-8-sig")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise BadScript(
            f"ملف السكريبت مش JSON سليم: {p}\n"
            f"   السطر {e.lineno}، العمود {e.colno}: {e.msg}\n"
            f"   الأسباب الشايعة: فاصلة زيادة قبل }} أو ]، علامة تنصيص ناقصة، "
            f"أو شرطة/فاصلة عربية (،) بدل الإنجليزية (,).\n"
            f"   للفحص: python3 -m json.tool \"{p}\"")
    if not isinstance(data, dict):
        raise BadScript("السكريبت لازم يكون كائن JSON فيه \"scenes\"، "
                        "زي: {\"scenes\": [{\"text\": \"سطر\"}]}")
    return data


def validate(data, scenes):
    """يتأكد من السكريبت كله قبل أي رسم: رسالة عربية، رقم المشهد، والحل."""
    registry = data.get("characters") or {}
    if not isinstance(registry, dict):
        raise BadScript("\"characters\" لازم يكون كائن: كل شخصية باسمها وجواها \"look\".")
    for name, c in registry.items():
        if not isinstance(c, dict) or not str(c.get("look") or "").strip():
            raise BadScript(f"الشخصية \"{name}\" في characters ناقصة: لازم يكون فيها "
                            f"\"look\" بوصف الشكل، ونفس الوصف بيتكرر في كل مشهد.")
    if not isinstance(scenes, list):
        raise BadScript("\"scenes\" لازم تكون قائمة [...] فيها مشهد لكل سطر.")
    if not scenes:
        raise BadScript("\"scenes\" فاضية: ضيف مشهد واحد على الأقل.")
    total = len(scenes)
    shots = ", ".join(sorted(set(SHOT_MAP)))
    for i, sc in enumerate(scenes, 1):
        where = f"المشهد {i} من {total}"
        if not isinstance(sc, dict):
            raise BadScript(f"{where}: لازم يكون كائن زي {{\"text\": \"...\"}}.")
        text = sc.get("text")
        if text is None:
            raise BadScript(f"{where}: مفيش \"text\". ضيف سطر التعليق: "
                            f"{{\"text\": \"...\"}}.")
        if not isinstance(text, str) or not text.strip():
            raise BadScript(f"{where}: \"text\" فاضي. اكتب سطر التعليق، أو شيل المشهد.")
        shot = str(sc.get("shot") or "").strip()
        if shot and shot.lower() not in SHOT_MAP:
            raise BadScript(f"{where}: نوع اللقطة \"{shot}\" مش معروف.\n"
                            f"   المتاح: {shots}")
        for name in sc.get("cast") or []:
            if name not in registry:
                defined = ", ".join(sorted(registry)) or "مفيش ولا شخصية معرّفة"
                raise BadScript(f"{where}: بيستدعي شخصية \"{name}\" مش موجودة في "
                                f"characters.\n   المعرّف: {defined}")
        motion = sc.get("motion")
        if isinstance(motion, str) and motion not in MOTIONS:
            raise BadScript(f"{where}: حركة \"{motion}\" مش معروفة.\n"
                            f"   المتاح: {', '.join(sorted(MOTIONS))}")
        style = sc.get("number_style")
        if style and style not in ("center", "corner"):
            raise BadScript(f"{where}: \"number_style\" لازم center أو corner، "
                            f"مش \"{style}\".")
        img = sc.get("image")
        if img:
            p = Path(str(img)).expanduser()
            if not p.is_absolute():
                p = SCRIPT_DIR / p
            if not p.exists():
                raise BadScript(f"{where}: مفيش صورة على المسار {p}\n"
                                f"   المسار نسبي لمكان ملف السكريبت، أو حط مسار مطلق، "
                                f"أو شيل \"image\" وخلي المشهد خلفية متدرجة.")
    return registry


def resolve_ledger_path(a, out, srt_out):
    """مسار دفتر المدد، مع رفض أي مسار بيطابق ملف من ملفات البناء.

    الكتابة على MP4 أو SRT أو أي مدخل = فقد ملف، فبترفض قبل ما تكتب أي حاجة.
    """
    p = Path(a.ledger).expanduser() if a.ledger else out.with_suffix(".durations.json")
    target = p.resolve()
    protected = {out.resolve()}
    if srt_out:
        protected.add(Path(srt_out).expanduser().resolve())
    for key in ("script", "from_text", "source", "music", "theme", "image_cache"):
        v = getattr(a, key, None)
        if v:
            try:
                protected.add(Path(v).expanduser().resolve())
            except (OSError, ValueError):
                continue
    if a.audio_dir:
        for f in Path(a.audio_dir).expanduser().glob("s*.wav"):
            protected.add(f.resolve())
    if target in protected:
        raise BadScript(
            f"مسار الدفتر {p} هو نفسه ملف من ملفات البناء ({target.name}). "
            f"الكتابة فوقه تفقد الملف، فاترفض قبل أي كتابة. اختار مسار تاني "
            f"لـ--ledger.")
    return p


def check_audio_dir(a, total):
    """ملفات التسجيل: رسالة واضحة بأول مشهد ناقص بدل ما تقع في نص الشغل."""
    if not a.audio_dir:
        return
    d = Path(a.audio_dir).expanduser()
    if not d.is_dir():
        raise BadScript(f"مجلد الصوت مش موجود: {d}")
    for i in range(1, total + 1):
        if not (d / f"s{i:02d}.wav").exists():
            raise BadScript(f"مفيش ملف صوت للمشهد {i} من {total}: {d / f's{i:02d}.wav'}\n"
                            f"   سمّي التسجيلات s01.wav وs02.wav … بنفس ترتيب المشاهد.")


def main():
    ap = argparse.ArgumentParser(
        description="سكريبت JSON أو ملف نص -> فيديو عمودي بترجمة عربية.")
    ap.add_argument("script", nargs="?", help="ملف السكريبت JSON")
    ap.add_argument("output", help="ملف الفيديو الناتج (mp4)")
    ap.add_argument("--from-text", default=None,
                    help="ملف نص عادي: كل سطر مشهد (بدل JSON)")
    ap.add_argument("--audio-dir", default=None,
                    help="مجلد فيه s01.wav, s02.wav ... بدل التوليد")
    ap.add_argument("--tts", action="store_true",
                    help="يولّد التعليق الصوتي من نص المشاهد")
    ap.add_argument("--voice", default=DEFAULT_VOICE, help="صوت التعليق (افتراضي مصري)")
    ap.add_argument("--rate", default="+8%", help="سرعة التعليق")
    ap.add_argument("--silent", action="store_true",
                    help="فيديو من غير صوت (افتراضي لو مفيش --tts ولا --audio-dir)")
    ap.add_argument("--gap", type=float, default=0.35)
    ap.add_argument("--music", default="auto",
                    help="موسيقى خلفية: auto (افتراضي) أو calm/warm/pulse أو مسار ملف، "
                         "أو none")
    ap.add_argument("--music-volume", type=float, default=0.35,
                    help="مستوى الموسيقى تحت الكلام (افتراضي ٠.٣٥)")
    ap.add_argument("--no-music", action="store_true", help="فيديو من غير موسيقى")
    ap.add_argument("--srt", default=None,
                    help="مسار ملف الترجمة (افتراضي: جنب الفيديو بنفس الاسم)")
    ap.add_argument("--no-srt", action="store_true", help="مفيش ملف ترجمة")
    ap.add_argument("--image-provider", default="auto",
                    help="مزوّد الصور: auto (افتراضي) أو pollinations أو openai "
                         "(محتاج CONTENTKIT_IMAGE_API) أو none")
    ap.add_argument("--image-source", choices=["auto", "ai", "drawn"], default="auto",
                    help="auto: خدمة مجانية لو فيه وصف سينمائي، وإلا رسم")
    ap.add_argument("--image-cache", default=None,
                    help="مجلد كاش الصور (افتراضي: assets/images جنب السكريبت)")
    ap.add_argument("--image-max-wait", type=float, default=180,
                    help="أقصى انتظار لخدمة الصور قبل الرجوع للرسم")
    ap.add_argument("--image-seed", type=int, default=None,
                    help="بذرة التوليد (نفس البذرة = صورة قريبة)")
    ap.add_argument("--encode-preset", default="medium",
                    help="preset ترميز x264 للتصدير النهائي (medium افتراضي، veryfast أسرع)")
    ap.add_argument("--number-style", choices=["center", "corner"], default="center",
                    help="رقم المشهد: كبير في النص، أو صغير فوق شريط الترجمة")
    ap.add_argument("--crop-top", type=float, default=0.0,
                    help="قص نسبة من أعلى الصورة قبل الحركة (٠ = مفيش)")
    ap.add_argument("--images-only", action="store_true",
                    help="يولّد الصور بس ويقف")
    ap.add_argument("--total", type=float, default=None,
                    help="مدة الفيديو بالثواني (بيطوّل بس)")
    ap.add_argument("--source", default=None, help="فيديو تاخد منه المدة")
    ap.add_argument("--jobs", type=int, default=1,
                    help="عدد المشاهد اللي تترندر في نفس الوقت (افتراضي ١). "
                         "المشاهد مستقلة، فالزيادة بتسرّع.")
    ap.add_argument("--validate-only", action="store_true",
                    help="يتحقق من السكريبت ويطبع ملخص، من غير رندر")
    ap.add_argument("--schema", action="store_true",
                    help="يطبع مخطط السكريبت JSON وينتهي")
    ap.add_argument("--auto-edit", action="store_true",
                    help="مونتاج تلقائي: الفاصل والانتقال بيتحددوا من وقفات الكلام")
    ap.add_argument("--lexicon", default=None,
                    help="ملف قاموس تشكيل JSON (افتراضيًا tashkeel.json جنب السكريبت)")
    ap.add_argument("--tashkeel", default="off", choices=["off", "auto"],
                    help="auto: تشكيل تلقائي للتعليق بمكتبة CATT (تثبيت اختياري)")
    ap.add_argument("--tashkeel-report", action="store_true",
                    help="يطبع تغطية التشكيل وينتهي، من غير رندر")
    ap.add_argument("--numbers", action="store_true",
                    help="يشغّل رقم المشهد على الكادر (مطفي افتراضيًا)")
    ap.add_argument("--counter", action="store_true",
                    help="يشغّل العدّاد 01 / 06 (مطفي افتراضيًا)")
    ap.add_argument("--karaoke", action="store_true",
                    help="ترجمة كلمة بكلمة (\k) بتوقيتات edge-tts")
    ap.add_argument("--format", default=None, choices=list(FORMATS),
                    help="مقاس الفيديو: 9:16 (افتراضي) أو 4:5 أو 1:1 أو 16:9")
    ap.add_argument("--theme", default=None,
                    help="ثيم بالاسم (night, paper) أو مسار ملف JSON، أو سايبه فاضي "
                         "لو الثيم جوّه السكريبت")
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--ledger", default=None,
                    help="مسار دفتر المدد (افتراضي: جنب الفيديو بنفس الاسم)")
    ap.add_argument("--caption-renderer", choices=["auto", "libass", "pango"],
                    default="auto",
                    help="auto: libass، وPango للسطر العربي اللي فيه لاتيني · "
                         "pango: كل الكابشن بـPango · libass: قبول صريح لعيب الترتيب")
    ap.add_argument("--require-word-timing", action="store_true",
                    help="يقف لو مفيش توقيتات WordBoundary بدل ما يرجع لكابشن جمل")
    a = ap.parse_args()

    global SCRIPT_DIR
    if a.script:
        SCRIPT_DIR = Path(a.script).expanduser().resolve().parent
    elif a.from_text:
        SCRIPT_DIR = Path(a.from_text).expanduser().resolve().parent
    else:
        SCRIPT_DIR = Path.cwd()

    global SUB_FAMILY, W, H, IMG_W, IMG_H
    SUB_FAMILY = arabic_font_family()
    if a.schema:
        print(json.dumps(SCHEMA, ensure_ascii=False, indent=2))
        return
    data = load_data(a)
    fmt = (a.format or data.get("format") or "9:16")
    if fmt not in FORMATS:
        raise BadScript(f'المقاس "{fmt}" مش مدعوم. المتاح: {", ".join(FORMATS)}')
    W, H, IMG_W, IMG_H = FORMATS[fmt]
    scenes = data.get("scenes")
    registry = validate(data, scenes)
    if a.silent and (a.tts or a.audio_dir):
        raise BadScript("--silent مابيتفعش مع --tts أو --audio-dir: اختار واحد.\n"
                        "   --silent = فيديو من غير صوت، --tts = تعليق من النص، "
                        "--audio-dir = تسجيلك.")
    if a.music_volume < 0 or a.music_volume > 2:
        raise BadScript("--music-volume لازم يكون بين ٠ و٢ (٠.٢٢ يعني ٢٢٪ من صوت الكلام).")
    check_audio_dir(a, len(scenes))
    theme = load_theme(a, data)
    if a.numbers:
        theme["number"] = True
    if a.counter:
        theme["counter"] = True
    theme["sub_size"] = max(18, round(float(theme["sub_size"]) * H / 1920))
    theme["sub_margin_v"] = max(10, round(float(theme["sub_margin_v"]) * H / 1920))
    print(f"   مقاس: {fmt} ({W}×{H}) · ثيم: {theme['name']}")
    if theme.get("logo"):
        lp = Path(str(theme["logo"])).expanduser()
        if not lp.is_absolute():
            lp = SCRIPT_DIR / lp
        if not lp.exists():
            raise BadScript(f"الثيم: مفيش صورة شعار على المسار {lp}")
        theme["logo"] = str(lp)
    karaoke_on = bool(a.karaoke or theme.get("karaoke"))
    if karaoke_on and a.silent:
        print("   تنبيه: الكاريوكي محتاج صوت وتوقيتات كلمات، فمش هيشتغل مع --silent")
        karaoke_on = False
    lexicon, lex_from = {}, None
    if tashkeel:
        lex_path = a.lexicon or (SCRIPT_DIR / "tashkeel.json")
        if a.lexicon and not Path(a.lexicon).expanduser().exists():
            raise BadScript(f"مفيش ملف قاموس على المسار {a.lexicon}")
        if Path(lex_path).exists():
            try:
                lexicon = tashkeel.load_lexicon(Path(lex_path).expanduser())
            except SystemExit as e:
                raise BadScript(str(e))
            lex_from = str(lex_path)

    if a.tashkeel == "auto":
        if a.silent or a.audio_dir:
            print("   تنبيه: --tashkeel auto بيشكّل التعليق المولّد بس، "
                  "ومفيش تعليق هنا — هيتجاهل")
        elif not (tashkeel and tashkeel.auto_available()):
            raise BadScript(tashkeel.AUTO_HINT if tashkeel else "مكتبة التشكيل مش موجودة")

    if a.tashkeel_report:
        print(f"تقرير التشكيل{f' (القاموس: {lex_from})' if lex_from else ''}:")
        for i, sc in enumerate(scenes, 1):
            cov = tashkeel.coverage(str(sc.get("text", "")))
            print(f"   مشهد {i}: {cov['percent']:.0f}% "
                  f"({cov['vocalised']}/{cov['total']})")
        print(tashkeel.report("\n".join(str(sc.get("text", "")) for sc in scenes),
                              lexicon))
        return

    if a.validate_only:
        errs = schema_check(data)
        if errs:
            raise BadScript("السكريبت فيه مشاكل:\n   " + "\n   ".join(errs))
        words = sum(len(str(sc.get("text", "")).split()) for sc in scenes)
        est = words / 2.6 + 0.6 * len(scenes) + 0.35 * max(0, len(scenes) - 1)
        print("السكريبت سليم ✓")
        print(f"   مشاهد: {len(scenes)} · كلمات: {words} · مدة تقديرية: {est:.1f} ث")
        print(f"   مقاس: {fmt} · ثيم: {theme['name']}")
        print(f"   شخصيات: {', '.join(theme and (data.get('characters') or {}).keys()) or 'مفيش'}")
        print(f"   صور: {sum(1 for sc in scenes if sc.get('image'))} من ملفات، "
              f"{sum(1 for sc in scenes if has_cinematic(sc))} من وصف سينمائي")
        print(f"   مزوّد الصور: {provider_of(a)} · موسيقى: "
              f"{'مفيش' if a.no_music else (a.music or 'auto')}")
        return
    music = resolve_music(a)

    out = Path(a.output).expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    srt_out = None
    if not a.no_srt:
        srt_out = Path(a.srt).expanduser() if a.srt else out.with_suffix(".srt")
    led_path = resolve_ledger_path(a, out, srt_out)
    cache = Path(a.image_cache) if a.image_cache else SCRIPT_DIR / "assets" / "images"
    cache.mkdir(parents=True, exist_ok=True)
    mpath = cache / "manifest.json"
    manifest = json.loads(mpath.read_text(encoding="utf-8")) if mpath.exists() else {}

    provider = provider_of(a)
    if provider != "pollinations" or a.image_provider:
        print(f"   مزوّد الصور: {provider}")
    print(f"0/4 صور {len(scenes)} مشهد (المصدر: {a.image_source})")
    images = [resolve_image(sc, i, a, cache, manifest, registry, provider)
              for i, sc in enumerate(scenes, 1)]
    made = sum(1 for k in manifest if manifest[k].get("file"))
    print(f"   صور من الخدمة: {made}/{len(scenes)}  (الكاش: {cache})")
    if a.images_only:
        print("خلصت الصور بس (--images-only)")
        return

    work = Path(tempfile.mkdtemp(prefix="explainer_"))
    try:
        print(f"1/4 صوت {len(scenes)} مشهد")
        mode = ("audio-dir" if a.audio_dir
                else ("tts" if (a.tts and not a.silent) else "silent"))
        wavs, aud = [], []
        scene_words = {}
        entries = []                      # سطور دفتر المدد
        no_timing = []                    # مشاهد اتطلب لها كاريوكي ومفيش توقيت
        lex_hits = [0]
        auto_hits = [0]
        pauses = []
        auto_edit = bool(a.auto_edit)
        for i, sc in enumerate(scenes, 1):
            w = work / f"s{i:02d}.wav"
            raw_src = None
            words, tmeta = [], {"source": None, "note": "بناء صامت: مفيش صوت"}
            if a.audio_dir:
                raw_src = Path(a.audio_dir).expanduser() / f"s{i:02d}.wav"
                words, tmeta = read_sidecar_timings(raw_src, sc["text"])
                trim_silence(raw_src, w)
                if words:
                    off = speech_offset(raw_src)
                    words = [(max(0.0, t0 - off), max(0.0, t1 - off), t)
                             for t0, t1, t in words]
            elif a.tts and not a.silent:
                raw_src = work / f"s{i:02d}.raw.wav"
                tts_text, n_lex = (tashkeel.apply_lexicon(sc["text"], lexicon)
                                   if tashkeel else (sc["text"], 0))
                if n_lex:
                    lex_hits[0] += n_lex
                if a.tashkeel == "auto" and not a.silent:
                    tts_text = tashkeel.auto_vocalise(tts_text)
                    auto_hits[0] += 1
                words, tmeta = synthesize_scene(tts_text, raw_src, a.voice, a.rate)
                trim_silence(raw_src, w)
                if words:
                    off = speech_offset(raw_src)
                    words = [(max(0.0, t0 - off), max(0.0, t1 - off), t)
                             for t0, t1, t in words]
            else:
                secs = max(1.5, len(sc["text"].split()) / 2.6 + 0.6)
                sh(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                    f"anullsrc=r=48000:cl=mono:d={secs:.2f}", w])
            if words and karaoke_on:
                scene_words[i - 1] = words
            elif karaoke_on:
                no_timing.append(i)
            wavs.append(w)
            aud.append(dur(w))
            bounds = silence_bounds(raw_src) if raw_src else None
            if words:
                tmeta = dict(tmeta, audio_sha256=sha256_file(raw_src))
            entries.append(ledger.scene(
                i, sc["text"],
                raw_s=bounds["total"] if bounds else None,
                trimmed_s=aud[-1],
                lead_s=bounds["lead_trimmed"] if bounds else 0.0,
                tail_s=bounds["tail_trimmed"] if bounds else 0.0,
                tail_pause_s=(tail_pause(raw_src) if (raw_src and auto_edit) else None),
                timings=words or None,
                timing_meta=tmeta,
                match=ledger.match_timings(words, sc["text"]) if words else None,
            ))
            # وقفة بعد الكلام: من الملف الأصلي (قبل قص الصمت)
            if auto_edit and raw_src:
                pauses.append(entries[-1]["tail_pause_s"] or 0.0)

        gaps = [a.gap] * max(0, len(aud) - 1)
        if auto_edit and pauses:
            gaps = []
            for i in range(len(aud) - 1):
                p_raw = pauses[i] if i < len(pauses) else a.gap
                gaps.append(round(min(max(p_raw, 0.12), 0.9), 2))
            print("   مونتاج تلقائي — الوقفات المقاسة: "
                  + "، ".join(f"{g:.2f}s" for g in gaps))
        natural = sum(aud) + sum(gaps)
        target = a.total
        if target is None and a.source:
            target = dur(a.source)
        holds = [0.0] * len(aud)
        if target is not None:
            if target > natural + 0.05:
                extra = target - natural
                total_aud = sum(aud)
                holds = [extra * (d / total_aud) for d in aud]
                print(f"   مدة مطلوبة {target:.2f}s > التعليق {natural:.2f}s: "
                      f"توزيع {extra:.2f}s وقفات على المشاهد")
            else:
                print(f"   مدة مطلوبة {target:.2f}s <= التعليق {natural:.2f}s: "
                      f"مفيش قص ولا تسريع، الفيديو هيطلع {natural:.2f}s")
        # المشاهد والفاصل بيتقطعوا فريمات كاملة: نكمّم قبل حساب الـtimeline
        # عشان التوقيتات والكابشن يطابقوا الصورة بالظبط.
        scene_dur = [quantize(aud[i] + holds[i]) for i in range(len(aud))]
        holds = [scene_dur[i] - aud[i] for i in range(len(aud))]
        gaps = [quantize(g) for g in gaps]
        starts = []
        t = 0.0
        for i, d in enumerate(scene_dur):
            starts.append(t)
            t += d + (gaps[i] if i < len(gaps) else 0)
        total_len = t
        for i, h in enumerate(holds):
            entries[i]["hold_s"] = round(h, 4)

        # ===== دفتر المدد والبوابة: قبل الرندر =====
        # أي فقد غير مفسّر > 0.25s بيوقف البناء هنا، فمفيش MP4 بيطلع من بناء ناقص.
        led = ledger.finalize(ledger.new(out, mode), entries, gaps, target)
        ledger.gate(led)
        for line in ledger.summary_lines(led):
            print(line)
        ledger.write(led_path, led)
        if not led["gate"]["ok"]:
            led["status"] = "failed"
            ledger.write(led_path, led)
            print(f"وقفت البناء قبل الرندر — مفيش MP4 من البناء ده. الدفتر: {led_path}")
            if out.exists():
                print(f"   ملاحظة: {out.name} موجود من بناء قديم، ومسيبه زي ما هو.")
            if a.keep:
                print(f"ملفات الشغل: {work}")
            sys.exit(1)
        if no_timing:
            msg = (f"مفيش توقيتات WordBoundary لـ{len(no_timing)} مشهد "
                   f"({', '.join(f'{i:02d}' for i in no_timing)})")
            if a.require_word_timing:
                ledger.stop(led, f"{msg} — --require-word-timing")
                ledger.write(led_path, led)
                print(f"وقفت البناء: {msg} — --require-word-timing")
                print(f"الدفتر اتحدث: {led_path} (status: stopped)")
                if a.keep:
                    print(f"ملفات الشغل: {work}")
                sys.exit(1)
            print(f"   تنبيه: {msg} — كابشن جمل، من غير كاريوكي")

        if srt_out:
            write_srt(srt_out, scenes, starts, scene_dur)

        if auto_hits[0]:
            print(f"   تشكيل تلقائي (CATT): {auto_hits[0]} مشهد اتشكّل قبل التعليق")
        if lex_from and lex_hits[0]:
            print(f"   قاموس التشكيل: {lex_hits[0]} كلمة اتبدلت من {Path(lex_from).name}")
        print(f"2/4 مشاهد متحركة ({len(scenes)})")
        mask_png = work / "mask.png"
        if any(sc.get("motion") == "parallax" for sc in scenes):
            sh(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"nullsrc=s={W}x{H}",
                "-vf", ("format=gray,geq=lum='255*exp(-((X-%d)*(X-%d)+(Y-%d)*(Y-%d))"
                        "/(2*%d*%d))'" % (W // 2, W // 2, int(H * 0.46), int(H * 0.46),
                                          int(W * 0.36), int(W * 0.36))),
                "-frames:v", "1", str(mask_png)])
        def fade_for(gap):
            """انتقال أقصر مع الوقفة القصيرة، وأطول مع الوقفة الطويلة."""
            if gap <= 0.25:
                return 0.12, 0.12
            if gap <= 0.55:
                return 0.25, 0.25
            return 0.45, 0.45

        if auto_edit:
            fades = [fade_for(g)[0] for g in gaps]
            print("   انتقالات تلقائية: " + "، ".join(f"{f:.2f}s" for f in fades)
                  + " · بداية من الأسود 0.40s · نهاية لأسود 0.60s")

        # ===== اختيار مسار الكابشن لكل مشهد =====
        renderer = a.caption_renderer
        pango_scenes = {}
        pango_karaoke = {}
        if renderer in ("auto", "pango"):
            want = [i for i, sc in enumerate(scenes)
                    if renderer == "pango" or needs_pango(sc.get("text", ""))]
            if want:
                ok, why = pango_caption.available()
                if not ok:
                    if renderer == "pango":
                        print(f"وقفت البناء: --caption-renderer pango وPango مش متاح "
                              f"({why})")
                        if a.keep:
                            print(f"ملفات الشغل: {work}")
                        sys.exit(1)
                    print(f"وقفت البناء: {len(want)} مشهد محتاج Pango (سطر عربي فيه "
                          f"لاتيني) وPango مش متاح: {why}")
                    print("   الحل: نصّب Pango/Cairo (python3-gi · gir1.2-pango-1.0 · "
                          "libpangocairo) أو اقبل العيب صريحًا بـ--caption-renderer libass")
                    if a.keep:
                        print(f"ملفات الشغل: {work}")
                    sys.exit(1)
                size, calib = calibrate_pango_size(theme, work)
                print(f"   كابشن Pango: {len(want)} مشهد · الحجم {size}px "
                      f"(معايرة: حبر libass {calib['libass_ink_h']}px · Pango "
                      f"{calib['pango_ink_h']}px · العامل {calib['factor']})")
                for i in want:
                    sc = scenes[i]
                    png = work / f"cap{i + 1:02d}.png"
                    pango_caption.render_line(
                        str(sc["text"]), png, theme.get("sub_font") or SUB_FAMILY,
                        size, W, H, int(theme["sub_margin_v"]),
                        width_margin=int(theme.get("sub_margin_side")
                                        or SUB_MARGIN_L),
                        color=_rgb01(theme["sub_color"]))
                    pango_scenes[i] = png
                    if karaoke_on and scene_words.get(i):
                        clips = pango_caption.render_word_clips(
                            str(sc["text"]), work, theme.get("sub_font") or SUB_FAMILY,
                            size, W, H, int(theme["sub_margin_v"]),
                            _rgb01(theme["accent"]),
                            width_margin=int(theme.get("sub_margin_side")
                                             or SUB_MARGIN_L))
                        if len(clips) != len(scene_words[i]):
                            print(f"وقفت البناء: مشهد {i + 1} فيه "
                                  f"{len(scene_words[i])} كلمة موقوتة و{len(clips)} "
                                  f"صندوق من الـlayout — مش هلوّن بالتخمين")
                            sys.exit(1)
                        for c, (a0, b0, w0) in zip(clips, scene_words[i]):
                            if c["word"] != w0:
                                print(f"وقفت البناء: ترتيب الكلمات مش متطابق في "
                                      f"مشهد {i + 1} ({c['word']!r} ≠ {w0!r})")
                                sys.exit(1)
                            c["t0"], c["t1"] = a0, b0
                        pango_karaoke[i] = clips

        def one(i):
            seg = scene_video(work / f"seg{i:02d}.mp4", i, len(scenes), scene_dur[i - 1],
                               image=images[i - 1],
                               motion=scenes[i - 1].get("motion", i - 1),
                               crop_top=float(scenes[i - 1].get("crop_top", a.crop_top) or 0),
                               number_style=scenes[i - 1].get("number_style", a.number_style),
                               mask=mask_png, seed=(a.image_seed or 1000) + i,
                               theme=theme,
                               fade_in=((0.40 if i == 1 else
                                         fade_for(gaps[i - 2])[0])
                                        if auto_edit else 0.35),
                               fade_out=(0.60 if i == len(scenes) else
                                         fade_for(gaps[i - 1] if i - 1 < len(gaps)
                                                  else a.gap)[1])
                               if auto_edit else 0.35)
            if (i - 1) in pango_karaoke:
                seg = overlay_caption_words(seg, pango_scenes[i - 1],
                                            pango_karaoke[i - 1], scene_dur[i - 1],
                                            work / f"seg{i:02d}_cap.mp4")
            elif (i - 1) in pango_scenes:
                seg = overlay_caption(seg, pango_scenes[i - 1], scene_dur[i - 1],
                                      work / f"seg{i:02d}_cap.mp4")
            return seg

        jobs = max(1, min(int(a.jobs), len(scenes)))
        if jobs > 1:
            cpus = os.cpu_count() or 1
            print(f"   رندر متوازي: {jobs} مشهد في نفس الوقت ({cpus} نواة متاحة)")
            if jobs > cpus:
                print("   تنبيه: عدد المهام أكبر من الأنوية، فالزيادة مش هتسرّع")
        with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
            segs = list(pool.map(one, range(1, len(scenes) + 1)))
        gap_segs = {}
        for frames in sorted({max(1, int(round(g * FPS))) for g in gaps}):
            gp = work / f"gap_{frames}.mp4"
            sh(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                f"color=c={theme['gap']}:s={W}x{H}", "-frames:v", str(frames), "-r", "25",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                "-pix_fmt", "yuv420p", gp])
            gap_segs[frames] = gp
        timeline = []
        for i, seg in enumerate(segs):
            timeline.append(seg)
            if i < len(segs) - 1:
                timeline.append(gap_segs[max(1, int(round(gaps[i] * FPS)))])
        lst = work / "list.txt"
        lst.write_text("".join(f"file '{s}'\n" for s in timeline), encoding="utf-8")
        video = work / "video.mp4"
        # الدمج بـ-c copy: المقاطع كلها بنفس الباراميتر (نفس الإنكودر والمقاس والفريم ريت)،
        # فمفيش داعي لترميز تاني بيضيّع جودة ووقت. لو فشل لأي سبب، بنرجع لإعادة الترميز.
        try:
            sh(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst,
                "-c", "copy", video])
        except subprocess.CalledProcessError:
            print("   الدمج السريع فشل، بنعيد الترميز")
            sh(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst,
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                "-pix_fmt", "yuv420p", "-r", "25", video])

        print(f"3/4 صوت + ترجمة (المدة {total_len:.2f}s)")
        ins = ["-f", "lavfi", "-i", f"anullsrc=r=48000:cl=mono:d={total_len:.3f}"]
        for w in wavs:
            ins += ["-i", str(w)]
        parts, mix = [], ["[0:a]"]
        for i, w in enumerate(wavs):
            ms = int(round(starts[i] * 1000))
            parts.append(f"[{i + 1}:a]adelay={ms}|{ms}[d{i}]")
            mix.append(f"[d{i}]")
        graph = ";".join(parts) + ";" + "".join(mix) + \
            f"amix=inputs={len(mix)}:normalize=0:dropout_transition=0[voice]"
        voice = work / "voice.wav"
        sh(["ffmpeg", "-y", "-v", "error"] + ins + ["-filter_complex", graph,
            "-map", "[voice]", "-ar", "48000", "-ac", "1", voice])

        karaoke_lines = {}
        for i, sc in enumerate(scenes):
            if i in pango_scenes:
                continue          # الكابشن بيتحط كطبقة PNG فوق المشهد
            if karaoke_on and scene_words.get(i):
                karaoke_lines[i] = karaoke_line(
                    [(a0 + starts[i], b0 + starts[i], w0)
                     for a0, b0, w0 in scene_words[i]],
                    starts[i], starts[i] + scene_dur[i],
                    theme["accent"], theme["sub_color"])
        # المشاهد اللي كابشنها PNG مش بتتحط في الـASS، وإلا الكابشن يترسم مرتين.
        ass_scenes = [dict(sc, text="") if i in pango_scenes else sc
                      for i, sc in enumerate(scenes)]
        (work / "subs.ass").write_text(
            build_ass(ass_scenes, starts, scene_dur, theme, karaoke_lines),
            encoding="utf-8")

        if SUB_FAMILY == "sans-serif":
            print("   تنبيه: مفيش خط عربي معروف على الجهاز، libass هيختار بديل. "
                  "نزّل Noto Naskh Arabic لو الكابشن طالع بشكل غريب.")
        if not FONT:
            print("   تنبيه: مفيش خط للعناصر المتحركة على الجهاز، فالرقم والسهم "
                  "مش هيظهروا. حدّد خطك بـ CONTENTKIT_FONT=/path/to/font.ttf")
        print(f"   الثيم: {theme['name']} · خط الترجمة: {theme.get('sub_font') or SUB_FAMILY}")
        print("4/4 تصدير")
        # loudnorm على صوت فاضي (صمت) بيطلع NaN وساعتها AAC بيفشل،
        # فبنستخدمه بس لما يكون فيه صوت فعلاً (كلام أو موسيقى).
        loud = ("loudnorm=I=-16:TP=-1.5:LRA=11"
                if (a.tts or a.audio_dir or music) else "volume=1.0")
        logo_args, vpre = [], "[0:v]"
        if theme.get("logo"):
            lw = max(24, int(W * float(theme["logo_size"])))
            m = int(theme["logo_margin"])
            pos = {"tr": f"W-w-{m}:{m}", "tl": f"{m}:{m}",
                   "br": f"W-w-{m}:H-h-{m}", "bl": f"{m}:H-h-{m}"}[theme["logo_corner"]]
            logo_args = ["-i", theme["logo"]]
            li = 3 if music else 2       # ترتيب المدخلات: فيديو، صوت، (موسيقى)، شعار
            vpre = (f"[{li}:v]scale={lw}:-1[lg];"
                    f"[0:v][lg]overlay={pos}[vb];[vb]")
            print(f"   شعار: {Path(theme['logo']).name} ({lw}px، {theme['logo_corner']})")
        if music:
            # الموسيقى بتتنخفض لوحدها وقت الكلام عن طريق sidechain compression:
            # الصوت هو الـsidechain، فكل ما الكلام يبان الموسيقى تنزل وترجع في الفراغات.
            ducked = work / "music_ducked.wav"
            fade_out = max(total_len - 2.0, 0.0)
            sh(["ffmpeg", "-y", "-v", "error", "-stream_loop", "-1", "-i", str(music),
                "-i", str(voice), "-filter_complex",
                (f"[0:a]atrim=0:{total_len:.3f},asetpts=PTS-STARTPTS,"
                 f"volume={a.music_volume},afade=t=in:d=1.5,"
                 f"afade=t=out:st={fade_out:.2f}:d=2[mus];"
                 f"[mus][1:a]sidechaincompress=threshold=0.03:ratio=12:"
                 f"attack=15:release=400[duck]"),
                "-map", "[duck]", "-ar", "48000", "-ac", "1", ducked])
            fc = (f"[1:a][2:a]amix=inputs=2:normalize=0:duration=longest,"
                  f"alimiter=limit=0.95,{loud}[a]")
            sh(["ffmpeg", "-y", "-v", "error", "-i", video, "-i", voice, "-i", ducked,
                *logo_args,
                "-filter_complex", f"{vpre}subtitles=subs.ass[v];{fc}",
                "-map", "[v]", "-map", "[a]",
                "-c:v", "libx264", "-preset", a.encode_preset, "-crf", "20",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
                "-shortest", "-movflags", "+faststart", out], cwd=work)
            print(f"   موسيقى: {music.name} بمستوى {a.music_volume:.2f} مع ducking")
        elif theme.get("logo"):
            sh(["ffmpeg", "-y", "-v", "error", "-i", video, "-i", voice, *logo_args,
                "-filter_complex", f"{vpre}subtitles=subs.ass[v];[1:a]{loud}[a]",
                "-map", "[v]", "-map", "[a]",
                "-c:v", "libx264", "-preset", a.encode_preset, "-crf", "20",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
                "-shortest", "-movflags", "+faststart", out], cwd=work)
        else:
            sh(["ffmpeg", "-y", "-v", "error", "-i", video, "-i", voice,
                "-vf", "subtitles=subs.ass",
                "-af", loud,
                "-c:v", "libx264", "-preset", a.encode_preset, "-crf", "20",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
                "-shortest", "-movflags", "+faststart", out], cwd=work)
        out_seconds = dur(out)
        # فحص طول الناتج مقابل الـtimeline: آخر حارس بعد الرندر
        ledger.record_output(led, out_seconds, out.stat().st_size)
        ledger.write(led_path, led)
        if not led["gate"]["ok"]:
            out.unlink(missing_ok=True)
            for line in ledger.summary_lines(led):
                print(line)
            print(f"الناتج اتشال: طول الفيديو مش مطابق للـtimeline. الدفتر: {led_path}")
            if a.keep:
                print(f"ملفات الشغل: {work}")
            sys.exit(1)
        print(f"خلص: {out}  ({out.stat().st_size / 1e6:.2f} MB, {out_seconds:.1f}s)")
        print(f"الدفتر: {led_path}")
        if srt_out:
            print(f"الترجمة: {srt_out}  ({len(scenes)} سطر)")
        if a.keep:
            print(f"ملفات الشغل: {work}")
    finally:
        if not a.keep:
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    try:
        main()
    except BadScript as e:
        sys.exit(f"خطأ: {e}")
    except KeyboardInterrupt:
        sys.exit("اتوقفت.")
    except subprocess.CalledProcessError as e:
        cmd = " ".join(str(c) for c in (e.cmd or []))[:300]
        sys.exit(f"أمر خارجي فشل (كود {e.returncode}).\n"
                 f"   الأمر: {cmd}\n"
                 f"   ده غالبًا FFmpeg: جرّب من غير --music أو من غير --tts، "
                 f"وبص على رسالة الخطأ اللي فوق.")
    except Exception as e:                       # مفيش stack trace للمستخدم
        sys.exit(f"خطأ غير متوقع: {type(e).__name__}: {e}\n"
                 f"   ابعت الرسالة دي مع السكريبت لو المشكلة اتكررت.")
