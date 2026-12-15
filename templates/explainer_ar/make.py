#!/usr/bin/env python3
"""قالب فيديو شرح عربي متحرك: سكريبت JSON (+ صور اختيارية) -> فيديو 1080x1920
بترجمة عربية محروقة وتعليق صوتي.

  ./run.sh script.json out.mp4                       # صمت بطول مقدّر
  ./run.sh script.json out.mp4 --tts                 # تعليق صوتي مصري من النص
  ./run.sh script.json out.mp4 --audio-dir my_voice/ # تسجيلك انت
  ./run.sh script.json out.mp4 --tts --total 60
  ./run.sh script.json out.mp4 --tts --source film.mp4

المشهد ممكن يكون نص بس، أو نص + صورة: الصورة بتتحرك (زوم وتحريك) مش ثابتة.
الصوت: --tts بيولّد التعليق من النص (edge-tts، شوف tools/tts_setup.sh)،
و--audio-dir بياخد تسجيلك، ومن غيرهم بيطلع صمت بطول مقدّر.

مدة الفيديو: بطول التعليق افتراضيًا، أو --total، أو --source. بنطوّل بس.
"""
import argparse, json, shutil, subprocess, sys, tempfile, time
from pathlib import Path

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
W, H = 1080, 1920
HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
DEFAULT_VOICE = "ar-EG-ShakirNeural"


def sh(cmd, **kw):
    return subprocess.run([str(c) for c in cmd], check=True, **kw)


def dur(p):
    return float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(p)]
    ).decode().strip())


def trim_silence(src, dst, lead=0.08, tail=0.12):
    """قص الصمت من أول وآخر المقطع الصوتي."""
    sh(["ffmpeg", "-y", "-v", "error", "-i", src, "-af",
        f"silenceremove=start_periods=1:start_threshold=-40dB:start_silence={lead},"
        f"areverse,silenceremove=start_periods=1:start_threshold=-40dB:start_silence={tail},areverse",
        "-ar", "48000", "-ac", "1", dst])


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


def synth(text, out_wav, voice, rate):
    """نص -> ملف WAV بتعليق صوتي (edge-tts ثم ffmpeg)."""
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


