#!/usr/bin/env python3
"""
100% Free GitHub Cloud YouTube Video Factory v3.0 (Viral White-Frame Clip Template + 16:9 Long)
===============================================================================================
Replicates the exact viral white-frame Shorts layout:
  - Pure white 9:16 canvas (1080x1920)
  - Bold black centered headline directly above the 16:9 frame
  - Tack-sharp edge-to-edge 16:9 HD video centered in the middle (fast 3.2s cuts)
  - Crisp yellow captions with black outline at the bottom of the 16:9 frame
  - Sleek black channel bar directly underneath with vibrant brand badge + channel tag
And keeps full-bleed 16:9 cinema mode for --mode long!
"""

from __future__ import annotations
import argparse
import asyncio
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import textwrap
from typing import Any, Dict, List, Optional, Tuple

import requests

try:
    import edge_tts
    HAS_EDGE_TTS = True
except ImportError:
    HAS_EDGE_TTS = False

try:
    from PIL import Image, ImageDraw, ImageFont
    HAS_PILLOW = True
except ImportError:
    HAS_PILLOW = False

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MUSIC_DIR = os.path.join(BASE_DIR, "music")
AUDIO_EXTS = (".mp3", ".wav", ".m4a", ".ogg", ".aac")

DEFAULT_NICHE = os.environ.get("VIDEO_NICHE", "GTA 6 Secrets and Open World Facts")
DEFAULT_VOICE = os.environ.get("TTS_VOICE", "en-US-ChristopherNeural")
VOICE_RATE = os.environ.get("TTS_RATE", "+12%")
MUSIC_VOLUME = float(os.environ.get("MUSIC_VOLUME", "0.22"))
BRAND_BADGE = os.environ.get("BRAND_BADGE", "CLIPS")
CHANNEL_BAR_TEXT = os.environ.get("CHANNEL_BAR_TEXT", "SUBSCRIBE FOR DAILY CLIPS")


def pick_random_music() -> Optional[str]:
    if not os.path.isdir(MUSIC_DIR):
        return None
    files = [
        os.path.join(MUSIC_DIR, f)
        for f in os.listdir(MUSIC_DIR)
        if f.lower().endswith(AUDIO_EXTS) and os.path.isfile(os.path.join(MUSIC_DIR, f))
    ]
    return random.choice(files) if files else None


def generate_script_and_metadata(niche: str, mode: str) -> Dict[str, Any]:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    is_short = (mode == "short")
    word_target = "90 to 115 words (about 36 seconds)" if is_short else "550 to 750 words (about 4 minutes)"

    if api_key:
        prompt = (
            f"You are a viral YouTube scriptwriter for the niche: '{niche}'. "
            f"Write ONE original, punchy, high-retention {'YouTube Short' if is_short else 'long-form YouTube video'} "
            f"of {word_target}. Start with a killer 3-second curiosity hook. "
            "Return ONLY valid JSON with keys: "
            '"title" (clickable headline under 58 chars — displayed cleanly above the video), '
            '"hook" (short 5-word hook), '
            '"script" (plain spoken narration text only, no stage directions, no emojis, no markdown), '
            '"keywords" (list of 8 vivid 2-word Pixabay stock video search terms), '
            '"tags" (list of 6 YouTube tags).'
        )
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
        try:
            resp = requests.post(
                url,
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"responseMimeType": "application/json"},
                },
                timeout=45,
            )
            if resp.status_code == 200:
                text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                parsed = json.loads(text)
                if parsed.get("script") and parsed.get("title"):
                    print(f"[AI-SCRIPT] Generated original {mode} script via Gemini: {parsed['title']}")
                    return parsed
        except Exception as exc:
            print(f"[AI-SCRIPT WARN] Gemini API fallback triggered: {exc}")

    if is_short:
        return {
            "title": f"Hidden Details You Missed in {niche[:28]}",
            "hook": "99% OF PLAYERS MISSED THIS",
            "script": (
                f"Stop scrolling, because almost nobody caught this insane detail in {niche}. "
                "When you look closely at modern open-world engines, every street corner is running a live simulation. "
                "Background characters follow full schedules, weather shifts in real time, and tiny decisions trigger massive chain reactions minutes later. "
                "That hidden depth is what turns a good game into a generational classic. "
                "Subscribe for daily breakdowns and comment which detail surprised you most."
            ),
            "keywords": ["miami beach", "neon city", "sports car", "night street", "ocean sunset", "gaming setup", "city skyline", "highway night"],
            "tags": ["Shorts", "Gaming", "GTA6", "Facts", "Viral", "YouTubeShorts"],
        }
    return {
        "title": f"Inside the Hidden Systems of {niche[:38]}",
        "hook": "THE SECRET ENGINE BEHIND IT ALL",
        "script": (
            f"Welcome back. Today we are going deep inside the hidden mechanics behind {niche}. "
            "Most viewers only see the surface, but the real magic happens behind the scenes. "
            "First, let us look at world scale and immersion. Top studios spend years crafting living environments that react to every single move you make. "
            "Instead of static scripts, dynamic systems adapt lighting, physics, and character behavior in real time. "
            "Second, pacing and storytelling keep viewers locked in from the first three seconds all the way to the finale. "
            "Subscribe so you never miss the next deep dive, and tell us in the comments what topic we should break down next."
        ),
        "keywords": ["miami skyline", "neon city", "sports car", "night highway", "ocean sunset", "futuristic city", "gaming monitor", "palm trees"],
        "tags": ["DeepDive", "Explained", "Documentary", "Gaming", "Facts", "YouTube"],
    }


