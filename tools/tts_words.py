#!/usr/bin/env python3
"""توليد صوت + توقيت كل كلمة من edge-tts (WordBoundary).

بيتنادى من make.py بالـvenv بتاع المستودع، عشان CLI بتاع edge-tts مابيطلعش
توقيت كلمة بكلمة، الـPython API هو اللي بيطلعها.

  python tts_words.py TEXT VOICE RATE MEDIA.mp3 WORDS.jsonl
"""
import asyncio
import json
import sys

import edge_tts


async def run(text, voice, rate, media, words):
    comm = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    with open(media, "wb") as fm, open(words, "w", encoding="utf-8") as fw:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                fm.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                fw.write(json.dumps({
                    "t": chunk["offset"] / 1e7,        # بداية الكلمة بالثواني
                    "d": chunk["duration"] / 1e7,      # طولها
                    "w": chunk["text"],
                }, ensure_ascii=False) + "\n")


def main():
    if len(sys.argv) != 6:
        sys.exit("الاستخدام: tts_words.py TEXT VOICE RATE MEDIA WORDS")
    text, voice, rate, media, words = sys.argv[1:]
    asyncio.run(run(text, voice, rate, media, words))


if __name__ == "__main__":
    main()