def scene_video(path, idx, total, secs, image=None, motion=0):
    """مشهد متحرك: خلفية متدرجة، شريط بيكبر، رقم المشهد بيدخل من الشمال،
    عدّاد بيظهر، سهم بيتحرك يمين->شمال، وشريط تقدم بيتملي."""
    font = FONT if Path(FONT).exists() else ""
    ax0, ax1 = W - 140, 140          # السهم: من 940 لـ140
    f = _grow(0, 16, "0xF0B43C", min(0.8, secs), hold=True)
    if font:
        # رقم المشهد: بيزحف من بره الشمال لحد النص
        f.append(f"drawtext=fontfile={font}:text='{idx:02d}':fontsize=260:fontcolor=white:"
                 f"x='if(lt(t,0.7),-tw+(w/2+tw)*t/0.7,(w-tw)/2)':y=(h-text_h)/2-120:"
                 f"alpha='min(1,t/0.45)'")
        # العدّاد: بيظهر بعد 0.6 ثانية
        f.append(f"drawtext=fontfile={font}:text='{idx:02d} / {total:02d}':fontsize=54:"
                 f"fontcolor=0xF0B43C:x=(w-text_w)/2:y=(h-text_h)/2+120:"
                 f"alpha='if(lt(t,0.6),0,min(1,(t-0.6)/0.4))'")
        # السهم: بيتحرك يمين->شمال في 1.4 ثانية
        f.append(f"drawtext=fontfile={font}:text='\u2190':fontsize=150:fontcolor=0xF0B43C:"
                 f"x='{ax0}-({ax0 - ax1})*min(1,t/1.4)':y=h*0.66:alpha='min(1,t/0.4)'")
    # خط تحت السهم بيتحرك معاه (نفس المعادلة، خطوة خطوة)
    anim = min(1.4, secs)
    steps = 16
    for k in range(steps):
        x = int(ax0 - (ax0 - ax1) * (k + 1) / steps)
        t0, t1 = anim * k / steps, anim * (k + 1) / steps
        f.append(f"drawbox=x={x}:y={int(H * 0.66) + 170}:w=200:h=8:"
                 f"color=0xFFFFFF@0.8:t=fill:enable='between(t,{t0:.3f},{t1:.3f})'")
    f.append(f"drawbox=x={ax1}:y={int(H * 0.66) + 170}:w=200:h=8:"
             f"color=0xFFFFFF@0.8:t=fill:enable='gte(t,{anim:.3f})'")
    # شريط التقدم: بيتملي على طول المشهد
    f += _grow(H - 10, 10, "0x4ECDC4", max(secs, 0.1), steps=40)
    if image:
        # صورة متحركة: زوم داخل/خارج أو تحريك يمين/شمال (مش صورة ثابتة)
        frames = max(2, int(round(secs * 25)))
        m = motion % 4
        cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
        if m == 0:
            z, x, y = "min(zoom+0.0010,1.20)", cx, cy
        elif m == 1:
            z, x, y = "if(eq(on,1),1.20,max(zoom-0.0010,1.0))", cx, cy
        elif m == 2:
            z, x, y = "1.16", f"(iw-iw/zoom)*on/{frames}", cy
        else:
            z, x, y = "1.16", f"(iw-iw/zoom)*(1-on/{frames})", cy
        pre = (f"scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,"
               f"crop={W * 2}:{H * 2},"
               f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={W}x{H}:fps=25")
        sh(["ffmpeg", "-y", "-v", "error", "-i", str(image),
            "-vf", pre + "," + ",".join(f), "-t", f"{secs:.3f}", "-r", "25",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", path])
        return path
    sh(["ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-i",
        f"gradients=s={W}x{H}:c0=0x0A1C2C:c1=0x185C70:d={secs:.3f}:speed=0",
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


def ass_time(x):
    h = int(x // 3600); m = int(x % 3600 // 60); s = x % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("script")
    ap.add_argument("output")
    ap.add_argument("--audio-dir", default=None,
                    help="مجلد فيه s01.wav, s02.wav ... بترتيب المشاهد (اختياري)")
    ap.add_argument("--tts", action="store_true",
                    help="ولّد التعليق من نص السكريبت (محتاج bash tools/tts_setup.sh مرة)")
    ap.add_argument("--voice", default=DEFAULT_VOICE, help="صوت التعليق (افتراضي مصري)")
    ap.add_argument("--rate", default="+8%", help="سرعة التعليق")
    ap.add_argument("--silent", action="store_true", help="صمت بطول مقدّر (افتراضي)")
    ap.add_argument("--gap", type=float, default=0.35)
    ap.add_argument("--total", type=float, default=None,
                    help="مدة الفيديو بالثواني. لو أطول من التعليق بنضيف وقفات، مفيش قص")
    ap.add_argument("--source", default=None,
                    help="فيديو مرجعي: نستخدم طوله كمدة. بنطوّل بس، مفيش قص")
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args()

    global SCRIPT_DIR
    SCRIPT_DIR = Path(a.script).resolve().parent
    data = json.loads(Path(a.script).read_text(encoding="utf-8"))
    scenes = data["scenes"]
    if not scenes:
        sys.exit("السكريبت فاضي")

    out = Path(a.output).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="explainer_"))
    try:
        print(f"1/4 صوت {len(scenes)} مشهد")
        wavs, aud = [], []
        for i, sc in enumerate(scenes, 1):
            w = work / f"s{i:02d}.wav"
            if a.audio_dir:
                src = Path(a.audio_dir) / f"s{i:02d}.wav"
                if not src.exists():
                    sys.exit(f"مفيش ملف صوت للمشهد {i}: {src}")
                trim_silence(src, w)
            elif a.tts:
                raw = work / f"s{i:02d}.raw.wav"
                synth(sc["text"], raw, a.voice, a.rate)
                trim_silence(raw, w)
            else:
                secs = max(1.5, len(sc["text"].split()) / 2.6 + 0.6)
                sh(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                    f"anullsrc=r=48000:cl=mono:d={secs:.2f}", w])
            wavs.append(w)
            aud.append(dur(w))

        natural = sum(aud) + a.gap * (len(aud) - 1)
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
        scene_dur = [aud[i] + holds[i] for i in range(len(aud))]
        starts = []
        t = 0.0
        for i, d in enumerate(scene_dur):
            starts.append(t)
            t += d + (a.gap if i < len(scene_dur) - 1 else 0)
        total_len = t

        print(f"2/4 مشاهد متحركة ({len(scenes)})")
        segs = [scene_video(work / f"seg{i:02d}.mp4", i, len(scenes), scene_dur[i - 1],
                            image=scene_image(scenes[i - 1]), motion=i - 1)
                for i in range(1, len(scenes) + 1)]
        gap_seg = work / "gap.mp4"
        sh(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
            f"color=c=0x0A1C2C:s={W}x{H}:d={a.gap}", "-r", "25", "-c:v", "libx264",
            "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", gap_seg])
        timeline = []
        for i, seg in enumerate(segs):
            timeline.append(seg)
            if i < len(segs) - 1:
                timeline.append(gap_seg)
        lst = work / "list.txt"
        lst.write_text("".join(f"file '{s}'\n" for s in timeline), encoding="utf-8")
        video = work / "video.mp4"
        # إعادة ترميز في الدمج: المقاطع مش متطابقة الباراميتر بالكامل فـ-c copy بيفشل
        sh(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-r", "25", video])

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

        ass = [
            "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}",
            "WrapStyle: 0", "ScaledBorderAndShadow: yes", "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
            "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
            "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
            "Style: Default,Noto Naskh Arabic,84,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,"
            "0,0,0,0,100,100,0,0,1,4,0,2,80,80,230,1",
            "", "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        ]
        for i, sc in enumerate(scenes):
            # الترجمة تفضل لحد آخر المشهد (بما فيه الوقفة) عشان الشاشة ما تفضلش فاضية
            ass.append(f"Dialogue: 0,{ass_time(starts[i])},"
                       f"{ass_time(starts[i] + scene_dur[i])},Default,,0,0,0,,{sc['text']}")
        (work / "subs.ass").write_text("\n".join(ass), encoding="utf-8")

        print("4/4 تصدير")
        sh(["ffmpeg", "-y", "-v", "error", "-i", video, "-i", voice,
            "-vf", "subtitles=subs.ass",
            "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
            "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-shortest",
            "-movflags", "+faststart", out], cwd=work)
        print(f"خلص: {out}  ({out.stat().st_size/1e6:.2f} MB, {dur(out):.1f}s)")
    finally:
        if not a.keep:
            shutil.rmtree(work, ignore_errors=True)
        else:
            print(f"ملفات الشغل: {work}")


if __name__ == "__main__":
    main()
