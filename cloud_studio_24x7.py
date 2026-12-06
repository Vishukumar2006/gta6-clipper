#!/usr/bin/env python3
"""
100% Free GitHub Cloud YouTube Video Factory (Long-Form 16:9 + Shorts 9:16, Any Niche)
======================================================================================
Zero yt-dlp scraping -> Zero datacenter IP blocks -> Runs 24/7 free on GitHub Actions!

Pipeline:
  1. Script & Metadata: Generates an original script, SEO title, tags, and stock search
     keywords for ANY niche using Gemini API (free tier) or built-in niche templates.
  2. Neural Voiceover + Word Captions: Uses free Microsoft Edge Neural TTS (edge-tts)
     to generate studio narration + exact subtitle timestamps (0 API cost, unlimited).
  3. HD Stock Visuals: Downloads free copyright-free HD video clips from Pexels API
     (landscape for 16:9 long videos, portrait for 9:16 Shorts), with automatic Pillow
     cinematic slide fallback if PEXELS_API_KEY is not set.
  4. Pro FFmpeg Render: Stitches scenes, burns synced .ass captions, adds Pillow title
     card, mixes optional background music from music/ at 65% volume, and applies loudnorm.
  5. Auto-Upload: Uploads straight to YouTube via your existing YT_TOKEN_POOL_JSON secret.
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

DEFAULT_NICHE = os.environ.get("VIDEO_NICHE", "GTA 6 Secrets, Gaming News & Open World Facts")
DEFAULT_VOICE = os.environ.get("TTS_VOICE", "en-US-ChristopherNeural")
MUSIC_VOLUME = float(os.environ.get("MUSIC_VOLUME", "0.22"))  # Balanced under narration; set 0.65 if desired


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
    """Generates an original script + visual keywords via Gemini API (free tier) or fallback."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    is_short = (mode == "short")
    word_target = "95 to 120 words (about 40 seconds)" if is_short else "550 to 750 words (about 4 minutes)"

    if api_key:
        prompt = (
            f"You are a viral YouTube scriptwriter for the niche: '{niche}'. "
            f"Write ONE original, high-retention {'YouTube Short' if is_short else 'long-form YouTube video'} "
            f"of {word_target}. Start with a killer 3-second curiosity hook. "
            "Return ONLY valid JSON with keys: "
            '"title" (catchy SEO title under 75 chars), '
            '"hook" (short 6-word visual banner hook), '
            '"script" (plain spoken narration text only, no stage directions or asterisks), '
            '"keywords" (list of 5 short 2-word Pexels stock video search terms matching the topic), '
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
                    print(f"[AI-SCRIPT] Generated original {mode} script via Gemini API: {parsed['title']}")
                    return parsed
        except Exception as exc:
            print(f"[AI-SCRIPT WARN] Gemini API fallback triggered: {exc}")

    # Built-in zero-key fallback scripts so Day-1 testing works immediately
    if is_short:
        return {
            "title": f"5 Mind-Blowing Details You Missed in {niche[:35]}",
            "hook": "99% OF PEOPLE MISS THIS DETAIL...",
            "script": (
                f"Stop scrolling, because almost nobody notices this hidden detail in {niche}. "
                "When you look closely at how modern open-world systems react in real time, "
                "every single background character follows an independent daily routine. "
                "Weather shifts dynamically, lighting bounces off wet asphalt, and small choices "
                "trigger completely different outcomes minutes later. "
                "That level of hidden simulation is what separates an average release from a decade-defining masterpiece. "
                "Follow for daily deep dives and comment which detail shocked you the most."
            ),
            "keywords": ["neon city night", "sports car driving", "cyberpunk street", "gaming setup", "ocean sunset"],
            "tags": ["Shorts", "Gaming", "Facts", "Tech", "Viral", "YouTubeShorts"],
        }
    return {
        "title": f"The Complete Deep Dive Into {niche[:42]} Explained",
        "hook": "THE HIDDEN SYSTEM NOBODY TALKS ABOUT",
        "script": (
            f"Welcome back. Today we are breaking down the biggest secrets and mechanics behind {niche}. "
            "Most viewers only notice what happens on the surface, but the real magic happens underneath. "
            "First, let us look at scale and immersion. Modern creators and engineers spend years designing "
            "environments that feel genuinely alive from the very first second you step inside. "
            "Instead of repeating static patterns, dynamic systems adapt to timing, movement, and player decisions. "
            "Second, think about pacing and storytelling. Great long-form content hooks your curiosity early, "
            "builds momentum through clear chapters, and delivers a payoff that keeps viewers watching until the end. "
            "Finally, when you combine crisp visuals, clear audio narration, and consistent daily publishing, "
            "the YouTube algorithm starts recommending your library across both Shorts and long-form feeds. "
            "Subscribe to the channel so you never miss the next breakdown, and tell us in the comments which topic we should cover next."
        ),
        "keywords": ["neon city night", "sports car night", "futuristic city", "ocean highway", "gaming monitor", "night skyline"],
        "tags": ["DeepDive", "Explained", "Documentary", "Gaming", "Facts", "YouTube"],
    }


async def _run_edge_tts(text: str, voice: str, out_mp3: str, out_vtt: str) -> None:
    communicate = edge_tts.Communicate(text, voice)
    submaker = edge_tts.SubMaker()
    with open(out_mp3, "wb") as audio_file:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_file.write(chunk["data"])
            elif chunk["type"] in ("WordBoundary", "SentenceBoundary"):
                submaker.feed(chunk)
    with open(out_vtt, "w", encoding="utf-8") as sub_file:
        sub_file.write(submaker.get_srt() if hasattr(submaker, "get_srt") else "")


def synthesize_voice_and_subs(script_text: str, tmp_dir: str) -> Tuple[str, Optional[str], float]:
    """Generates free neural voiceover + subtitle file and returns (mp3_path, srt_path, duration_sec)."""
    out_mp3 = os.path.join(tmp_dir, "voice.mp3")
    out_srt = os.path.join(tmp_dir, "voice.srt")

    if HAS_EDGE_TTS:
        print(f"[TTS] Generating free neural narration with edge-tts ({DEFAULT_VOICE})...")
        asyncio.run(_run_edge_tts(script_text, DEFAULT_VOICE, out_mp3, out_srt))
    else:
        raise RuntimeError("edge-tts is not installed. Run: pip install edge-tts")

    dur = get_media_duration(out_mp3)
    print(f"[TTS] Narration ready: {dur:.1f}s.")
    return out_mp3, (out_srt if os.path.exists(out_srt) and os.path.getsize(out_srt) > 20 else None), dur


def get_media_duration(path: str) -> float:
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", path],
        capture_output=True, text=True, timeout=15,
    )
    try:
        return max(3.0, float(proc.stdout.strip()))
    except ValueError:
        return 30.0


