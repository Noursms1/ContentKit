#!/usr/bin/env python3
"""توليد صوت + توقيت كل كلمة من edge-tts (WordBoundary).

بيتنادى من make.py بالـvenv بتاع المستودع، عشان CLI بتاع edge-tts مابيطلعش
توقيت كلمة بكلمة، الـPython API هو اللي بيطلعها.

  python tts_words.py TEXT VOICE RATE MEDIA.mp3 WORDS.jsonl [META.json]

ملف الميتا بيحمل بصمة الصوت (sha256) والنص اللي اتولد منه، عشان التوقيتات
ما تنفعش مع صوت تاني ولا مع نص تاني: ده اللي بيمنع إن فشل الشبكة يتحول
لتوقيتات مخترعة.
"""
import asyncio
import hashlib
import os
import json
import sys
import time
from pathlib import Path

import edge_tts

SOURCE = "edge-tts:WordBoundary"


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


async def run(text, voice, rate, media, words, meta=None):
    """توليد ذرّي: بنكتب في ملفات .part وبعدين بنسمّيها مرة واحدة.

    المانيفست (complete: true + الهاش + عدد الأحداث) بيتكتب قبل إعادة التسمية
    بهدف إن المنتج المقطوع ما يعدّيش على إنه كامل: مستهلك الملفات بيفحص
    المانيفست والهاش، مش وجود الملف.
    """
    media, words = Path(media), Path(words)
    meta = Path(meta) if meta else None
    tmp_media = media.with_name(media.name + ".part")
    tmp_words = words.with_name(words.name + ".part")
    tmp_meta = meta.with_name(meta.name + ".part") if meta else None
    for p in (tmp_media, tmp_words, tmp_meta):
        if p:
            p.unlink(missing_ok=True)
    comm = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    events = 0
    audio_bytes = 0
    try:
        with open(tmp_media, "wb") as fm, open(tmp_words, "w", encoding="utf-8") as fw:
            async for chunk in comm.stream():
                if chunk["type"] == "audio":
                    audio_bytes += len(chunk["data"])
                    fm.write(chunk["data"])
                elif chunk["type"] == "WordBoundary":
                    events += 1
                    fw.write(json.dumps({
                        "t": chunk["offset"] / 1e7,        # بداية الكلمة بالثواني
                        "d": chunk["duration"] / 1e7,      # طولها
                        "w": chunk["text"],
                    }, ensure_ascii=False) + "\n")
        if audio_bytes <= 0 or events <= 0:
            raise RuntimeError(
                f"المنتج ناقص: صوت {audio_bytes} بايت · أحداث {events} — مش هنقبله")
        if tmp_meta:
            tmp_meta.write_text(json.dumps({
                "source": SOURCE,
                "engine": "edge-tts",
                "boundary": "WordBoundary",
                "voice": voice,
                "rate": rate,
                "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                "mp3_sha256": sha256_file(tmp_media),
                "events": events,
                "complete": True,
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        # الترتيب مهم: المانيفست بيتكتب قبل ما الملفات تبان، والاسم النهائي
        # بيتحط مرة واحدة (os.replace ذرّي على نفس الجهاز).
        if tmp_meta:
            os.replace(tmp_meta, meta)
        os.replace(tmp_media, media)
        os.replace(tmp_words, words)
    except BaseException:
        for p in (tmp_media, tmp_words, tmp_meta):
            if p:
                p.unlink(missing_ok=True)
        raise


def main():
    if len(sys.argv) not in (6, 7):
        sys.exit("الاستخدام: tts_words.py TEXT VOICE RATE MEDIA WORDS [META]")
    text, voice, rate, media, words = sys.argv[1:6]
    meta = sys.argv[6] if len(sys.argv) == 7 else None
    asyncio.run(run(text, voice, rate, media, words, meta))


if __name__ == "__main__":
    main()