def get_media_duration(path: str) -> float:
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", path],
        capture_output=True, text=True, timeout=15,
    )
    try:
        return max(3.0, float(proc.stdout.strip()))
    except ValueError:
        return 30.0


def _sec_to_ass_time(sec: float) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _srt_ts_to_sec(ts: str) -> float:
    ts = ts.replace(",", ".").strip()
    parts = ts.split(":")
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    if len(parts) == 2:
        return int(parts[0]) * 60 + float(parts[1])
    return 0.0


def convert_srt_to_template_ass(srt_path: str, out_ass_path: str, mode: str) -> Optional[str]:
    """Builds crisp yellow captions with black outline positioned cleanly inside the bottom of the 16:9 frame."""
    if not os.path.exists(srt_path):
        return None
    raw = open(srt_path, "r", encoding="utf-8", errors="ignore").read()
    time_re = re.compile(r"(\d{1,2}:\d{2}:\d{2}[,\.]\d{3})\s*-->\s*(\d{1,2}:\d{2}:\d{2}[,\.]\d{3})")

    bursts: List[Tuple[float, float, str]] = []
    for block in re.split(r"\r?\n\r?\n", raw.strip()):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        m = None
        text_parts: List[str] = []
        for ln in lines:
            if m is None:
                m = time_re.search(ln)
            else:
                cleaned = re.sub(r"<[^>]+>", "", ln).strip()
                if cleaned:
                    text_parts.append(cleaned)
        if not m or not text_parts:
            continue
        t0 = _srt_ts_to_sec(m.group(1))
        t1 = _srt_ts_to_sec(m.group(2))
        words = " ".join(text_parts).split()
        if not words or t1 <= t0:
            continue

        chunk_size = 4 if mode == "short" else 6
        chunks = [words[i:i + chunk_size] for i in range(0, len(words), chunk_size)]
        step = max(0.25, (t1 - t0) / max(1, len(chunks)))
        for idx, ch in enumerate(chunks):
            c0 = t0 + idx * step
            c1 = min(t1, c0 + step)
            phrase = " ".join(ch).replace("{", "").replace("}", "")
            bursts.append((c0, c1, phrase))

    if not bursts:
        return None

    # In White-Frame Short template (1080x1920), 16:9 video sits at y=600..1208 -> MarginV=735 places captions cleanly inside bottom of video!
    play_x, play_y = (1080, 1920) if mode == "short" else (1920, 1080)
    font_size = 54 if mode == "short" else 62
    margin_v = 735 if mode == "short" else 95

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {play_x}
PlayResY: {play_y}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: RefYellow,DejaVu Sans,{font_size},&H0026E0FF,&H00FFFFFF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,4,2,2,60,60,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines_out = [header.strip()]
    for s0, s1, phrase in bursts:
        lines_out.append(f"Dialogue: 0,{_sec_to_ass_time(s0)},{_sec_to_ass_time(s1)},RefYellow,,0,0,0,,{phrase}")

    with open(out_ass_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines_out) + "\n")
    print(f"[CAPTIONS] Built {len(bursts)} reference-style yellow .ASS caption lines.")
    return out_ass_path


