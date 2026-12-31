#!/usr/bin/env python3
"""مزوّد Cloudflare Workers AI: صور من غير كارت، ومن غير GPU عندنا.

نموذجان بس، والاتنين Apache-2.0 يعني الاستخدام التجاري مسموح:

  flux-2-klein-4b   بياخد multipart/form-data، وبيقبل width/height
  flux-1-schnell    بياخد JSON، وبيرفض width/height (بيرجع 1024×1024)

اللي مش في MODELS بيترفض قبل أي اتصال بالشبكة. klein-9b وflux-2-dev
ترخيصهم غير تجاري، فمفيش طريقة لاختيارهم من هنا: مفيش فلاج، ومتغير
البيئة نفسه بيعدي على نفس القائمة.

المفتاح من البيئة، مش من ملف، ومش بيتطبع ولا بيطلع في رسالة خطأ:
  CLOUDFLARE_API_TOKEN    توكن بصلاحية Workers AI
  CLOUDFLARE_ACCOUNT_ID   رقم حساب Cloudflare

من سطر الأوامر:
  python3 tools/cloudflare_ai.py "a red apple on a wooden table" /tmp/apple.jpg
  python3 tools/cloudflare_ai.py --models
"""
import argparse
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid

API = "https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/@cf/black-forest-labs/{model}"

# القائمة البيضاء: دي بس اللي بيتاح توليد بيها.
MODELS = {
    "flux-2-klein-4b": {"shape": "multipart", "steps": 4, "sized": True,
                        "licence": "Apache-2.0"},
    "flux-1-schnell": {"shape": "json", "steps": 4, "sized": False,
                       "licence": "Apache-2.0"},
}
DEFAULT_MODEL = "flux-2-klein-4b"
ENV_MODEL = "CONTENTKIT_CF_MODEL"
ENV_TOKEN = "CLOUDFLARE_API_TOKEN"
ENV_ACCOUNT = "CLOUDFLARE_ACCOUNT_ID"


class CloudflareError(Exception):
    """خطأ المزوّد، برسالة عربية واضحة من غير أي سر جوّاها."""


def models():
    """أسماء النماذج المسموحة، مرتبة."""
    return sorted(MODELS)


def model_of(name=None):
    """النموذج المطلوب بعد ما نتأكد إنه في القائمة البيضاء."""
    want = (name or os.environ.get(ENV_MODEL) or DEFAULT_MODEL).strip()
    if want.startswith("@cf/"):
        want = want.rsplit("/", 1)[-1]
    if want not in MODELS:
        raise CloudflareError(
            f'نموذج "{want}" مش مسموح في المزوّد ده. المسموح: {", ".join(models())} '
            "(الاتنين Apache-2.0. الباقي ترخيصه غير تجاري فمش متاح من هنا)")
    return want


def _redact(text):
    """أي سر يتشال من نص الخطأ قبل ما يتطبع أو يتسجل."""
    out = str(text)
    for key in (ENV_TOKEN, "CLOUDFLARE_API_KEY"):
        val = os.environ.get(key, "")
        if val and len(val) > 6:
            out = out.replace(val, "***")
    return out


def _round8(n):
    """المقاس لازم يكون من مضاعفات ٨."""
    return max(8, int(round(int(n) / 8.0)) * 8)


def _multipart(fields):
    """جسم multipart/form-data بحقول نصية بس، من غير مكتبات زيادة."""
    boundary = "----contentkit" + uuid.uuid4().hex
    body = bytearray()
    for name, value in fields.items():
        body += f"--{boundary}\r\n".encode("utf-8")
        body += f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode("utf-8")
        body += f"{value}\r\n".encode("utf-8")
    body += f"--{boundary}--\r\n".encode("utf-8")
    return bytes(body), f"multipart/form-data; boundary={boundary}"


def request_for(model, prompt, width, height, steps):
    """شكل الطلب حسب النموذج. هنا الفرق بين الاتنين بيتخفي عن اللي بينادي.

    flux-1-schnell بيرفض width/height خالص (خطأ 5006 لو اتبعتوا)،
    وflux-2-klein-4b بيرفض JSON وبيطلب multipart.
    """
    spec = MODELS[model]
    fields = {"prompt": prompt, "steps": int(steps)}
    if spec["sized"]:
        fields["width"] = _round8(width)
        fields["height"] = _round8(height)
    if spec["shape"] == "json":
        body = json.dumps(fields, ensure_ascii=False).encode("utf-8")
        ctype = "application/json"
    else:
        body, ctype = _multipart(fields)
    return body, {"Content-Type": ctype, "User-Agent": "ContentKit/1.0"}


