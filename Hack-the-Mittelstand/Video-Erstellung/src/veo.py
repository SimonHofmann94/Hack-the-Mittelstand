"""VEO3-Generierung mit Last-Frame-Conditioning + Disk-Cache.

Veo 3 generiert nativ ~8s-Clips. Wir trimmen auf die gewünschte Sub-Dauer
in `compose.py`. Hier nur: Prompt + (optional) Bild → MP4.
"""

from __future__ import annotations

import hashlib
import os
import time
from pathlib import Path

import cv2

CACHE_DIR = Path(__file__).parent.parent / "cache" / "veo"
LAST_FRAME_DIR = Path(__file__).parent.parent / "cache" / "last_frames"

DEFAULT_MODEL = "veo-3.0-fast-generate-001"


def _cache_key(prompt: str, image_bytes: bytes | None, aspect: str) -> str:
    h = hashlib.sha1()
    h.update(prompt.encode("utf-8"))
    h.update(aspect.encode("utf-8"))
    if image_bytes:
        h.update(image_bytes)
    return h.hexdigest()[:16]


def extract_last_frame(video_path: str | Path, out_path: str | Path | None = None) -> Path:
    """Speichert den letzten dekodierbaren Frame eines Videos als PNG."""
    video_path = Path(video_path)
    if out_path is None:
        LAST_FRAME_DIR.mkdir(parents=True, exist_ok=True)
        out_path = LAST_FRAME_DIR / f"{video_path.stem}_last.png"
    out_path = Path(out_path)

    cap = cv2.VideoCapture(str(video_path))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    last_frame = None
    # Iterieren ist robuster als Seek auf den letzten Index (manche Container haben kein
    # exaktes Seeking auf Keyframe-Granularität).
    cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, n - 5))
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        last_frame = frame
    cap.release()
    if last_frame is None:
        raise RuntimeError(f"Could not read last frame of {video_path}")
    cv2.imwrite(str(out_path), last_frame)
    return out_path


def generate(
    prompt: str,
    image_path: str | Path | None = None,
    aspect: str = "9:16",
    model: str = DEFAULT_MODEL,
    poll_interval: float = 8.0,
) -> Path:
    """Erzeugt (oder lädt aus Cache) einen VEO3-Clip. Wirft, wenn API_KEY fehlt."""
    from google import genai
    from google.genai import types

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY not set in environment")

    image_bytes: bytes | None = None
    mime = "image/png"
    if image_path is not None:
        p = Path(image_path)
        image_bytes = p.read_bytes()
        if p.suffix.lower() in (".jpg", ".jpeg"):
            mime = "image/jpeg"

    key = _cache_key(prompt, image_bytes, aspect)
    out = CACHE_DIR / f"{key}.mp4"
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)

    client = genai.Client(api_key=api_key)
    # `allow_all` ist auf der öffentlichen API nicht freigegeben — `allow_adult`
    # erlaubt erwachsene Personen (Reiter, Jubelnde) und reicht für unsere Prompts.
    config = types.GenerateVideosConfig(
        aspect_ratio=aspect,
        person_generation="allow_adult",
        number_of_videos=1,
    )

    kwargs: dict = {"model": model, "prompt": prompt, "config": config}
    if image_bytes is not None:
        kwargs["image"] = types.Image(image_bytes=image_bytes, mime_type=mime)

    op = client.models.generate_videos(**kwargs)

    while not op.done:
        time.sleep(poll_interval)
        op = client.operations.get(op)

    if op.error:
        raise RuntimeError(f"VEO3 generation failed: {op.error}")

    video = op.response.generated_videos[0]
    client.files.download(file=video.video)
    video.video.save(str(out))
    return out