async def _run_edge_tts(text: str, voice: str, rate: str, out_mp3: str, out_srt: str) -> None:
    communicate = edge_tts.Communicate(text, voice, rate=rate)
    submaker = edge_tts.SubMaker()
    with open(out_mp3, "wb") as audio_file:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_file.write(chunk["data"])
            elif chunk["type"] in ("WordBoundary", "SentenceBoundary"):
                submaker.feed(chunk)
    with open(out_srt, "w", encoding="utf-8") as sub_file:
        sub_file.write(submaker.get_srt() if hasattr(submaker, "get_srt") else "")


def synthesize_voice_and_ass(script_text: str, mode: str, tmp_dir: str) -> Tuple[str, Optional[str], float]:
    out_mp3 = os.path.join(tmp_dir, "voice.mp3")
    out_srt = os.path.join(tmp_dir, "voice.srt")
    out_ass = os.path.join(tmp_dir, "captions.ass")

    if not HAS_EDGE_TTS:
        raise RuntimeError("edge-tts is not installed. Run: pip install edge-tts")

    print(f"[TTS] Generating punchy neural narration ({DEFAULT_VOICE}, rate {VOICE_RATE})...")
    asyncio.run(_run_edge_tts(script_text, DEFAULT_VOICE, VOICE_RATE, out_mp3, out_srt))
    dur = get_media_duration(out_mp3)
    ass_path = convert_srt_to_template_ass(out_srt, out_ass, mode)
    print(f"[TTS] Narration ready: {dur:.1f}s.")
    return out_mp3, ass_path, dur


def _find_font_path() -> Optional[str]:
    for fp in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/system/fonts/Roboto-Bold.ttf",
    ):
        if os.path.exists(fp):
            return fp
    return None


def _pil_font(size: int):
    fp = _find_font_path()
    if fp:
        try:
            return ImageFont.truetype(fp, size)
        except Exception:
            pass
    return ImageFont.load_default()


