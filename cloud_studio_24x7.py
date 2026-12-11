#!/usr/bin/env python3
"""
100% Free GitHub Cloud US Streamer Clipper v4.1 (Viral-Only + Safe-Hook Filter + Multi-Model Gemini)
====================================================================================================
Pulls REAL viral clips from 24 famous American streamers on Twitch (zero YouTube bot-blocks, zero stock
footage, zero robotic AI voiceover) and optimizes every upload for US Shorts & Long-Form audiences:

  v4.1 UPGRADES:
    - Viral-Only Ranking: Samples 10+ top US streamers per run, prioritizes 1,000+ view clips, and
      keeps a fallback queue of 6 top candidates per Short so it never settles for a weak clip.
    - YouTube-Safe NSFW / First-7s Profanity Filter: Screens clip titles AND faster-whisper transcripts
      (especially the opening 7 seconds) so YouTube's Shorts algorithm never throttles reach.
    - Bulletproof Multi-Model Gemini Headlines: Auto-falls back across gemini-2.5-flash ->
      gemini-2.5-flash-lite -> gemini-2.0-flash, with a smart transcript-based hook fallback so you
      never get a boring 1-word title like "TIMING".
    - Exact Bundleclips01 White-Frame Template (1080x1920, top-left "Bundleclips01", top-right
      "Like / Comment / Subscribe", no Kick overlay / no bottom bar, crisp yellow synced captions).
"""

from __future__ import annotations

import argparse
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
    from PIL import Image, ImageDraw, ImageFont
    HAS_PILLOW = True
except ImportError:
    HAS_PILLOW = False

try:
    from faster_whisper import WhisperModel
    HAS_WHISPER = True
except ImportError:
    HAS_WHISPER = False

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
POSTED_DB_PATH = os.path.join(BASE_DIR, "posted_clips.json")

CHANNEL_NAME = os.environ.get("CHANNEL_NAME", "Bundleclips01")
TOP_RIGHT_CTA = os.environ.get("TOP_RIGHT_CTA", "Like / Comment / Subscribe")
MIN_VIRAL_VIEWS = int(os.environ.get("MIN_VIRAL_VIEWS", "1000"))

# Top Famous American Streamers (Twitch login -> Display Name)
US_STREAMERS: Dict[str, str] = {
    "kaicenat": "Kai Cenat",
    "ishowspeed": "IShowSpeed",
    "caseoh_": "CaseOh",
    "jynxzi": "Jynxzi",
    "plaqueboymax": "Plaqueboymax",
    "agent00": "Agent 00",
    "dukedennis": "Duke Dennis",
    "fanum": "Fanum",
    "thesketchreal": "Sketch",
    "jasontheween": "JasonTheWeen",
    "lacy": "Lacy",
    "clix": "Clix",
    "stableronaldo": "StableRonaldo",
    "extraemily": "ExtraEmily",
    "xqc": "xQc",
    "hasanabi": "HasanAbi",
    "zackrawrr": "Asmongold",
    "ludwig": "Ludwig",
    "pokimane": "Pokimane",
    "valkyrae": "Valkyrae",
    "ninja": "Ninja",
    "timthetatman": "TimTheTatman",
    "shroud": "Shroud",
    "nickmercs": "Nickmercs",
}

# Strict NSFW / demonetization-trigger terms blocked anywhere in title or transcript
NSFW_BLOCK_RE = re.compile(
    r"\b("
    r"titties|titty|boobs|boobies|pussy|dick|cock|penis|vagina|porn|hentai|nsfw|onlyfans|"
    r"cum|cumming|blowjob|handjob|orgasm|stripper|naked|nudes|slut|whore|bitch\s+ass|"
    r"nigg\w*|fagg\w*|retard\w*|kill\s+yourself|suicide"
    r")\b",
    re.IGNORECASE,
)