def fetch_pixabay_clips(keywords: List[str], tmp_dir: str, max_clips: int = 5) -> List[str]:
    """Downloads free copyright-free HD stock videos from Pixabay API (works for both 9:16 & 16:9)."""
    api_key = os.environ.get("PIXABAY_API_KEY", "").strip()
    if not api_key:
        return []

    downloaded: List[str] = []
    for idx, kw in enumerate(keywords[:max_clips]):
        try:
            resp = requests.get(
                "https://pixabay.com/api/videos/",
                params={"key": api_key, "q": kw, "per_page": 6, "safesearch": "true"},
                timeout=20,
            )
            if resp.status_code != 200:
                continue
            hits = resp.json().get("hits") or []
            if not hits:
                continue
            chosen = random.choice(hits)
            vids = chosen.get("videos") or {}
            video_url = (
                (vids.get("medium") or {}).get("url")
                or (vids.get("large") or {}).get("url")
                or (vids.get("small") or {}).get("url")
            )
            if not video_url:
                continue
            dl_path = os.path.join(tmp_dir, f"pixabay_{idx}.mp4")
            with requests.get(video_url, stream=True, timeout=60) as r:
                r.raise_for_status()
                with open(dl_path, "wb") as f:
                    for chunk in r.iter_content(chunk_size=65536):
                        if chunk:
                            f.write(chunk)
            if os.path.exists(dl_path) and os.path.getsize(dl_path) > 50000:
                downloaded.append(dl_path)
                print(f"[STOCK] Downloaded Pixabay HD clip #{len(downloaded)} for '{kw}'.")
        except Exception as exc:
            print(f"[STOCK WARN] Pixabay skip for '{kw}': {exc}")

    return downloaded


def fetch_pexels_clips(keywords: List[str], mode: str, tmp_dir: str, max_clips: int = 5) -> List[str]:
    """Downloads free copyright-free HD stock videos from Pexels API (landscape or portrait)."""
    api_key = os.environ.get("PEXELS_API_KEY", "").strip()
    if not api_key:
        print("[STOCK] PEXELS_API_KEY not set — generating clean animated Vice-style visual scenes via Pillow.")
        return []

    orientation = "portrait" if mode == "short" else "landscape"
    headers = {"Authorization": api_key}
    downloaded: List[str] = []

    for idx, kw in enumerate(keywords[:max_clips]):
        try:
            resp = requests.get(
                "https://api.pexels.com/videos/search",
                headers=headers,
                params={"query": kw, "orientation": orientation, "per_page": 5, "size": "medium"},
                timeout=20,
            )
            if resp.status_code != 200:
                continue
            videos = resp.json().get("videos") or []
            if not videos:
                continue
            chosen = random.choice(videos)
            vfiles = sorted(chosen.get("video_files") or [], key=lambda x: abs((x.get("height") or 720) - 720))
            if not vfiles or not vfiles[0].get("link"):
                continue
            dl_path = os.path.join(tmp_dir, f"stock_{idx}.mp4")
            with requests.get(vfiles[0]["link"], stream=True, timeout=60) as r:
                r.raise_for_status()
                with open(dl_path, "wb") as f:
                    for chunk in r.iter_content(chunk_size=65536):
                        if chunk:
                            f.write(chunk)
            if os.path.exists(dl_path) and os.path.getsize(dl_path) > 50000:
                downloaded.append(dl_path)
                print(f"[STOCK] Downloaded Pexels HD clip #{len(downloaded)} for '{kw}'.")
        except Exception as exc:
            print(f"[STOCK WARN] Pexels skip for '{kw}': {exc}")

    return downloaded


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