def create_white_frame_short_template(title: str, tmp_dir: str) -> str:
    """
    Custom White-Frame Shorts Template (1080x1920):
      - Pure #FFFFFF white canvas (NO Kick bar / NO bottom overlay)
      - Top-left: Channel name 'Bundleclips01'
      - Top-right: 'Like / Comment / Subscribe'
      - Centered bold black headline directly above the 16:9 video frame (y=600)
      - Edge-to-edge 16:9 HD video (1080x608) in the middle with yellow subtitles inside bottom
    """
    w, h = 1080, 1920
    img = Image.new("RGB", (w, h), (255, 255, 255))
    draw = ImageDraw.Draw(img)

    # Top-left: Channel Name ('Bundleclips01')
    channel_name = os.environ.get("CHANNEL_NAME", "Bundleclips01")
    ch_font = _pil_font(34)
    draw.rounded_rectangle([42, 130, 395, 198], radius=24, fill=(17, 17, 17))
    draw.text((218, 164), channel_name, fill=(255, 255, 255), font=ch_font, anchor="mm")

    # Top-right: 'Like / Comment / Subscribe'
    cta_text = os.environ.get("TOP_RIGHT_CTA", "Like / Comment / Subscribe")
    cta_font = _pil_font(27)
    draw.rounded_rectangle([585, 134, 1038, 194], radius=24, fill=(239, 68, 68))
    draw.text((811, 164), cta_text, fill=(255, 255, 255), font=cta_font, anchor="mm")

    # Bold black centered title directly above the 16:9 video frame (y=600)
    title_font = _pil_font(46)
    lines = textwrap.wrap(title.strip(), width=30)[:2]
    y_base = 505 if len(lines) == 1 else 468
    for i, ln in enumerate(lines):
        draw.text((w // 2, y_base + i * 58), ln, fill=(17, 17, 17), font=title_font, anchor="mm")

    out_png = os.path.join(tmp_dir, "white_frame_canvas.png")
    img.save(out_png, "PNG")
    print("[TEMPLATE] Built clean white-frame Shorts canvas (Bundleclips01 top-left + Like/Comment/Subscribe top-right, no Kick bar).")
    return out_png


def fetch_pixabay_clips(keywords: List[str], tmp_dir: str, target_clips: int = 10) -> List[str]:
    api_key = os.environ.get("PIXABAY_API_KEY", "").strip()
    if not api_key:
        return []

    downloaded: List[str] = []
    seen_ids = set()
    kw_pool = list(keywords) + ["miami beach", "sports car", "neon city", "ocean sunset"]

    for kw in kw_pool:
        if len(downloaded) >= target_clips:
            break
        try:
            resp = requests.get(
                "https://pixabay.com/api/videos/",
                params={"key": api_key, "q": kw, "per_page": 10, "safesearch": "true"},
                timeout=20,
            )
            if resp.status_code != 200:
                continue
            hits = resp.json().get("hits") or []
            random.shuffle(hits)
            grabbed = 0
            for hit in hits:
                if len(downloaded) >= target_clips or grabbed >= 2:
                    break
                hid = hit.get("id")
                if hid in seen_ids:
                    continue
                vids = hit.get("videos") or {}
                vurl = (
                    (vids.get("medium") or {}).get("url")
                    or (vids.get("large") or {}).get("url")
                    or (vids.get("small") or {}).get("url")
                )
                if not vurl:
                    continue
                dl_path = os.path.join(tmp_dir, f"pix_{len(downloaded)}.mp4")
                with requests.get(vurl, stream=True, timeout=60) as r:
                    r.raise_for_status()
                    with open(dl_path, "wb") as f:
                        for chunk in r.iter_content(chunk_size=65536):
                            if chunk:
                                f.write(chunk)
                if os.path.exists(dl_path) and os.path.getsize(dl_path) > 50000:
                    seen_ids.add(hid)
                    downloaded.append(dl_path)
                    grabbed += 1
                    print(f"[STOCK] Downloaded Pixabay HD clip #{len(downloaded)} ('{kw}').")
        except Exception as exc:
            print(f"[STOCK WARN] Pixabay skip for '{kw}': {exc}")

    return downloaded


def stitch_16x9_clips(clips: List[str], out_w: int, out_h: int, cut_len: float, total_dur: float, tmp_dir: str) -> str:
    """Stitches HD 16:9 clips cleanly edge-to-edge with crisp color grade and fast cuts."""
    num_cuts = max(1, int(total_dur / cut_len) + 1)
    normalized: List[str] = []

    for i in range(num_cuts):
        src = clips[i % len(clips)]
        seg_out = os.path.join(tmp_dir, f"seg_{i}.mp4")
        vf = (
            f"scale={out_w}:{out_h}:force_original_aspect_ratio=increase,"
            f"crop={out_w}:{out_h},eq=contrast=1.06:saturation=1.16,unsharp=5:5:0.5:5:5:0.0,fps=30"
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-stream_loop", "-1", "-i", src, "-t", f"{cut_len:.2f}",
                "-vf", vf, "-an", "-c:v", "libx264", "-preset", "ultrafast", "-threads", "2", "-pix_fmt", "yuv420p", seg_out,
            ],
            check=True, capture_output=True, timeout=90,
        )
        normalized.append(seg_out)

    concat_txt = os.path.join(tmp_dir, "concat.txt")
    with open(concat_txt, "w", encoding="utf-8") as f:
        for p in normalized:
            f.write(f"file '{p}'\n")

    stitched = os.path.join(tmp_dir, "stitched_16x9.mp4")
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_txt, "-t", f"{total_dur:.2f}", "-c", "copy", stitched],
        check=True, capture_output=True, timeout=60,
    )
    print(f"[EDIT] Stitched {len(normalized)} crisp {out_w}x{out_h} cuts ({cut_len}s each).")
    return stitched


