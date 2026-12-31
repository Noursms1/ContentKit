#!/usr/bin/env bash
# أدوات الصور على المعالج: قوالب، negative، دفعات، فصل خلفية، SVG، تكبير.
# اللي محتاج مكتبة مش متثبتة بيتخطى (SKIP) بدل ما يفشل، عشان CI يعدي من غير موديلات.
set -u
ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
cd "$ROOT" || exit 1
python3 tests/cpu_tools.py
