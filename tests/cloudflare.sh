#!/usr/bin/env bash
# مزوّد Cloudflare Workers AI: القائمة البيضاء، شكل الطلب لكل نموذج، والربط بـmake.py.
# التوليد الحقيقي بيشتغل بس لو CLOUDFLARE_API_TOKEN وCLOUDFLARE_ACCOUNT_ID موجودين.
set -u
ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
cd "$ROOT" || exit 1
if [ -n "${CLOUDFLARE_API_TOKEN:-}" ] && [ -n "${CLOUDFLARE_ACCOUNT_ID:-}" ]; then
  python3 tests/cloudflare.py --live
else
  python3 tests/cloudflare.py
fi