def _post(url, body, headers, timeout):
    """الاتصال الوحيد بالشبكة. الاختبارات بتستبدله، فمفيش شبكة في اختبار الوحدة."""
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        detail = e.read()[:300].decode("utf-8", "replace")
        raise CloudflareError(f"HTTP {e.code}: {_redact(detail)}")
    except Exception as e:                      # شبكة، مهلة، DNS
        raise CloudflareError(f"{type(e).__name__}: {_redact(e)}")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except ValueError:
        raise CloudflareError(f"رد مش JSON ({len(raw)} بايت)")
    return payload


def _looks_like_image(data):
    return (data[:3] == b"\xff\xd8\xff"                          # JPEG
            or data[:8] == b"\x89PNG\r\n\x1a\n"                  # PNG
            or (data[:4] == b"RIFF" and data[8:12] == b"WEBP"))  # WebP


def generate(prompt, model=None, width=576, height=1024, steps=None, timeout=120,
             account_id=None):
    """صورة من Cloudflare Workers AI. بيرجع bytes، أو بيرمي CloudflareError."""
    name = model_of(model)
    spec = MODELS[name]
    prompt = (prompt or "").strip()
    if not prompt:
        raise CloudflareError("وصف فاضي: مفيش حاجة تتولّد")
    token = os.environ.get(ENV_TOKEN, "").strip()
    if not token:
        raise CloudflareError(f"مزوّد cloudflare محتاج {ENV_TOKEN} "
                              "(توكن Workers AI من الـvault أو من لوحة Cloudflare)")
    acct = (account_id or os.environ.get(ENV_ACCOUNT, "")).strip()
    if not acct:
        raise CloudflareError(f"مزوّد cloudflare محتاج {ENV_ACCOUNT} (رقم الحساب)")
    body, headers = request_for(name, prompt, width, height,
                                spec["steps"] if steps is None else steps)
    headers["Authorization"] = "Bearer " + token
    payload = _post(API.format(acct=acct, model=name), body, headers, timeout)
    if not payload.get("success"):
        errs = payload.get("errors") or []
        raise CloudflareError("Workers AI: " + _redact(json.dumps(errs, ensure_ascii=False))[:300])
    image = (payload.get("result") or {}).get("image")
    if not isinstance(image, str) or len(image) < 100:
        raise CloudflareError("رد من غير صورة")
    try:
        data = base64.b64decode(image)
    except (ValueError, TypeError):
        raise CloudflareError("صورة base64 غير صالحة")
    if not _looks_like_image(data):
        raise CloudflareError(f"اللي رجع مش صورة ({len(data)} بايت)")
    return data


def main(argv=None):
    ap = argparse.ArgumentParser(description="توليد صورة من Cloudflare Workers AI")
    ap.add_argument("prompt", nargs="?", help="وصف الصورة")
    ap.add_argument("out", nargs="?", help="مسار الصورة الناتجة")
    ap.add_argument("--model", default=None,
                    help=f"النموذج (افتراضي {DEFAULT_MODEL}). المسموح: {', '.join(models())}")
    ap.add_argument("--size", default="576x1024", help="العرض×الارتفاع (افتراضي 576x1024)")
    ap.add_argument("--steps", type=int, default=None, help="خطوات التوليد")
    ap.add_argument("--timeout", type=float, default=120, help="أقصى انتظار بالثواني")
    ap.add_argument("--models", action="store_true", help="اعرض النماذج المسموحة وترخيصها")
    a = ap.parse_args(argv)
    if a.models:
        for name in models():
            spec = MODELS[name]
            print(f"{name:18s} {spec['licence']:10s} {spec['shape']:9s} "
                  f"{'بيقبل المقاس' if spec['sized'] else 'مقاس ثابت 1024×1024'}")
        return 0
    if not a.prompt or not a.out:
        ap.error("محتاج وصف ومسار للصورة، أو --models")
    try:
        w, h = (int(x) for x in a.size.lower().split("x"))
    except ValueError:
        ap.error("--size لازم يكون زي 576x1024")
    t0 = time.time()
    try:
        data = generate(a.prompt, model=a.model, width=w, height=h,
                        steps=a.steps, timeout=a.timeout)
    except CloudflareError as e:
        print(f"فشل: {e}", file=sys.stderr)
        return 1
    with open(a.out, "wb") as f:
        f.write(data)
    print(f"صورة {len(data)} بايت في {time.time() - t0:.1f}ث -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