def build_fallback_visual_video(title: str, hook: str, mode: str, duration: float, tmp_dir: str) -> str:
    """Creates a clean animated gradient + title card video if PEXELS_API_KEY is not configured yet."""
    w, h = (1080, 1920) if mode == "short" else (1920, 1080)
    bg_png = os.path.join(tmp_dir, "fallback_bg.png")

    if HAS_PILLOW:
        img = Image.new("RGB", (w, h), (10, 14, 26))
        draw = ImageDraw.Draw(img)
        for y in range(0, h, 4):
            ratio = y / max(1, h)
            r = int(14 + ratio * 42)
            g = int(12 + ratio * 18)
            b = int(34 + ratio * 55)
            draw.rectangle([0, y, w, y + 4], fill=(r, g, b))
        # Accent border frame
        draw.rounded_rectangle([54, 54, w - 54, h - 54], radius=36, outline=(255, 42, 133), width=6)
        f_tag = _pil_font(34 if mode == "short" else 38)
        f_title = _pil_font(56 if mode == "short" else 68)
        draw.text((w // 2, int(h * 0.28)), hook.upper()[:38], fill=(0, 240, 255), font=f_tag, anchor="mm")
        lines = textwrap.wrap(title, width=22 if mode == "short" else 32)[:3]
        for i, ln in enumerate(lines):
            draw.text((w // 2, int(h * 0.42) + i * 78), ln, fill=(255, 255, 255), font=f_title, anchor="mm")
        img.save(bg_png, "PNG")
    else:
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c=#111827:s={w}x{h}:d=1", "-frames:v", "1", bg_png],
            check=True, capture_output=True,
        )

    out_vid = os.path.join(tmp_dir, "fallback_base.mp4")
    subprocess.run(
        [
            "ffmpeg", "-y", "-loop", "1", "-i", bg_png, "-t", f"{duration:.2f}",
            "-vf", f"scale={w}:{h},format=yuv420p",
            "-c:v", "libx264", "-preset", "ultrafast", "-r", "30", out_vid,
        ],
        check=True, capture_output=True, timeout=90,
    )
    return out_vid


def stitch_stock_clips(clips: List[str], mode: str, total_dur: float, tmp_dir: str) -> str:
    """Scales and stitches Pexels stock clips to match the exact voiceover duration."""
    w, h = (1080, 1920) if mode == "short" else (1920, 1080)
    per_clip = max(4.0, total_dur / max(1, len(clips)))
    normalized: List[str] = []

    for idx, clip_path in enumerate(clips):
        seg_out = os.path.join(tmp_dir, f"norm_{idx}.mp4")
        subprocess.run(
            [
                "ffmpeg", "-y", "-stream_loop", "-1", "-i", clip_path, "-t", f"{per_clip:.2f}",
                "-vf", f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},eq=contrast=1.06:saturation=1.18,vignette=PI/5,fps=30",
                "-an", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", seg_out,
            ],
            check=True, capture_output=True, timeout=90,
        )
        normalized.append(seg_out)

    concat_txt = os.path.join(tmp_dir, "concat.txt")
    with open(concat_txt, "w", encoding="utf-8") as f:
        for p in normalized:
            f.write(f"file '{p}'\n")

    stitched = os.path.join(tmp_dir, "stitched.mp4")
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_txt, "-t", f"{total_dur:.2f}", "-c", "copy", stitched],
        check=True, capture_output=True, timeout=60,
    )
    return stitched