# Heavy profanity blocked specifically in the opening 7 seconds (YouTube Shorts hook filter)
HOOK_PROFANITY_RE = re.compile(
    r"\b(fuck\w*|motherfuck\w*|shit\w*|bitch\w*|asshole|cunt)\b",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# Duplicate Tracking (posted_clips.json)
# ---------------------------------------------------------------------------
def load_posted_ids() -> set:
    if not os.path.exists(POSTED_DB_PATH):
        return set()
    try:
        with open(POSTED_DB_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            return set(str(x) for x in data)
    except Exception:
        pass
    return set()


def save_posted_ids(ids: set) -> None:
    trimmed = sorted(ids)[-2500:]
    with open(POSTED_DB_PATH, "w", encoding="utf-8") as f:
        json.dump(trimmed, f, indent=2)


# ---------------------------------------------------------------------------
# Safety & Media Helpers
# ---------------------------------------------------------------------------
def is_clip_safe(title: str, full_transcript: str = "", hook_transcript: str = "") -> Tuple[bool, str]:
    """Checks clip title and spoken transcript for YouTube-algorithm-throttling NSFW/profanity."""
    m = NSFW_BLOCK_RE.search(title or "")
    if m:
        return False, f"NSFW term in title: '{m.group(0)}'"
    m = NSFW_BLOCK_RE.search(full_transcript or "")
    if m:
        return False, f"NSFW term in transcript: '{m.group(0)}'"
    m = HOOK_PROFANITY_RE.search(hook_transcript or "")
    if m:
        return False, f"Heavy profanity in first 7s hook: '{m.group(0)}'"
    return True, "ok"


def get_media_duration(path: str) -> float:
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", path],
        capture_output=True, text=True, timeout=15,
    )
    try:
        return max(1.0, float(proc.stdout.strip()))
    except ValueError:
        return 30.0


def _load_font(size: int, bold: bool = True) -> Any:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _strip_emojis(text: str) -> str:
    cleaned = "".join(ch for ch in text if ord(ch) <= 0xFFFF and (ch.isprintable() or ch == " "))
    return re.sub(r"\s+", " ", cleaned).strip()


# ---------------------------------------------------------------------------
# Twitch Viral Clip Discovery & Download (Zero YouTube Bot-Blocks)
# ---------------------------------------------------------------------------
def fetch_streamer_clips(login: str, time_range: str = "24hr", limit: int = 12) -> List[Dict[str, Any]]:
    url = f"https://www.twitch.tv/{login}/clips?filter=clips&range={time_range}"
    cmd = [
        "yt-dlp",
        "--flat-playlist",
        "--dump-json",
        "--no-warnings",
        "--playlist-end", str(limit),
        url,
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
        if proc.returncode != 0:
            return []
        clips: List[Dict[str, Any]] = []
        display_name = US_STREAMERS.get(login.lower(), login)
        for line in proc.stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            clip_id = str(item.get("id") or item.get("url") or "").strip()
            clip_url = item.get("url") or item.get("webpage_url") or ""
            if clip_url and not clip_url.startswith("http"):
                clip_url = f"https://clips.twitch.tv/{clip_url}"
            if not clip_id or not clip_url:
                continue
            title = str(item.get("title") or f"{display_name} Crazy Moment").strip()
            safe, _ = is_clip_safe(title)
            if not safe:
                continue
            dur = float(item.get("duration") or 0)
            views = int(item.get("view_count") or 0)
            clips.append({
                "id": clip_id,
                "url": clip_url,
                "title": title,
                "duration": dur,
                "views": views,
                "streamer_login": login,
                "streamer_name": display_name,
            })
        return clips
    except Exception as exc:
        print(f"[TWITCH WARN] Failed listing clips for {login} ({time_range}): {exc}")
        return []


def pick_viral_clips(
    mode: str,
    posted_ids: set,
    streamer_override: Optional[str] = None,
) -> List[Dict[str, Any]]:
    if streamer_override:
        logins = [s.strip().lower() for s in streamer_override.split(",") if s.strip()]
    else:
        all_logins = list(US_STREAMERS.keys())
        random.shuffle(all_logins)
        # Sample 10 streamers for Shorts, 16 for Long compilations for high-view viral variety
        logins = all_logins[:10] if mode == "short" else all_logins[:16]

    candidates: List[Dict[str, Any]] = []
    ranges = ["24hr", "7d"] if mode == "short" else ["7d", "30d"]
    needed_viral = 6 if mode == "short" else 12

    for time_range in ranges:
        for login in logins:
            fetched = fetch_streamer_clips(login, time_range=time_range, limit=10)
            for c in fetched:
                if c["id"] in posted_ids:
                    continue
                if c["duration"] > 0 and not (15.0 <= c["duration"] <= 59.5):
                    continue
                candidates.append(c)
        high_view_count = sum(1 for c in candidates if c["views"] >= MIN_VIRAL_VIEWS)
        if high_view_count >= needed_viral:
            break

    # Deduplicate and sort by view count descending
    seen = set()
    unique: List[Dict[str, Any]] = []
    for c in sorted(candidates, key=lambda x: x["views"], reverse=True):
        if c["id"] not in seen:
            seen.add(c["id"])
            unique.append(c)

    # Prefer viral clips >= MIN_VIRAL_VIEWS; relax gracefully only if needed
    viral = [c for c in unique if c["views"] >= MIN_VIRAL_VIEWS]
    pool = viral if len(viral) >= (3 if mode == "short" else 8) else unique

    if mode == "short":
        # Return top 6 ranked candidates so safety filter can skip NSFW clips cleanly
        top_six = pool[:6]
        if len(top_six) > 2:
            # Slight shuffle among top 3 so we don't repeat the same streamer back-to-back
            head = top_six[:3]
            random.shuffle(head)
            top_six = head + top_six[3:]
        return top_six

    # Long compilation: up to 12 clips, max 2 per streamer
    selected: List[Dict[str, Any]] = []
    per_streamer: Dict[str, int] = {}
    for c in pool:
        cnt = per_streamer.get(c["streamer_login"], 0)
        if cnt >= 2:
            continue
        selected.append(c)
        per_streamer[c["streamer_login"]] = cnt + 1
        if len(selected) >= 12:
            break
    return selected


def download_twitch_clip(clip_url: str, out_path: str) -> Optional[str]:
    cmd = [
        "yt-dlp",
        "--no-warnings",
        "--no-playlist",
        "-f", "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080][ext=mp4]/best",
        "--merge-output-format", "mp4",
        "-o", out_path,
        clip_url,
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if proc.returncode == 0 and os.path.exists(out_path) and os.path.getsize(out_path) > 50_000:
            return out_path
        print(f"[DOWNLOAD WARN] yt-dlp failed for {clip_url}: {proc.stderr[-300:]}")
    except Exception as exc:
        print(f"[DOWNLOAD WARN] Exception downloading {clip_url}: {exc}")
    return None


# ---------------------------------------------------------------------------
# Real-Voice Auto-Captions via faster-whisper (tiny.en CPU)
# ---------------------------------------------------------------------------
def _sec_to_ass_time(sec: float) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _build_non_overlapping_bursts(
    words_all: List[Tuple[float, float, str]],
    max_words: int = 3,
    max_chars: int = 24,
) -> List[Tuple[float, float, str]]:
    """Groups words into crisp 1-line bursts and strictly eliminates timestamp overlaps (zero double captions)."""
    ordered = sorted(words_all, key=lambda x: (x[0], x[1]))
    raw_bursts: List[Tuple[float, float, str]] = []
    cur_words: List[Tuple[float, float, str]] = []
    cur_len = 0

    for ws, we, tok in ordered:
        clean_tok = tok.replace("{", "").replace("}", "").strip()
        if not clean_tok:
            continue
        pause_gap = (ws - cur_words[-1][1]) if cur_words else 0.0
        would_exceed = (len(cur_words) >= max_words) or (cur_words and cur_len + 1 + len(clean_tok) > max_chars) or (pause_gap > 0.35)
        if cur_words and would_exceed:
            t0 = cur_words[0][0]
            t1 = max(t0 + 0.12, cur_words[-1][1])
            raw_bursts.append((t0, t1, " ".join(w[2] for w in cur_words)))
            cur_words = []
            cur_len = 0
        cur_words.append((ws, max(ws + 0.05, we), clean_tok))
        cur_len = (cur_len + 1 + len(clean_tok)) if cur_len else len(clean_tok)

    if cur_words:
        t0 = cur_words[0][0]
        t1 = max(t0 + 0.12, cur_words[-1][1])
        raw_bursts.append((t0, t1, " ".join(w[2] for w in cur_words)))

    # Strict non-overlap pass: guarantee burst[i].end <= burst[i+1].start - 0.04
    clean_bursts: List[Tuple[float, float, str]] = []
    for idx, (s0, s1, phrase) in enumerate(raw_bursts):
        if clean_bursts and s0 < clean_bursts[-1][1] + 0.02:
            s0 = clean_bursts[-1][1] + 0.02
        if idx + 1 < len(raw_bursts):
            next_start = raw_bursts[idx + 1][0]
            s1 = min(s1, next_start - 0.04)
        if s1 > s0 + 0.06:
            clean_bursts.append((s0, s1, phrase))
    return clean_bursts


def transcribe_clip_to_ass(mp4_path: str, out_ass_path: str, tmp_dir: str) -> Tuple[Optional[str], str, str]:
    """
    Extracts streamer voice and builds synced yellow .ASS captions.
    Returns: (ass_path_or_none, full_transcript, first_7s_hook_transcript)
    """
    if not HAS_WHISPER:
        print("[CAPTIONS] faster-whisper not installed; skipping auto-captions.")
        return None, "", ""

    wav_path = os.path.join(tmp_dir, "clip_audio.wav")
    proc = subprocess.run(
        ["ffmpeg", "-y", "-i", mp4_path, "-vn", "-ac", "1", "-ar", "16000", "-f", "wav", wav_path],
        capture_output=True, text=True, timeout=45,
    )
    if proc.returncode != 0 or not os.path.exists(wav_path):
        return None, "", ""

    try:
        print("[CAPTIONS] Transcribing real streamer audio with faster-whisper (tiny.en)...")
        model = WhisperModel("tiny.en", device="cpu", compute_type="int8")
        segments, _ = model.transcribe(wav_path, word_timestamps=True, vad_filter=True)

        words_all: List[Tuple[float, float, str]] = []
        transcript_parts: List[str] = []
        hook_parts: List[str] = []

        for seg in segments:
            if seg.text:
                transcript_parts.append(seg.text.strip())
            if seg.words:
                for w in seg.words:
                    tok = w.word.strip()
                    if tok:
                        ws, we = float(w.start), float(w.end)
                        words_all.append((ws, we, tok))
                        if ws <= 7.5:
                            hook_parts.append(tok)
            elif seg.text and seg.text.strip():
                ws, we = float(seg.start), float(seg.end)
                words_all.append((ws, we, seg.text.strip()))
                if ws <= 7.5:
                    hook_parts.append(seg.text.strip())

        full_transcript = " ".join(transcript_parts).strip()
        hook_transcript = " ".join(hook_parts).strip()
        if not words_all:
            return None, full_transcript, hook_transcript

        bursts = _build_non_overlapping_bursts(words_all, max_words=3, max_chars=24)

        if not bursts:
            return None, full_transcript, hook_transcript

        header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: RefYellow,DejaVu Sans,54,&H0026E0FF,&H00FFFFFF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,5,2,2,60,60,735,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
        lines_out = [header.strip()]
        for s0, s1, phrase in bursts:
            lines_out.append(f"Dialogue: 0,{_sec_to_ass_time(s0)},{_sec_to_ass_time(s1)},RefYellow,,0,0,0,,{phrase}")

        with open(out_ass_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines_out) + "\n")
        print(f"[CAPTIONS] Built {len(bursts)} synced yellow caption bursts.")
        return out_ass_path, full_transcript, hook_transcript
    except Exception as exc:
        print(f"[CAPTIONS WARN] Whisper failed: {exc}")
        return None, "", ""


# ---------------------------------------------------------------------------
# US-Audience Viral Metadata via Multi-Model Gemini (with Smart Fallback)
# ---------------------------------------------------------------------------
def _extract_json_block(text: str) -> Dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return json.loads(text)


def build_viral_metadata(
    streamer_name: str,
    raw_title: str,
    transcript: str,
    mode: str,
    extra_streamers: Optional[List[str]] = None,
) -> Dict[str, Any]:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if api_key:
        if mode == "short":
            prompt = (
                f"You are a top US YouTube Shorts viral editor for famous American streamer clips. "
                f"Streamer: {streamer_name}. Original Twitch clip title: '{raw_title}'. "
                f"Spoken transcript: '{transcript[:420]}'. "
                "Write an ultra-clickable, curiosity-gap US YouTube Shorts title like "
                "'IShowSpeed Gets SHOCKED by Humanoid Robots! 🤯' or 'Kai Cenat Could NOT Believe What Just Happened! 💀'. "
                "Never use a boring 1-word title. Keep it family-friendly so YouTube doesn't throttle reach. "
                "Return ONLY valid JSON with keys: "
                '"yt_title" (high-CTR US title under 74 chars, 1-2 emojis allowed, NO #Shorts), '
                '"frame_headline" (punchy 5-10 word plain-text headline with NO emojis to render above the video), '
                '"description" (2 hype sentences + 6 relevant US streamer hashtags including #Shorts), '
                '"tags" (list of 8 US YouTube tags).'
            )
        else:
            names = ", ".join(extra_streamers or [streamer_name])
            prompt = (
                f"You are a viral US YouTube compilation editor. "
                f"This 16:9 compilation features the funniest & craziest weekly clips from: {names}. "
                "Return ONLY valid JSON with keys: "
                '"yt_title" (clickable US compilation title under 85 chars), '
                '"frame_headline" (short title), '
                '"description" (2 hype lines + US streamer hashtags), '
                '"tags" (list of 8 US YouTube tags).'
            )

        models_to_try = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-2.5-flash"]
        # Auto-discover active Flash models for this key if hardcoded ones are retired
        try:
            mresp = requests.get(f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}", timeout=15)
            if mresp.status_code == 200:
                for m in mresp.json().get("models", []):
                    name = str(m.get("name", "")).replace("models/", "")
                    methods = m.get("supportedGenerationMethods") or []
                    if "generateContent" in methods and "flash" in name.lower() and name not in models_to_try:
                        models_to_try.append(name)
        except Exception:
            pass
        for model_name in models_to_try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
            try:
                resp = requests.post(
                    url,
                    json={
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {"responseMimeType": "application/json"},
                    },
                    timeout=30,
                )
                if resp.status_code == 200:
                    raw_txt = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                    parsed = _extract_json_block(raw_txt)
                    if parsed.get("yt_title") and parsed.get("frame_headline"):
                        print(f"[AI-META] Generated US viral title via {model_name}: {parsed['yt_title']}")
                        return parsed
                else:
                    print(f"[AI-META WARN] {model_name} HTTP {resp.status_code}: {resp.text[:220]}")
            except Exception as exc:
                print(f"[AI-META WARN] {model_name} failed: {exc}")
    else:
        print("[AI-META WARN] GEMINI_API_KEY secret is empty; using smart fallback headline.")

    # Smart US curiosity-hook fallback (never outputs a weak 1-word title like "TIMING")
    clean_raw = re.sub(r"https?://\S+", "", raw_title).strip()
    if mode == "short":
        if len(clean_raw.split()) <= 2:
            hooks = [
                f"{streamer_name} Could NOT Believe What Just Happened",
                f"{streamer_name}'s Reaction Left Everyone Speechless",
                f"Wait Until You See What {streamer_name} Just Did",
                f"{streamer_name} Had The Wildest Moment On Stream",
            ]
            headline = random.choice(hooks)
        else:
            headline = f"{streamer_name} — {clean_raw}" if streamer_name.lower() not in clean_raw.lower() else clean_raw
            headline = headline[:68]
        slug_tag = re.sub(r"[^A-Za-z0-9]", "", streamer_name)
        return {
            "yt_title": f"{headline} 💀🔥",
            "frame_headline": _strip_emojis(headline),
            "description": (
                f"{headline}\n\n"
                f"Subscribe to {CHANNEL_NAME} for daily viral US streamer moments!\n"
                f"#{slug_tag} #TwitchClips #StreamerClips #Viral #Funny #Shorts"
            ),
            "tags": [streamer_name, "Twitch Clips", "American Streamers", "Viral Clips", "Funny Moments", "Shorts"],
        }

    names = ", ".join((extra_streamers or [streamer_name])[:4])
    title = f"Funniest US Streamer Moments This Week! ({names})"[:88]
    return {
        "yt_title": title,
        "frame_headline": title,
        "description": (
            f"Best viral clips of the week featuring {names} and more!\n\n"
            f"Subscribe to {CHANNEL_NAME} for daily clips & weekly compilations.\n"
            "#TwitchClips #KaiCenat #IShowSpeed #CaseOh #Jynxzi #StreamerMoments"
        ),
        "tags": ["Twitch Clips", "Kai Cenat", "IShowSpeed", "CaseOh", "Jynxzi", "Funny Streamer Moments", "Compilation"],
    }


# ---------------------------------------------------------------------------
# White-Frame Bundleclips01 Short Template (1080x1920, NO Kick Bar)
# ---------------------------------------------------------------------------
def create_white_frame_short_template(headline: str, tmp_dir: str) -> str:
    out_png = os.path.join(tmp_dir, "white_frame_bg.png")
    W, H = 1080, 1920
    if not HAS_PILLOW:
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c=white:s={W}x{H}:d=1", "-frames:v", "1", out_png],
            check=True, capture_output=True,
        )
        return out_png

    img = Image.new("RGB", (W, H), (255, 255, 255))
    draw = ImageDraw.Draw(img)

    # Top-left channel badge ("Bundleclips01")
    badge_font = _load_font(34, bold=True)
    left_txt = _strip_emojis(CHANNEL_NAME) or "Bundleclips01"
    lb = draw.textbbox((0, 0), left_txt, font=badge_font)
    lw, lh = lb[2] - lb[0], lb[3] - lb[1]
    pad_x, pad_y = 26, 14
    lx0, ly0 = 42, 72
    draw.rounded_rectangle(
        [lx0, ly0, lx0 + lw + pad_x * 2, ly0 + lh + pad_y * 2],
        radius=26,
        fill=(17, 24, 39),
    )
    draw.text((lx0 + pad_x, ly0 + pad_y - 2), left_txt, font=badge_font, fill=(255, 255, 255))

    # Top-right CTA pill ("Like / Comment / Subscribe")
    cta_font = _load_font(30, bold=True)
    right_txt = _strip_emojis(TOP_RIGHT_CTA) or "Like / Comment / Subscribe"
    rb = draw.textbbox((0, 0), right_txt, font=cta_font)
    rw, rh = rb[2] - rb[0], rb[3] - rb[1]
    rpad_x, rpad_y = 24, 14
    rx1 = W - 42
    rx0 = rx1 - (rw + rpad_x * 2)
    ry0 = 74
    draw.rounded_rectangle(
        [rx0, ry0, rx1, ry0 + rh + rpad_y * 2],
        radius=26,
        fill=(225, 29, 72),
    )
    draw.text((rx0 + rpad_x, ry0 + rpad_y - 2), right_txt, font=cta_font, fill=(255, 255, 255))

    # Bold black centered headline directly above the 16:9 frame (video starts at y=600)
    clean_hl = _strip_emojis(headline)
    wrapped = textwrap.wrap(clean_hl, width=25)[:3]
    hl_font = _load_font(56 if len(wrapped) <= 2 else 48, bold=True)
    line_heights = []
    line_widths = []
    for ln in wrapped:
        bb = draw.textbbox((0, 0), ln, font=hl_font)
        line_widths.append(bb[2] - bb[0])
        line_heights.append(bb[3] - bb[1])

    spacing = 16
    total_h = sum(line_heights) + spacing * max(0, len(wrapped) - 1)
    y_cursor = 560 - total_h
    for ln, w_ln, h_ln in zip(wrapped, line_widths, line_heights):
        draw.text(((W - w_ln) // 2, y_cursor), ln, font=hl_font, fill=(15, 15, 15))
        y_cursor += h_ln + spacing

    img.save(out_png)
    return out_png


# ---------------------------------------------------------------------------
# FFmpeg Rendering (Short 9:16 White-Frame & Long 16:9 Compilation)
# ---------------------------------------------------------------------------
def render_short_white_frame(
    raw_clip_mp4: str,
    white_frame_png: str,
    ass_path: Optional[str],
    out_mp4: str,
) -> str:
    dur = min(get_media_duration(raw_clip_mp4), 59.0)
    cmd = ["ffmpeg", "-y", "-loop", "1", "-i", white_frame_png, "-i", raw_clip_mp4]

    filters = [
        "[1:v]scale=1080:608:force_original_aspect_ratio=decrease,pad=1080:608:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1[clip16x9]",
        "[0:v][clip16x9]overlay=0:600:shortest=1[vbase]",
    ]
    cur_v = "vbase"

    if ass_path and os.path.exists(ass_path):
        ass_esc = ass_path.replace("\\", "/").replace(":", "\\:")
        filters.append(f"[{cur_v}]ass='{ass_esc}'[vsub]")
        cur_v = "vsub"

    filters.append("[1:a]loudnorm=I=-14:TP=-1.5:LRA=11[aout]")

    cmd.extend([
        "-t", f"{dur:.2f}",
        "-filter_complex", ";".join(filters),
        "-map", f"[{cur_v}]",
        "-map", "[aout]",
        "-c:v", "libx264", "-preset", "fast", "-threads", "2", "-crf", "21",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-r", "30",
        out_mp4,
    ])
    print(f"[FFMPEG] Rendering 9:16 White-Frame Short ({dur:.1f}s)...")
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
    if proc.returncode != 0 or not os.path.exists(out_mp4):
        raise RuntimeError(f"FFmpeg Short render failed: {proc.stderr[-500:]}")
    print(f"[FFMPEG] Rendered {out_mp4} ({os.path.getsize(out_mp4) // 1024} KB).")
    return out_mp4


def render_long_compilation(
    clip_items: List[Tuple[str, str]],
    out_mp4: str,
    tmp_dir: str,
) -> str:
    normalized_paths: List[str] = []
    for idx, (clip_path, streamer_name) in enumerate(clip_items):
        seg_out = os.path.join(tmp_dir, f"norm_{idx:02d}.mp4")
        safe_label = _strip_emojis(streamer_name).replace("'", "").replace(":", "")
        vf = (
            "scale=1920:1080:force_original_aspect_ratio=decrease,"
            "pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,fps=30,"
            f"drawbox=x=36:y=36:w=360:h=62:color=black@0.65:t=fill,"
            f"drawtext=text='@{safe_label}':x=56:y=50:fontsize=34:fontcolor=white"
        )
        cmd = [
            "ffmpeg", "-y", "-i", clip_path,
            "-vf", vf,
            "-af", "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000",
            "-ac", "2",
            "-c:v", "libx264", "-preset", "fast", "-threads", "2", "-crf", "22",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
            seg_out,
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if proc.returncode == 0 and os.path.exists(seg_out):
            normalized_paths.append(seg_out)

    if not normalized_paths:
        raise RuntimeError("No clips could be normalized for the long compilation.")

    concat_txt = os.path.join(tmp_dir, "concat.txt")
    with open(concat_txt, "w", encoding="utf-8") as f:
        for p in normalized_paths:
            f.write(f"file '{p}'\n")

    print(f"[FFMPEG] Stitching {len(normalized_paths)} clips into 16:9 Long Compilation...")
    proc = subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_txt, "-c", "copy", out_mp4],
        capture_output=True, text=True, timeout=180,
    )
    if proc.returncode != 0 or not os.path.exists(out_mp4):
        raise RuntimeError(f"FFmpeg compilation stitch failed: {proc.stderr[-500:]}")
    print(f"[FFMPEG] Rendered {out_mp4} ({os.path.getsize(out_mp4) // 1024} KB).")
    return out_mp4


# ---------------------------------------------------------------------------
# YouTube Official Data API v3 Uploader (US Audience Metadata)
# ---------------------------------------------------------------------------
def load_token_pool() -> List[Dict[str, str]]:
    raw = os.environ.get("YT_TOKEN_POOL_JSON", "").strip()
    if not raw:
        raise RuntimeError("Missing YT_TOKEN_POOL_JSON secret!")
    parsed = json.loads(raw)
    return [parsed] if isinstance(parsed, dict) else parsed


def upload_to_youtube(
    mp4_path: str,
    title: str,
    description: str,
    tags: List[str],
    mode: str,
    token_pool: List[Dict[str, str]],
) -> str:
    boundary = "cloud_streamer_youtube_upload_boundary"
    final_title = title.strip()[:88]
    if mode == "short" and "#Shorts" not in final_title:
        final_title = f"{final_title} #Shorts"

    metadata = {
        "snippet": {
            "title": final_title[:100],
            "description": description,
            "tags": tags[:12],
            "categoryId": os.environ.get("YT_CATEGORY_ID", "24"),
            "defaultLanguage": "en",
            "defaultAudioLanguage": "en-US",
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
                timeout=300,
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


# ---------------------------------------------------------------------------
# Main Pipeline
# ---------------------------------------------------------------------------
def run_factory(mode: str, streamer_override: Optional[str] = None) -> int:
    token_pool = load_token_pool()
    posted_ids = load_posted_ids()

    print(f"[FACTORY] Searching viral American streamer clips (mode={mode}, min_views={MIN_VIRAL_VIEWS})...")
    clips = pick_viral_clips(mode=mode, posted_ids=posted_ids, streamer_override=streamer_override)
    if not clips:
        raise RuntimeError("No fresh viral Twitch clips found across selected American streamers.")

    with tempfile.TemporaryDirectory() as tmp:
        if mode == "short":
            chosen_clip = None
            chosen_mp4 = ""
            chosen_ass = None
            chosen_transcript = ""

            for idx, clip in enumerate(clips):
                print(f"[CANDIDATE {idx+1}/{len(clips)}] {clip['streamer_name']} — '{clip['title']}' ({clip['views']} views)")
                raw_mp4 = os.path.join(tmp, f"raw_clip_{idx}.mp4")
                if not download_twitch_clip(clip["url"], raw_mp4):
                    continue

                ass_path, full_tr, hook_tr = transcribe_clip_to_ass(raw_mp4, os.path.join(tmp, f"captions_{idx}.ass"), tmp)
                safe, reason = is_clip_safe(clip["title"], full_tr, hook_tr)
                if not safe:
                    print(f"[SAFETY SKIP] Skipping {clip['id']} ({reason})")
                    posted_ids.add(clip["id"])  # Don't re-test this clip in future runs
                    continue

                chosen_clip = clip
                chosen_mp4 = raw_mp4
                chosen_ass = ass_path
                chosen_transcript = full_tr
                break

            if not chosen_clip:
                save_posted_ids(posted_ids)
                raise RuntimeError("All candidate clips failed download or YouTube-safety checks.")

            meta = build_viral_metadata(chosen_clip["streamer_name"], chosen_clip["title"], chosen_transcript, mode="short")
            white_frame = create_white_frame_short_template(meta["frame_headline"], tmp)
            final_mp4 = os.path.join(tmp, "final_short.mp4")
            render_short_white_frame(chosen_mp4, white_frame, chosen_ass, final_mp4)

            upload_to_youtube(
                final_mp4,
                meta["yt_title"],
                meta["description"],
                meta.get("tags") or [chosen_clip["streamer_name"], "Twitch Clips", "Shorts"],
                "short",
                token_pool,
            )
            posted_ids.add(chosen_clip["id"])
            save_posted_ids(posted_ids)
        else:
            downloaded: List[Tuple[str, str]] = []
            used_ids: List[str] = []
            featured_names: List[str] = []
            for idx, clip in enumerate(clips):
                raw_mp4 = os.path.join(tmp, f"clip_{idx:02d}.mp4")
                if download_twitch_clip(clip["url"], raw_mp4):
                    downloaded.append((raw_mp4, clip["streamer_name"]))
                    used_ids.append(clip["id"])
                    if clip["streamer_name"] not in featured_names:
                        featured_names.append(clip["streamer_name"])

            if len(downloaded) < 2:
                raise RuntimeError("Fewer than 2 clips downloaded for long compilation.")

            final_mp4 = os.path.join(tmp, "final_long.mp4")
            render_long_compilation(downloaded, final_mp4, tmp)
            meta = build_viral_metadata(
                featured_names[0],
                "Weekly US Streamer Compilation",
                "",
                mode="long",
                extra_streamers=featured_names,
            )
            upload_to_youtube(
                final_mp4,
                meta["yt_title"],
                meta["description"],
                meta.get("tags") or ["Twitch Clips", "Compilation"],
                "long",
                token_pool,
            )
            for cid in used_ids:
                posted_ids.add(cid)
            save_posted_ids(posted_ids)
    return 0


def run_self_test() -> int:
    print("Running v4.1 US Streamer Clipper Self-Test (Safety Filter + Short 9:16 + Long 16:9)...")
    assert not is_clip_safe("xQc: TIMING", "just put big ass exposed titties and ass")[0]
    assert not is_clip_safe("Crazy moment", "hello world", "what the fuck is this")[0]
    assert is_clip_safe("IShowSpeed meets robot", "bro this robot just did a backflip")[0]
    test_bursts = _build_non_overlapping_bursts([(0.0, 0.25, "Yo"), (0.15, 0.30, "what"), (0.20, 0.45, "is"), (0.35, 0.55, "happening"), (0.50, 0.70, "right"), (0.65, 0.90, "now")])
    assert len(test_bursts) >= 2
    for i in range(len(test_bursts) - 1):
        assert test_bursts[i][1] < test_bursts[i + 1][0], f"Caption overlap detected: {test_bursts}"

    with tempfile.TemporaryDirectory() as tmp:
        synth_clip = os.path.join(tmp, "clip.mp4")
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-f", "lavfi", "-i", "testsrc=duration=3:size=1280x720:rate=30",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
                "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
                synth_clip,
            ],
            check=True, capture_output=True,
        )
        ass_test = os.path.join(tmp, "test.ass")
        with open(ass_test, "w", encoding="utf-8") as f:
            f.write(
                "[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n\n"
                "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
                "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, "
                "Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
                "Style: RefYellow,DejaVu Sans,54,&H0026E0FF,&H00FFFFFF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,5,2,2,60,60,735,1\n\n"
                "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
                "Dialogue: 0,0:00:00.00,0:00:02.80,RefYellow,,0,0,0,,Bro what is happening right now?!\n"
            )

        wf = create_white_frame_short_template("IShowSpeed Gets SHOCKED by Humanoid Robots!", tmp)
        out_s = os.path.join(tmp, "test_short.mp4")
        render_short_white_frame(synth_clip, wf, ass_test, out_s)
        assert os.path.exists(out_s) and os.path.getsize(out_s) > 15_000

        out_l = os.path.join(tmp, "test_long.mp4")
        render_long_compilation([(synth_clip, "Kai Cenat"), (synth_clip, "CaseOh")], out_l, tmp)
        assert os.path.exists(out_l) and os.path.getsize(out_l) > 15_000
    print("ALL v4.1 US STREAMER CLIPPER SELF-TESTS PASSED!")
    return 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
    parser = argparse.ArgumentParser(description="100% Free GitHub Cloud US Streamer Clipper v4.1")
    parser.add_argument("--mode", choices=["short", "long"], default="short")
    parser.add_argument("--streamer", type=str, default=os.environ.get("TARGET_STREAMER", ""), help="Optional Twitch login override (comma-separated)")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()
    return run_factory(mode=args.mode, streamer_override=args.streamer.strip() or None)


if __name__ == "__main__":
    sys.exit(main())