def render_final_video(
    stitched_16x9: str,
    voice_mp3: str,
    ass_path: Optional[str],
    white_frame_png: Optional[str],
    music_path: Optional[str],
    mode: str,
    duration: float,
    out_mp4: str,
) -> str:
    """
    - Short mode: places 1080x608 video at (0, 600) on the 1080x1920 white template + yellow captions.
    - Long mode: full-bleed 1920x1080 cinema video + crisp yellow captions.
    """
    if mode == "short" and white_frame_png and os.path.exists(white_frame_png):
        cmd = ["ffmpeg", "-y", "-loop", "1", "-i", white_frame_png, "-i", stitched_16x9, "-i", voice_mp3]
        video_chain = "[0:v][1:v]overlay=0:600:shortest=1[vbase]"
        voice_idx = 2
        next_idx = 3
    else:
        cmd = ["ffmpeg", "-y", "-i", stitched_16x9, "-i", voice_mp3]
        video_chain = "[0:v]null[vbase]"
        voice_idx = 1
        next_idx = 2

    filters: List[str] = [video_chain]
    cur_v = "vbase"

    if ass_path and os.path.exists(ass_path):
        ass_esc = ass_path.replace("\\", "/").replace(":", "\\:")
        filters.append(f"[{cur_v}]ass='{ass_esc}'[vsub]")
        cur_v = "vsub"

    if music_path and os.path.exists(music_path):
        cmd.extend(["-stream_loop", "-1", "-i", music_path])
        fade_st = max(1.0, duration - 2.0)
        filters.append(
            f"[{next_idx}:a]volume={MUSIC_VOLUME:.2f},afade=t=in:st=0:d=0.6,afade=t=out:st={fade_st:.1f}:d=2.0[amusic];"
            f"[{voice_idx}:a][amusic]amix=inputs=2:duration=first,loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
        )
    else:
        filters.append(f"[{voice_idx}:a]loudnorm=I=-14:TP=-1.5:LRA=11[aout]")

    cmd.extend([
        "-t", f"{duration:.2f}",
        "-filter_complex", ";".join(filters),
        "-map", f"[{cur_v}]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "ultrafast", "-threads", "2", "-crf", "22",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-r", "30",
        out_mp4,
    ])
    print(f"[FFMPEG] Rendering final {mode.upper()} video ({duration:.1f}s)...")
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
    if proc.returncode != 0 or not os.path.exists(out_mp4):
        raise RuntimeError(f"FFmpeg final render failed: {proc.stderr[-500:]}")
    print(f"[FFMPEG] Rendered {out_mp4} ({os.path.getsize(out_mp4) // 1024} KB).")
    return out_mp4


def load_token_pool() -> List[Dict[str, str]]:
    raw = os.environ.get("YT_TOKEN_POOL_JSON", "").strip()
    if not raw:
        raise RuntimeError("Missing YT_TOKEN_POOL_JSON secret!")
    parsed = json.loads(raw)
    return [parsed] if isinstance(parsed, dict) else parsed


def upload_to_youtube(mp4_path: str, title: str, description: str, tags: List[str], mode: str, token_pool: List[Dict[str, str]]) -> str:
    boundary = "cloud_studio_youtube_upload_boundary"
    final_title = title.strip()[:88]
    if mode == "short" and "#Shorts" not in final_title:
        final_title = f"{final_title} #Shorts"

    metadata = {
        "snippet": {
            "title": final_title[:100],
            "description": description,
            "tags": tags[:10],
            "categoryId": os.environ.get("YT_CATEGORY_ID", "20"),
        },
        "status": {
            "privacyStatus": os.environ.get("YT_PRIVACY_STATUS", "public"),
            "selfDeclaredMadeForKids": False,
        },
    }
    with open(mp4_path, "rb") as f:
        video_bytes = f.read()

    body = (
        f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n"
        f"{json.dumps(metadata)}\r\n"
        f"--{boundary}\r\nContent-Type: video/mp4\r\n\r\n"
    ).encode("utf-8") + video_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

    last_err = ""
    for idx, cred in enumerate(token_pool):
        try:
            tok_resp = requests.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "client_id": cred["client_id"],
                    "client_secret": cred["client_secret"],
                    "refresh_token": cred["refresh_token"],
                    "grant_type": "refresh_token",
                },
                timeout=20,
            )
            if tok_resp.status_code != 200:
                last_err = f"Project #{idx+1} OAuth refresh failed: {tok_resp.text[:250]}"
                continue
            access_token = tok_resp.json()["access_token"]
            up_resp = requests.post(
                "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=multipart&part=snippet,status",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": f"multipart/related; boundary={boundary}",
                },
                data=body,
                timeout=240,
            )
            if up_resp.status_code in (200, 201):
                vid_id = up_resp.json().get("id", "unknown")
                url = f"https://youtube.com/shorts/{vid_id}" if mode == "short" else f"https://www.youtube.com/watch?v={vid_id}"
                print(f"[UPLOAD SUCCESS] Posted {mode.upper()} video! URL: {url}")
                return vid_id
            last_err = f"Project #{idx+1} HTTP {up_resp.status_code}: {up_resp.text[:300]}"
        except Exception as exc:
            last_err = f"Project #{idx+1} error: {exc}"
    raise RuntimeError(f"YouTube upload failed across all projects. Last error: {last_err}")