def render_final_video(
    base_video: str,
    voice_mp3: str,
    srt_path: Optional[str],
    music_path: Optional[str],
    mode: str,
    duration: float,
    out_mp4: str,
) -> str:
    """Combines base visual video + neural narration + synced subtitles + optional background music."""
    cmd = ["ffmpeg", "-y", "-i", base_video, "-i", voice_mp3]
    filters: List[str] = []

    cur_v = "0:v"
    if srt_path and os.path.exists(srt_path):
        srt_esc = srt_path.replace("\\", "/").replace(":", "\\:")
        fsize = 20 if mode == "short" else 22
        margin_v = 55 if mode == "short" else 36
        filters.append(
            f"[0:v]subtitles='{srt_esc}':force_style='FontName=DejaVu Sans,FontSize={fsize},"
            f"PrimaryColour=&H0015CCFA,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Bold=1,MarginV={margin_v}'[vout]"
        )
        cur_v = "[vout]"
    else:
        filters.append("[0:v]null[vout]")
        cur_v = "[vout]"

    if music_path and os.path.exists(music_path):
        cmd.extend(["-stream_loop", "-1", "-i", music_path])
        fade_st = max(1.0, duration - 2.0)
        filters.append(
            f"[2:a]volume={MUSIC_VOLUME:.2f},afade=t=in:st=0:d=0.8,afade=t=out:st={fade_st:.1f}:d=2.0[amusic];"
            "[1:a][amusic]amix=inputs=2:duration=first,loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
        )
    else:
        filters.append("[1:a]loudnorm=I=-14:TP=-1.5:LRA=11[aout]")

    cmd.extend([
        "-t", f"{duration:.2f}",
        "-filter_complex", ";".join(filters),
        "-map", cur_v, "-map", "[aout]",
        "-c:v", "libx264", "-preset", "ultrafast", "-threads", "2", "-crf", "23",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-r", "30",
        out_mp4,
    ])
    print(f"[FFMPEG] Rendering final {mode.upper()} video ({duration:.1f}s)...")
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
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
        voice_mp3, srt_path, dur = synthesize_voice_and_subs(plan["script"], tmp)
        if mode == "short":
            dur = min(dur, 58.0)

        clip_count = 4 if mode == "short" else 7
        kws = plan.get("keywords") or [niche]
        stock_clips = fetch_pixabay_clips(kws, tmp, max_clips=clip_count)
        if not stock_clips:
            stock_clips = fetch_pexels_clips(kws, mode, tmp, max_clips=clip_count)
        if stock_clips:
            base_vid = stitch_stock_clips(stock_clips, mode, dur, tmp)
        else:
            base_vid = build_fallback_visual_video(plan["title"], plan.get("hook", ""), mode, dur, tmp)

        final_mp4 = os.path.join(tmp, f"final_{mode}.mp4")
        render_final_video(base_vid, voice_mp3, srt_path, music_track, mode, dur, final_mp4)

        desc = (
            f"{plan['title']}\n\n"
            f"Niche: {niche}\n"
            + ("#Shorts #Viral #YouTubeShorts" if mode == "short" else "#Documentary #Explained #YouTube")
        )
        upload_to_youtube(final_mp4, plan["title"], desc, plan.get("tags") or ["YouTube"], mode, token_pool)
    return 0


def run_self_test() -> int:
    print("Running 100% Free Cloud Video Factory Self-Test (Short 9:16 + Long 16:9)...")
    with tempfile.TemporaryDirectory() as tmp:
        synth_audio = os.path.join(tmp, "voice.mp3")
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=330:duration=3", "-c:a", "libmp3lame", synth_audio],
            check=True, capture_output=True,
        )
        srt_file = os.path.join(tmp, "voice.srt")
        with open(srt_file, "w", encoding="utf-8") as f:
            f.write("1\n00:00:00,000 --> 00:00:02,800\nWelcome to the 100% Free Cloud Video Factory!\n")

        for mode in ("short", "long"):
            plan = generate_script_and_metadata("GTA 6 & Gaming Facts", mode)
            base_vid = build_fallback_visual_video(plan["title"], plan["hook"], mode, 3.0, tmp)
            out_mp4 = os.path.join(tmp, f"test_{mode}.mp4")
            render_final_video(base_vid, synth_audio, srt_file, None, mode, 3.0, out_mp4)
            assert os.path.exists(out_mp4) and os.path.getsize(out_mp4) > 10000, f"{mode} render failed"
            print(f"  [PASS] {mode.upper()} render verified ({os.path.getsize(out_mp4) // 1024} KB).")
    print("ALL CLOUD FACTORY SELF-TESTS PASSED WITH 0 ERRORS!")
    return 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
    parser = argparse.ArgumentParser(description="100% Free GitHub Cloud Long-Video & Shorts Factory")
    parser.add_argument("--mode", choices=["short", "long"], default="short", help="Video format: short (9:16) or long (16:9)")
    parser.add_argument("--niche", type=str, default=DEFAULT_NICHE, help="Any topic or niche")
    parser.add_argument("--self-test", action="store_true", help="Run local FFmpeg + Pillow self-test")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()
    return run_factory(mode=args.mode, niche=args.niche)


if __name__ == "__main__":
    sys.exit(main())
