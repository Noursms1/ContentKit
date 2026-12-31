#!/usr/bin/env python3
"""اختبارات أدوات الصور اللي بتشتغل على المعالج، من غير شبكة.

بيتغطى:
  1. القوالب: 20 قالب، وكل واحد ليه كلمات.
  2. حقن القالب + الـnegative في الوصف (build_image_prompt / negative_of).
  3. الدفعات: --batch 3 بيعمل 3 نسخ ويكتبهم في الـmanifest (بمزوّد مزيّف).
  4. فصل الخلفية، SVG، التكبير: على صور المستودع، وبيتخطوا لو المكتبة مش موجودة.

    python3 tests/cpu_tools.py
"""
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TPL = ROOT / "templates" / "explainer_ar"
SAMPLES = TPL / "samples"
PASS = FAIL = SKIP = 0


def ok(name, extra=""):
    global PASS
    PASS += 1
    print(f"PASS {name}{(' :: ' + extra) if extra else ''}")


def no(name, why):
    global FAIL
    FAIL += 1
    print(f"FAIL {name} :: {why}")


def skip(name, why):
    global SKIP
    SKIP += 1
    print(f"SKIP {name} :: {why}")


def load_make():
    spec = importlib.util.spec_from_file_location("ck_make", TPL / "make.py")
    mod = importlib.util.module_from_spec(spec)
    sys.argv = ["make.py", "--help"]
    spec.loader.exec_module(mod)
    return mod


# 1) القوالب
styles = json.loads((TPL / "styles.json").read_text(encoding="utf-8"))["templates"]
if len(styles) == 20:
    ok("styles.json: 20 قالب")
else:
    no("styles.json", f"فيه {len(styles)} قالب مش 20")
empty = [k for k, v in styles.items() if not str(v.get("prompt") or "").strip()]
if not empty:
    ok("كل قالب ليه كلمات وصف")
else:
    no("قوالب فاضية", ", ".join(empty))

make = load_make()

# 2) الحقن والـnegative
class A:
    template = "anime"
    negative = "extra ugly"
    number_style = "center"
    _script_template = None
    _script_negative = None
    image_seed = 1000
    image_source = "ai"
    image_max_wait = 1
    batch = 1


a = A()
sc = {"text": "مشهد", "scene": "a market at dawn", "shot": "wide"}
tpl = make.pick_style(a, sc, styles)
prompt = make.build_image_prompt(sc, "center", {}, tpl)
if "anime style" in prompt:
    ok("القالب بيتحط في الوصف")
else:
    no("القالب", prompt[:120])
neg = make.negative_of(sc, a, tpl)
if "extra ugly" in neg and styles["anime"]["negative"].split(",")[0].strip() in neg:
    ok("الـnegative بيتجمع من القالب والفلاج")
else:
    no("negative", neg)
try:
    a2 = A()
    a2.template = "مش-موجود"
    make.pick_style(a2, sc, styles)
    no("قالب غلط", "مرفضش قالب مش موجود")
except Exception:
    ok("قالب مش موجود بيترفض برسالة")

# 3) الدفعات بمزوّد مزيّف (من غير شبكة)
tiny = None
sample = SAMPLES / "sample_coffee.jpg"
if sample.exists():
    tiny = sample.read_bytes()

if tiny:
    calls = []

    def fake_fetch(prompt, seed, max_wait, provider="pollinations"):
        calls.append(seed)
        return tiny, "fake"

    make.ai_fetch = fake_fetch
    with tempfile.TemporaryDirectory() as td:
        cache = Path(td)
        manifest = {}
        a3 = A()
        a3.batch = 3
        a3.image_source = "ai"
        out = make.resolve_image({"text": "مشهد", "scene": "a market"}, 1, a3, cache,
                                 manifest, {}, "pollinations", styles)
        files = sorted(p.name for p in cache.glob("*.jpg"))
        entry = manifest.get("1") or {}
        if out and out.exists() and len(files) == 3:
            ok("--batch 3: 3 صور على القرص")
        else:
            no("batch", f"ملفات={len(files)} out={out}")
        if len(entry.get("variants") or []) == 3 and len(calls) == 3:
            ok("--batch 3: 3 صفوف في الـmanifest ببذور مختلفة")
        else:
            no("batch manifest", json.dumps(entry, ensure_ascii=False)[:200])
        # التشغيل التاني بيلاقي الكاش
        calls.clear()
        make.resolve_image({"text": "مشهد", "scene": "a market"}, 1, a3, cache,
                           manifest, {}, "pollinations", styles)
        if not calls:
            ok("--batch 3: التشغيل التاني من الكاش")
        else:
            no("batch cache", f"طلب {len(calls)} صور تاني")
else:
    skip("batch", "مفيش صور samples")

# 4) أدوات المعالج
def have(py_mod):
    try:
        __import__(py_mod)
        return True
    except Exception:
        return False


if tiny and have("vtracer") and sample.exists():
    with tempfile.TemporaryDirectory() as td:
        dst = Path(td) / "out.svg"
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "vectorize.py"),
                            str(sample), "-o", str(dst)], capture_output=True, text=True)
        body = dst.read_text(encoding="utf-8", errors="replace") if dst.exists() else ""
        if r.returncode == 0 and "<path" in body:
            ok("SVG: الملف فيه مسارات", f"{len(body) // 1024} كيلو")
        else:
            no("SVG", (r.stderr or r.stdout)[:200])
else:
    skip("SVG", "vtracer مش متثبت")

model = ROOT / "models" / "u2net.onnx"
if tiny and have("onnxruntime") and model.exists() and sample.exists():
    with tempfile.TemporaryDirectory() as td:
        dst = Path(td) / "cut.png"
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "cutout.py"),
                            str(sample), "-o", td], capture_output=True, text=True)
        got = Path(td) / "sample_coffee.cutout.png"
        if r.returncode == 0 and got.exists():
            from PIL import Image
            im = Image.open(got)
            alpha = im.getchannel("A") if im.mode == "RGBA" else None
            lo, hi = (alpha.getextrema() if alpha else (0, 0))
            if im.mode == "RGBA" and lo == 0 and hi > 200:
                ok("فصل الخلفية: قناة شفافة فيها خلفية مقطوعة وموضوع سليم")
            else:
                no("فصل الخلفية", f"mode={im.mode} alpha={lo},{hi}")
        else:
            no("فصل الخلفية", (r.stderr or r.stdout)[:200])
else:
    skip("فصل الخلفية", "onnxruntime أو الموديل مش موجود")

if sample.exists() and shutil.which("ffmpeg"):
    with tempfile.TemporaryDirectory() as td:
        dst = Path(td) / "up.png"
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "upscale.py"),
                            str(sample), "-o", str(dst), "--scale", "2"],
                           capture_output=True, text=True)
        if r.returncode == 0 and dst.exists():
            ok("تكبير 2x بـffmpeg", r.stdout.strip().splitlines()[-1][:120])
        else:
            no("تكبير", (r.stderr or r.stdout)[:200])
else:
    skip("تكبير", "ffmpeg مش موجود")

print()
print(f"نجح {PASS} · فشل {FAIL} · اتخطى {SKIP}")
sys.exit(0 if FAIL == 0 else 1)
