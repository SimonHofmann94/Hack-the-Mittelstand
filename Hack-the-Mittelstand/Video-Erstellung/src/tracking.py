"""Smart 9:16 Crop für Instagram via Motion-Tracking (OpenCV).

Strategie:
1. Source auf Ziel-Höhe hochskalieren.
2. Pro Sample-Frame: dense optical flow (Farneback) → x-Schwerpunkt der Bewegung.
3. **Dead-Zone + Low-Pass-Filter**: Tracking-Center bewegt sich nur wenn das
   Subject signifikant aus dem aktuellen Crop driftet. Sonst Kamera steht still.
   So wirkt der Output ruhiger und der Zuschauer kann dem Geschehen folgen.
4. Trajektorie zusätzlich mit langem Boxcar-Filter glätten.
5. Pro Frame ein target_w-breites Fenster um die geglättete x-Position croppen.
6. Audio aus dem Original via ffmpeg muxen (stream-copy, bit-perfekt).

Caching der Tracking-Outputs in `cache/tracked/<hash>.mp4`.
"""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).parent.parent
CACHE_DIR = ROOT / "cache" / "tracked"

DETECT_MAX_W = 480  # Optical flow läuft auf herunterskalierten Frames

# Tracking-Glättung (Hauptstellschrauben für "Ruhe vs. Aktion"):
SAMPLE_EVERY_S = 0.5      # langsamer = ruhiger
SMOOTH_KERNEL = 13        # Boxcar-Filter-Breite (samples)
DEAD_ZONE_FRAC = 0.18     # ±18% des crop-fensters = Dead-Zone, in der Kamera still steht
TRACK_LERP = 0.18         # niedrig = träge Kamera, hoch = aggressiv


def _cache_path(src: Path, start: float, end: float | None, w: int, h: int) -> Path:
    key = f"{src.resolve()}|{start}|{end}|{w}x{h}"
    digest = hashlib.sha1(key.encode()).hexdigest()[:16]
    return CACHE_DIR / f"{src.stem}_{digest}.mp4"


def _read_small_gray(cap: cv2.VideoCapture, idx: int) -> np.ndarray | None:
    cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
    ok, frame = cap.read()
    if not ok:
        return None
    h0, w0 = frame.shape[:2]
    if w0 > DETECT_MAX_W:
        scale_d = DETECT_MAX_W / w0
        frame = cv2.resize(frame, (DETECT_MAX_W, int(h0 * scale_d)))
    return cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)


def _track_x_centers(
    cap: cv2.VideoCapture,
    fps: float,
    start_idx: int,
    end_idx: int,
    scaled_w: int,
    crop_w: int,
    sample_every_s: float = SAMPLE_EVERY_S,
) -> tuple[np.ndarray, np.ndarray]:
    """Optical-flow basiertes Tracking mit Dead-Zone + Lerp.

    Two-stage Glättung:
    1. Pro Sample wird der **rohe** Subject-Centroid aus dem Optical Flow gelesen.
    2. Der **Crop-Center** folgt dem Subject nur, wenn dieser die Dead-Zone
       (zentrale Region ±DEAD_ZONE_FRAC * crop_w) verlässt — und dann mit
       linear interpolation (lerp) statt Sprung. Resultat: ruhiges Mitschwenken.
    3. Abschließend Boxcar-Filter über die Crop-Center-Trajektorie.

    Returns (times in clip-relative seconds, x-Crop-Center in scaled_w-Pixeln).
    """
    sample_n = max(1, int(round(fps * sample_every_s)))
    times: list[float] = []
    crop_centers: list[float] = []

    cam_x = scaled_w / 2  # aktueller Crop-Center (folgt langsam)
    indices = list(range(start_idx, end_idx, sample_n))
    if len(indices) < 2:
        return np.array([0.0, 1.0]), np.array([cam_x, cam_x])

    prev_gray = _read_small_gray(cap, indices[0])
    if prev_gray is None:
        return np.array([0.0, 1.0]), np.array([cam_x, cam_x])

    times.append(0.0)
    crop_centers.append(cam_x)

    _, w_small = prev_gray.shape
    dead_zone_px = DEAD_ZONE_FRAC * crop_w

    for i in indices[1:]:
        curr_gray = _read_small_gray(cap, i)
        if curr_gray is None or curr_gray.shape != prev_gray.shape:
            prev_gray = curr_gray
            continue

        flow = cv2.calcOpticalFlowFarneback(
            prev_gray, curr_gray,
            None,
            pyr_scale=0.5, levels=3, winsize=21,
            iterations=2, poly_n=5, poly_sigma=1.1, flags=0,
        )
        mag = np.linalg.norm(flow, axis=2)

        thresh = max(1.0, np.percentile(mag, 92))
        mask = mag >= thresh
        subject_x = cam_x  # Default: keine Bewegung detektiert → Kamera bleibt
        if mask.any():
            xs_idx = np.where(mask)[1]
            cx_small = float(np.mean(xs_idx))
            subject_x = (cx_small / w_small) * scaled_w

        # Dead-Zone: nur wenn das Subject außerhalb des zentralen Bands liegt,
        # bewegt sich die Kamera — und auch dann nur um TRACK_LERP des Restwegs.
        delta = subject_x - cam_x
        if abs(delta) > dead_zone_px:
            # Nur den Anteil "über die Dead-Zone hinaus" als Ziel nehmen.
            sign = 1.0 if delta > 0 else -1.0
            target = subject_x - sign * dead_zone_px
            cam_x = cam_x + (target - cam_x) * TRACK_LERP

        times.append((i - start_idx) / fps)
        crop_centers.append(cam_x)
        prev_gray = curr_gray

    t_arr = np.array(times)
    x_arr = np.array(crop_centers)
    if len(x_arr) >= SMOOTH_KERNEL:
        kernel = np.ones(SMOOTH_KERNEL) / SMOOTH_KERNEL
        pad = SMOOTH_KERNEL // 2
        padded = np.pad(x_arr, pad, mode="edge")
        x_arr = np.convolve(padded, kernel, mode="same")[pad:-pad]
    return t_arr, x_arr


