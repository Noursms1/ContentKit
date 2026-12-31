#!/usr/bin/env python3
"""اختبارات مزوّد Cloudflare Workers AI (tools/cloudflare_ai.py).

الجزء الأول بيشتغل من غير شبكة خالص: القائمة البيضاء، شكل الطلب لكل نموذج،
المفتاح الناقص، وتنضيف السر من رسائل الخطأ. الجزء التاني (--live) بيولّد
صور حقيقية على الحساب.

    python3 tests/cloudflare.py           # من غير شبكة
    python3 tests/cloudflare.py --live    # + توليد حقيقي
"""
import base64
import contextlib
import importlib.util
import json
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
TPL = ROOT / "templates" / "explainer_ar"
sys.path.insert(0, str(ROOT / "tools"))
import cloudflare_ai as cf  # noqa: E402

LIVE = "--live" in sys.argv          # قبل load_make، لأنه بيلخبط sys.argv
PASS = FAIL = SKIP = 0
PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\x00" * 400).decode()
ACCT = "0123456789abcdef0123456789abcdef"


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


@contextlib.contextmanager
def env(**kv):
    """بيحط متغيرات بيئة مؤقتًا، وNone معناه نشيلها."""
    old = {}
    for k, v in kv.items():
        old[k] = os.environ.get(k)
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    try:
        yield
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def fake_post(payload=None, capture=None):
    def _post(url, body, headers, timeout):
        if capture is not None:
            capture.update(url=url, body=body, headers=headers, timeout=timeout)
        return payload if payload is not None else {"success": True, "result": {"image": PNG}}
    return _post


def boom(url, body, headers, timeout):
    raise AssertionError("الشبكة اتصلت في اختبار المفروض ميلمسهاش")


def raises(fn, *a, **kw):
    try:
        fn(*a, **kw)
    except cf.CloudflareError as e:
        return str(e)
    return None


def load_make():
    spec = importlib.util.spec_from_file_location("ck_make", TPL / "make.py")
    mod = importlib.util.module_from_spec(spec)
    sys.argv = ["make.py", "--help"]
    spec.loader.exec_module(mod)
    return mod


# ===== القائمة البيضاء =====
if cf.models() == ["flux-1-schnell", "flux-2-klein-4b"]:
    ok("القائمة البيضاء: نموذجان بس، والاتنين Apache-2.0",
       ", ".join(f"{m}={cf.MODELS[m]['licence']}" for m in cf.models()))
else:
    no("القائمة البيضاء", f"لقيت {cf.models()}")

for bad in ("flux-2-klein-9b", "flux-2-dev", "@cf/black-forest-labs/flux-2-dev",
            "flux-1-dev", "qwen-image"):
    msg = raises(cf.model_of, bad)
    if msg:
        ok(f"نموذج مرفوض: {bad}", msg[:60])
    else:
        no(f"نموذج مرفوض: {bad}", "اتقبل وهو المفروض يترفض")

with env(CONTENTKIT_CF_MODEL="flux-2-dev"):
    msg = raises(cf.model_of, None)
    if msg and "flux-2-dev" in msg:
        ok("متغير البيئة بيعدي على نفس القائمة", msg[:60])
    else:
        no("متغير البيئة", f"النتيجة: {msg}")

# ===== المفتاح والحساب =====
orig_post = cf._post
cf._post = boom
with env(CLOUDFLARE_API_TOKEN=None, CLOUDFLARE_ACCOUNT_ID=ACCT):
    msg = raises(cf.generate, "قطة")
    if msg and "CLOUDFLARE_API_TOKEN" in msg:
        ok("من غير توكن: رسالة واضحة ومن غير شبكة", msg[:70])
    else:
        no("من غير توكن", f"النتيجة: {msg}")

with env(CLOUDFLARE_API_TOKEN="tok_123456789", CLOUDFLARE_ACCOUNT_ID=None):
    msg = raises(cf.generate, "قطة")
    if msg and "CLOUDFLARE_ACCOUNT_ID" in msg:
        ok("من غير رقم حساب: رسالة واضحة", msg[:70])
    else:
        no("من غير رقم حساب", f"النتيجة: {msg}")