def run_factory(mode: str, niche: str) -> int:
    token_pool = load_token_pool()
    plan = generate_script_and_metadata(niche, mode)
    music_track = pick_random_music()

    with tempfile.TemporaryDirectory() as tmp:
        voice_mp3, ass_path, dur = synthesize_voice_and_ass(plan["script"], mode, tmp)
        if mode == "short":
            dur = min(dur, 58.0)

        target_clips = 10 if mode == "short" else 14
        stock_clips = fetch_pixabay_clips(plan.get("keywords") or [niche], tmp, target_clips=target_clips)
        if not stock_clips:
            # Generate a clean dark-neon motion fallback clip if PIXABAY_API_KEY is missing
            fb = os.path.join(tmp, "fallback_16x9.mp4")
            subprocess.run(
                ["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=#111827:s=1280x720:d=4", "-c:v", "libx264", "-preset", "ultrafast", fb],
                check=True, capture_output=True,
            )
            stock_clips = [fb]

        if mode == "short":
            white_frame = create_white_frame_short_template(plan["title"], tmp)
            stitched = stitch_16x9_clips(stock_clips, 1080, 608, 3.2, dur, tmp)
        else:
            white_frame = None
            stitched = stitch_16x9_clips(stock_clips, 1920, 1080, 6.0, dur, tmp)

        final_mp4 = os.path.join(tmp, f"final_{mode}.mp4")
        render_final_video(stitched, voice_mp3, ass_path, white_frame, music_track, mode, dur, final_mp4)

        desc = (
            f"{plan['title']}\n\n"
            f"Niche: {niche}\n"
            + ("#Shorts #Viral #YouTubeShorts" if mode == "short" else "#Documentary #Explained #YouTube")
        )
        upload_to_youtube(final_mp4, plan["title"], desc, plan.get("tags") or ["YouTube"], mode, token_pool)
    return 0


def run_self_test() -> int:
    print("Running v3.0 White-Frame Template Self-Test (Short 9:16 + Long 16:9)...")
    with tempfile.TemporaryDirectory() as tmp:
        synth_audio = os.path.join(tmp, "voice.mp3")
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=330:duration=3", "-c:a", "libmp3lame", synth_audio],
            check=True, capture_output=True,
        )
        srt_file = os.path.join(tmp, "voice.srt")
        with open(srt_file, "w", encoding="utf-8") as f:
            f.write("1\n00:00:00,000 --> 00:00:02,800\nHe's a freaking Gemini. Oh my god!\n")

        synth_clip = os.path.join(tmp, "stock.mp4")
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=duration=3:size=1280x720:rate=30",
             "-c:v", "libx264", "-preset", "ultrafast", synth_clip],
            check=True, capture_output=True,
        )

        # Short White-Frame Template
        wf = create_white_frame_short_template("GTA 6 Hidden Secrets in Vice City", tmp)
        ass_s = convert_srt_to_template_ass(srt_file, os.path.join(tmp, "short.ass"), "short")
        st_s = stitch_16x9_clips([synth_clip], 1080, 608, 3.0, 3.0, tmp)
        out_s = os.path.join(tmp, "test_short.mp4")
        render_final_video(st_s, synth_audio, ass_s, wf, None, "short", 3.0, out_s)
        assert os.path.exists(out_s) and os.path.getsize(out_s) > 15000

        # Long 16:9 Cinema Mode
        ass_l = convert_srt_to_template_ass(srt_file, os.path.join(tmp, "long.ass"), "long")
        st_l = stitch_16x9_clips([synth_clip], 1920, 1080, 3.0, 3.0, tmp)
        out_l = os.path.join(tmp, "test_long.mp4")
        render_final_video(st_l, synth_audio, ass_l, None, None, "long", 3.0, out_l)
        assert os.path.exists(out_l) and os.path.getsize(out_l) > 15000
    print("ALL v3.0 WHITE-FRAME TEMPLATE SELF-TESTS PASSED!")
    return 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
    parser = argparse.ArgumentParser(description="100% Free GitHub Cloud v3.0 White-Frame Video Factory")
    parser.add_argument("--mode", choices=["short", "long"], default="short")
    parser.add_argument("--niche", type=str, default=DEFAULT_NICHE)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()
    return run_factory(mode=args.mode, niche=args.niche)


if __name__ == "__main__":
    sys.exit(main())