def crop_to_instagram(
    src: str | Path,
    start: float = 0.0,
    end: float | None = None,
    target_w: int = 1080,
    target_h: int = 1920,
) -> Path:
    """Erzeugt eine 9:16-Version mit person-zentriertem Crop. Cached."""
    src = Path(src)
    out = _cache_path(src, start, end, target_w, target_h)
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)

    # PASS 1: probe metadata + tracking (heavy seeking, corrupts cap state on macOS)
    cap = cv2.VideoCapture(str(src))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open {src}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    src_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    src_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    start_idx = int(round(start * fps))
    end_idx = total if end is None else min(total, int(round(end * fps)))
    n_frames = end_idx - start_idx

    scale = target_h / src_h
    scaled_w = int(round(src_w * scale))
    if scaled_w < target_w:
        scaled_w = target_w
        scale = target_w / src_w

    times, x_centers = _track_x_centers(
        cap, fps, start_idx, end_idx, scaled_w, target_w
    )
    cap.release()

    # PASS 2: linear read of subclip, write per-frame crop
    cap = cv2.VideoCapture(str(src))
    if start_idx > 0:
        cap.set(cv2.CAP_PROP_POS_FRAMES, start_idx)

    tmp = out.with_suffix(".tmp.mp4")
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(tmp), fourcc, fps, (target_w, target_h))

    for i in range(n_frames):
        ok, frame = cap.read()
        if not ok:
            break
        scaled = cv2.resize(frame, (scaled_w, target_h), interpolation=cv2.INTER_LINEAR)
        t = i / fps
        cx = float(np.interp(t, times, x_centers))
        cx = max(target_w / 2, min(scaled_w - target_w / 2, cx))
        x0 = int(cx - target_w / 2)
        crop = np.ascontiguousarray(scaled[:, x0 : x0 + target_w])
        writer.write(crop)

    writer.release()
    cap.release()

    duration = end - start if end is not None else None

    # Audio aus Original 1:1 übernehmen (stream-copy, kein Re-Encode → bit-perfekt).
    # Video muss neu codiert werden, weil OpenCV's mp4v sehr unkompatibel ist.
    mux_cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-i", str(tmp),
        "-ss", str(start),
        "-i", str(src),
    ]
    if duration is not None:
        mux_cmd += ["-t", str(duration)]
    mux_cmd += [
        "-map", "0:v:0",
        "-map", "1:a:0?",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-pix_fmt", "yuv420p",
        "-c:a", "copy",
        "-shortest",
        str(out),
    ]
    subprocess.run(mux_cmd, check=True)
    tmp.unlink(missing_ok=True)
    return out
