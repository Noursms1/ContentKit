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
    comm = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    events = 0
    with open(media, "wb") as fm, open(words, "w", encoding="utf-8") as fw:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                fm.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                events += 1
                fw.write(json.dumps({
                    "t": chunk["offset"] / 1e7,        # بداية الكلمة بالثواني
                    "d": chunk["duration"] / 1e7,      # طولها
                    "w": chunk["text"],
                }, ensure_ascii=False) + "\n")
    if meta:
        Path(meta).write_text(json.dumps({
            "source": SOURCE,
            "engine": "edge-tts",
            "boundary": "WordBoundary",
            "voice": voice,
            "rate": rate,
            "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "mp3_sha256": sha256_file(media),
            "events": events,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    if len(sys.argv) not in (6, 7):
        sys.exit("الاستخدام: tts_words.py TEXT VOICE RATE MEDIA WORDS [META]")
    text, voice, rate, media, words = sys.argv[1:6]
    meta = sys.argv[6] if len(sys.argv) == 7 else None
    asyncio.run(run(text, voice, rate, media, words, meta))


if __name__ == "__main__":
    main()
