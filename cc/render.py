"""Renderer: turns a draft into a 1080x1920 text-slideshow MP4 with FFmpeg. Free, no AI video.

Add a trending sound in the TikTok or Instagram app when you post; YouTube copies stay silent.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
PALETTES = {  # tone gene -> (top colour, bottom colour, text colour)
    "deadpan": ((20, 20, 20), (55, 55, 55), (255, 255, 255)),
    "hype": ((255, 70, 70), (255, 170, 0), (255, 255, 255)),
    "cozy": ((250, 235, 215), (225, 190, 160), (60, 40, 30)),
    "matter-of-fact": ((235, 240, 245), (200, 210, 225), (25, 30, 40)),
}
FONT_PATHS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]


def _font(size: int):
    for p in FONT_PATHS:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size=size)


def _frame(text: str, tone: str, idx: int, total: int) -> Image.Image:
    top, bottom, ink = PALETTES.get(tone, PALETTES["deadpan"])
    img = Image.new("RGB", (W, H), top)
    d = ImageDraw.Draw(img)
    for y in range(H):  # vertical gradient
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(top, bottom)))
    size = 96 if idx == 0 else 78
    font = _font(size)
    lines = textwrap.wrap(text, width=16 if idx == 0 else 20) or [""]
    line_h = int(size * 1.25)
    y = (H - line_h * len(lines)) // 2
    for line in lines:
        w = d.textlength(line, font=font)
        d.text(((W - w) / 2, y), line, font=font, fill=ink,
               stroke_width=4 if idx == 0 else 0, stroke_fill=(0, 0, 0) if sum(ink) > 380 else (255, 255, 255))
        y += line_h
    # progress dots keep people watching to the end
    for i in range(total):
        cx = W / 2 + (i - (total - 1) / 2) * 40
        d.ellipse([cx - 8, H - 200 - 8, cx + 8, H - 200 + 8], fill=ink if i <= idx else (150, 150, 150))
    return img


def render(slides: list[str], tone: str, seconds: float, out: Path) -> Path:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg is not installed")
    out.parent.mkdir(parents=True, exist_ok=True)
    per = max(1.2, seconds / max(len(slides), 1))
    with tempfile.TemporaryDirectory() as tmp:
        tmpd = Path(tmp)
        listing = []
        for i, s in enumerate(slides):
            p = tmpd / f"{i:02d}.png"
            _frame(s, tone, i, len(slides)).save(p)
            listing.append(f"file '{p}'\nduration {per:.2f}")
        listing.append(f"file '{tmpd / f'{len(slides) - 1:02d}.png'}'")  # concat demuxer needs the last frame twice
        (tmpd / "list.txt").write_text("\n".join(listing))
        cmd = [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "concat", "-safe", "0", "-i", str(tmpd / "list.txt"),
            "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
            "-vf", "fps=30,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-c:a", "aac", "-shortest", "-movflags", "+faststart", str(out),
        ]
        subprocess.run(cmd, check=True)
    return out