with env(CLOUDFLARE_API_TOKEN="tok_123456789", CLOUDFLARE_ACCOUNT_ID=ACCT):
    msg = raises(cf.generate, "   ")
    if msg:
        ok("وصف فاضي: مرفوض قبل الشبكة", msg[:60])
    else:
        no("وصف فاضي", "اتقبل")

# ===== شكل الطلب لكل نموذج =====
with env(CLOUDFLARE_API_TOKEN="tok_123456789", CLOUDFLARE_ACCOUNT_ID=ACCT):
    cap = {}
    cf._post = fake_post(capture=cap)
    data = cf.generate("قطة على كنبة", model="flux-1-schnell", width=576, height=1024)
    body = json.loads(cap["body"].decode("utf-8"))
    if set(body) == {"prompt", "steps"} and "width" not in body and "height" not in body:
        ok("flux-1-schnell: JSON من غير width/height", json.dumps(body, ensure_ascii=False)[:60])
    else:
        no("flux-1-schnell", f"الجسم: {body}")
    if cap["headers"]["Content-Type"] == "application/json":
        ok("flux-1-schnell: Content-Type JSON")
    else:
        no("flux-1-schnell content-type", cap["headers"]["Content-Type"])
    if cap["url"].endswith("/ai/run/@cf/black-forest-labs/flux-1-schnell") and ACCT in cap["url"]:
        ok("العنوان فيه الحساب والنموذج الصح")
    else:
        no("العنوان", cap["url"])
    if data == base64.b64decode(PNG):
        ok("الصورة راجعة زي ما هي (base64 اتفك)")
    else:
        no("الصورة", f"{len(data)} بايت")

    cap = {}
    cf._post = fake_post(capture=cap)
    cf.generate("قطة على كنبة", model="flux-2-klein-4b", width=577, height=1023)
    ctype = cap["headers"]["Content-Type"]
    raw = cap["body"]
    need = [b'name="prompt"', b'name="steps"', b'name="width"', b'name="height"']
    if ctype.startswith("multipart/form-data; boundary=") and all(n in raw for n in need):
        ok("flux-2-klein-4b: multipart فيه الحقول الأربعة")
    else:
        no("flux-2-klein-4b multipart", f"ctype={ctype} حقول={[n for n in need if n not in raw]}")
    if b"576" in raw and b"1024" in raw:
        ok("المقاس اتقرّب لمضاعفات ٨ (577x1023 -> 576x1024)")
    else:
        no("تقريب المقاس", raw[-200:].decode("utf-8", "replace"))

# ===== ردود فاشلة =====
with env(CLOUDFLARE_API_TOKEN="tok_123456789", CLOUDFLARE_ACCOUNT_ID=ACCT):
    cf._post = fake_post({"success": False, "errors": [{"code": 5006, "message": "Bad input"}]})
    msg = raises(cf.generate, "قطة")
    if msg and "5006" in msg:
        ok("رد فاشل من Workers AI: الخطأ بيوصل", msg[:70])
    else:
        no("رد فاشل", f"النتيجة: {msg}")

    cf._post = fake_post({"success": True, "result": {"image": base64.b64encode(b"hello" * 60).decode()}})
    msg = raises(cf.generate, "قطة")
    if msg and "مش صورة" in msg:
        ok("رد مش صورة: مرفوض", msg[:60])
    else:
        no("رد مش صورة", f"النتيجة: {msg}")

with env(CLOUDFLARE_API_TOKEN="SECRET_TOKEN_ABCDEF123456", CLOUDFLARE_ACCOUNT_ID=ACCT):
    txt = cf._redact("HTTP 401: bad token SECRET_TOKEN_ABCDEF123456 here")
    if "SECRET_TOKEN_ABCDEF123456" not in txt and "***" in txt:
        ok("التوكن بيتشال من رسائل الخطأ", txt[:60])
    else:
        no("تنضيف التوكن", txt[:80])

cf._post = orig_post

# ===== الربط مع make.py =====
try:
    mk = load_make()
except SystemExit:
    mk = None
if mk is None:
    skip("الربط مع make.py", "make.py مش اتحمّل")
else:
    if "cloudflare" in mk.PROVIDERS:
        ok("make.py: cloudflare في قائمة المزوّدين", ", ".join(mk.PROVIDERS))
    else:
        no("make.py PROVIDERS", str(mk.PROVIDERS))

    a = SimpleNamespace(image_provider="auto")
    with env(CLOUDFLARE_API_TOKEN="tok", CONTENTKIT_IMAGE_API=None):
        got = mk.provider_of(a)
    if got == "cloudflare":
        ok("auto مع توكن: بيروح لـcloudflare")
    else:
        no("auto مع توكن", got)

    with env(CLOUDFLARE_API_TOKEN=None, CONTENTKIT_IMAGE_API=None):
        got = mk.provider_of(a)
    if got == "pollinations":
        ok("auto من غير أي إعداد: pollinations زي الأول")
    else:
        no("auto من غير إعداد", got)

    with env(CLOUDFLARE_API_TOKEN="tok", CONTENTKIT_IMAGE_API="http://x/v1"):
        got = mk.provider_of(a)
    if got == "openai":
        ok("auto: CONTENTKIT_IMAGE_API ليه الأولوية")
    else:
        no("أولوية openai", got)

    a2 = SimpleNamespace(image_provider="nope")
    msg = None
    try:
        mk.provider_of(a2)
    except Exception as e:                     # BadScript
        msg = str(e)
    if msg and "cloudflare" in msg:
        ok("رسالة المزوّد الغلط بتذكر cloudflare")
    else:
        no("رسالة المزوّد الغلط", str(msg)[:80])

    gen_orig = cf.generate
    cf.generate = lambda *a, **k: b"\x89PNG\r\n\x1a\n" + b"\x00" * 400
    try:
        data, info = mk.ai_fetch("قطة", 7, 30, "cloudflare")
    finally:
        cf.generate = gen_orig
    if data and info.startswith("cloudflare:"):
        ok("make.ai_fetch بيمشي على المزوّد الجديد", info)
    else:
        no("ai_fetch cloudflare", f"data={bool(data)} info={info}")

    msg = None
    mk.cloudflare_ai = None
    try:
        data, info = mk.ai_fetch("قطة", 7, 30, "cloudflare")
        msg = info
    finally:
        mk.cloudflare_ai = cf
    if data is None and "cloudflare_ai" in str(msg):
        ok("من غير الموديول: رسالة واضحة مش انهيار", str(msg)[:60])
    else:
        no("من غير الموديول", f"data={bool(data)} info={msg}")


# ===== توليد حقيقي (اختياري) =====
def live():
    tok = os.environ.get("CLOUDFLARE_API_TOKEN")
    acct = os.environ.get("CLOUDFLARE_ACCOUNT_ID")
    if not (tok and acct):
        skip("توليد حقيقي", "محتاج CLOUDFLARE_API_TOKEN وCLOUDFLARE_ACCOUNT_ID")
        return
    outdir = Path("/tmp/ck_cloudflare")
    outdir.mkdir(parents=True, exist_ok=True)
    for model, (w, h) in (("flux-2-klein-4b", (512, 512)), ("flux-1-schnell", (576, 1024))):
        t0 = time.time()
        try:
            data = cf.generate("a red apple on a wooden table, plain light background",
                               model=model, width=w, height=h, timeout=180)
            took = time.time() - t0
            (outdir / f"{model}.jpg").write_bytes(data)
            ok(f"توليد حقيقي: {model}", f"{len(data)} بايت في {took:.1f}ث ({w}×{h})")
        except cf.CloudflareError as e:
            no(f"توليد حقيقي: {model}", str(e)[:120])
    t0 = time.time()
    try:
        data, info = mk.cloudflare_fetch("a stone tower on a green hill at dusk", 180)
        took = time.time() - t0
        if data:
            (outdir / "via_make.jpg").write_bytes(data)
            ok("توليد من مسار make.py", f"{info} · {len(data)} بايت في {took:.1f}ث")
        else:
            no("توليد من مسار make.py", str(info)[:120])
    except Exception as e:
        no("توليد من مسار make.py", f"{type(e).__name__}: {e}")


if LIVE:
    live()

print()
print(f"نجح {PASS} · فشل {FAIL} · اتخطى {SKIP}")
sys.exit(0 if FAIL == 0 else 1)
