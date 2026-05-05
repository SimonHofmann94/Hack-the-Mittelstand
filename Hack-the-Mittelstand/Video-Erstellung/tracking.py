#!/usr/bin/env python3
"""tracking.py — Smart-Crop für Social-Plattformen, kontext-/phasenbewusst.

Pipeline:
  1. analyze()           Bewegungs-Saliency pro Frame (Frame-Differencing)
                         als Fallback und für Energy-/Event-Signale.
  2. gemini_track_leader() Gemini 2.5 Pro analysiert das Video als Ganzes und
                         liefert pro Zeitstempel ein STORYTELLING-FENSTER +
                         Phase ("start" = ganzes Feld, "lead" = führendes
                         Pferd, "lead_change" = Top-2, "finish" = Lead-Gruppe).
  3. smooth()            Boxcar-Filter (~0.6s) glättet Mittelpunkt + Bbox-
                         Dimensionen → weiche Phasen-Übergänge ohne Sprünge.
  4. detect_events()     Top-N Energie-Peaks fürs Story-Mining.
  5. render()            Pro Frame wird ein an die Storytelling-Bbox
                         adaptiertes Crop-Fenster gezogen (Start zoomt aus,
                         Verfolgung zoomt rein) und auf Zielgröße skaliert.
  6. mux()               Übernimmt das Audio aus der Quelle via ffmpeg.

Zielformate (alle libx264 + AAC, +faststart):
    9:16  -> 1080x1920  (Instagram Reel / TikTok)
    1:1   -> 1080x1080  (Facebook / Square)
    16:9  -> 1920x1080  (X / YouTube / Landscape)

CLI
---
    python tracking.py
    python tracking.py path/to/clip.mp4
    python tracking.py path/to/clip.mp4 path/to/out.mp4
    python tracking.py path/to/clip.mp4 --aspect 1:1
    python tracking.py path/to/clip.mp4 --all
    python tracking.py path/to/clip.mp4 --no-ai     # nur Motion-Saliency
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

ASPECTS: dict[str, tuple[int, int, str]] = {
    "9:16": (1080, 1920, "instagram"),
    "1:1":  (1080, 1080, "square"),
    "16:9": (1920, 1080, "landscape"),
}

WORK_WIDTH = 640
DIFF_THRESHOLD = 16
MIN_BLOB_RATIO = 1e-3
SMOOTH_SEC = 0.6
EVENT_TOP_N = 3
EVENT_MIN_SEP_SEC = 0.7

GEMINI_MODEL = "gemini-2.5-pro"
GEMINI_SAMPLE_HZ = 5
GEMINI_UPLOAD_TIMEOUT_SEC = 60
GEMINI_PROMPT_VERSION = 2  # bumpen, wenn LEADER_PROMPT-Schema ändert
FRAMING_PADDING = 1.15      # 15% Luft um die Storytelling-Bbox

DEFAULT_INPUT = Path(__file__).parent / "assets" / "Clip1.MP4"


@dataclass
class TrackPoint:
    frame: int
    t: float
    cx: float
    cy: float
    energy: float
    bbox: tuple[float, float, float, float] | None = None
    phase: str | None = None


# ---------------------------------------------------------------------------
# Pass 1: Motion-Saliency (Fallback + Energy-Signal)
# ---------------------------------------------------------------------------

def analyze(video: Path) -> tuple[list[TrackPoint], dict]:
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise FileNotFoundError(video)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    W = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    H = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    ww = min(WORK_WIDTH, W)
    wh = max(2, int(round(H * ww / W)))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    min_area = max(40, int(ww * wh * MIN_BLOB_RATIO))

    points: list[TrackPoint] = []
    last_cx_w, last_cy_w = ww / 2.0, wh / 2.0
    prev = None
    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        small = cv2.resize(frame, (ww, wh), interpolation=cv2.INTER_AREA)
        gray = cv2.GaussianBlur(
            cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (5, 5), 0
        )
        cx_w, cy_w, energy = last_cx_w, last_cy_w, 0.0
        if prev is not None:
            diff = cv2.absdiff(gray, prev)
            _, mask = cv2.threshold(diff, DIFF_THRESHOLD, 255, cv2.THRESH_BINARY)
            mask = cv2.morphologyEx(mask, cv2.MORPH_DILATE, kernel)
            n_lbl, _, stats, cents = cv2.connectedComponentsWithStats(
                mask, connectivity=8
            )
            total = 0.0
            xs = ys = 0.0
            for i in range(1, n_lbl):
                a = float(stats[i, cv2.CC_STAT_AREA])
                if a < min_area:
                    continue
                xs += cents[i, 0] * a
                ys += cents[i, 1] * a
                total += a
            if total > 0:
                cx_w = xs / total
                cy_w = ys / total
                energy = min(1.0, total / (ww * wh) * 6.0)
        last_cx_w, last_cy_w = cx_w, cy_w
        prev = gray
        points.append(TrackPoint(
            idx, idx / fps,
            cx_w * (W / ww),
            cy_w * (H / wh),
            energy,
        ))
        idx += 1
    cap.release()
    return points, {"fps": fps, "width": W, "height": H, "frames": idx}


# ---------------------------------------------------------------------------
# Pass 2: Gemini Leader-Tracking
# ---------------------------------------------------------------------------

LEADER_PROMPT = """Du analysierst einen {duration:.2f}-Sekunden Pferderennen-Clip.

Aufgabe: Identifiziere für jeden Zeitstempel das STORYTELLING-FENSTER —
den Bildausschnitt mit der gerade wichtigsten Bildinformation. Die Kamera
soll diesem Fenster folgen. Das Fenster wechselt mit der Renn-Phase.

Phasen + zugehöriges Fenster (kontextabhängig, wichtig):
- "start": Boxenöffnung oder die ersten Sekunden, in denen das Feld die
  Startboxen verlässt. Hier zählt der GANZE START — keine Einzelverfolgung.
  → Fenster umschliesst das GESAMTE FELD (alle Pferde).
- "lead_change": Führungswechsel oder Top-2 sind weniger als ~1 Pferdelänge
  auseinander. → Fenster umschliesst die beiden involvierten Pferde.
- "lead": Klare Führung (>= ~1 Pferdelänge Vorsprung). Das ist der
  Standardmodus für die Mitte des Rennens.
  → Fenster nur um das FÜHRENDE Pferd.
- "finish": Letzte ~2s vor / während Ziellinien-Überquerung, insbesondere
  Photo-Finish. → Fenster umschliesst die FÜHRENDE GRUPPE (Top-2 oder -3,
  die nahe am Ziel sind).

Übergang zwischen den Phasen darf weich sein — wähle für jeden Sample die
Phase, die am Zeitpunkt t am ehrlichsten passt. Für Phase "start" muss das
Fenster spürbar grösser sein als für Phase "lead".

Liefere strikt valides JSON mit diesem Schema:
{{
  "direction": "left" oder "right",
  "samples": [
    {{"t": 0.0, "phase": "start", "box_2d": [ymin, xmin, ymax, xmax]}},
    {{"t": 0.2, "phase": "start", "box_2d": [ymin, xmin, ymax, xmax]}}
  ]
}}

- "direction": Lauf-Richtung des Feldes aus Kamera-Sicht (links oder rechts).
- "samples": ca. {sample_count} gleichmässig verteilte Zeitstempel zwischen
  t=0 und t={duration:.2f}.
- "phase": einer von "start", "lead_change", "lead", "finish".
- "box_2d": Storytelling-Fenster, normalisiert auf 0..1000,
  Reihenfolge [ymin, xmin, ymax, xmax].

Gib NUR das JSON zurück, ohne Erklärungen, ohne Markdown."""


def _load_gemini_cache(video: Path) -> dict | None:
    cache = video.with_suffix(".gemini.json")
    if not cache.exists():
        return None
    try:
        payload = json.loads(cache.read_text())
        src_mtime = video.stat().st_mtime
        same_source = abs(payload.get("source_mtime", 0) - src_mtime) < 1.0
        same_prompt = payload.get("prompt_version") == GEMINI_PROMPT_VERSION
        if same_source and same_prompt:
            return payload.get("data")
    except (json.JSONDecodeError, OSError):
        pass
    return None


def _save_gemini_cache(video: Path, data: dict) -> None:
    cache = video.with_suffix(".gemini.json")
    cache.write_text(json.dumps(
        {
            "source_mtime": video.stat().st_mtime,
            "prompt_version": GEMINI_PROMPT_VERSION,
            "data": data,
        },
        indent=2,
    ))


def gemini_track_leader(video: Path, meta: dict) -> dict:
    """Lädt Video zu Gemini hoch, fragt Leader-Trajektorie ab, cacht Antwort."""
    cached = _load_gemini_cache(video)
    if cached:
        print(f"[Gemini] Cache-Hit ({video.with_suffix('.gemini.json').name})")
        return cached

    from google import genai
    from google.genai import types

    client = genai.Client()

    print(f"[Gemini] Upload {video.name} ...")
    file = client.files.upload(file=str(video))
    waited = 0.0
    while getattr(file.state, "name", str(file.state)) == "PROCESSING":
        if waited > GEMINI_UPLOAD_TIMEOUT_SEC:
            raise TimeoutError("Gemini-Upload-Timeout")
        time.sleep(1.0)
        waited += 1.0
        file = client.files.get(name=file.name)
    state = getattr(file.state, "name", str(file.state))
    if state != "ACTIVE":
        raise RuntimeError(f"Gemini Upload-Status nicht ACTIVE: {state}")

    duration = meta["frames"] / meta["fps"]
    sample_count = max(2, int(round(duration * GEMINI_SAMPLE_HZ)))
    prompt = LEADER_PROMPT.format(duration=duration, sample_count=sample_count)

    print(f"[Gemini] {GEMINI_MODEL} analysiert {duration:.1f}s Video "
          f"({sample_count} Samples) ...")
    resp = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=[file, prompt],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.0,
        ),
    )
    raw = (resp.text or "").strip()
    if not raw:
        raise RuntimeError("Gemini lieferte leere Antwort")
    data = json.loads(raw)
    if not isinstance(data, dict) or "samples" not in data:
        raise RuntimeError(f"Gemini-Antwort hat kein 'samples'-Feld: {raw[:200]}")

    _save_gemini_cache(video, data)
    return data


def gemini_to_points(
    data: dict, meta: dict
) -> tuple[list[TrackPoint], str | None]:
    samples_raw = data.get("samples") or []
    fps = meta["fps"]
    W = meta["width"]
    H = meta["height"]
    n = meta["frames"]

    valid_phases = {"start", "lead_change", "lead", "finish"}
    parsed: list[tuple[float, float, float, list[float], str]] = []
    for s in samples_raw:
        t = s.get("t")
        box = s.get("box_2d") or s.get("bbox") or s.get("box")
        if t is None or not box or len(box) != 4:
            continue
        try:
            ymin, xmin, ymax, xmax = (float(v) for v in box)
        except (TypeError, ValueError):
            continue
        ymin, ymax = sorted((max(0.0, min(1000.0, ymin)),
                             max(0.0, min(1000.0, ymax))))
        xmin, xmax = sorted((max(0.0, min(1000.0, xmin)),
                             max(0.0, min(1000.0, xmax))))
        if xmax - xmin < 1 or ymax - ymin < 1:
            continue
        cx = (xmin + xmax) / 2 / 1000.0 * W
        cy = (ymin + ymax) / 2 / 1000.0 * H
        bbox = [
            xmin / 1000.0 * W, ymin / 1000.0 * H,
            xmax / 1000.0 * W, ymax / 1000.0 * H,
        ]
        raw_phase = s.get("phase")
        phase = raw_phase if raw_phase in valid_phases else "lead"
        parsed.append((float(t), cx, cy, bbox, phase))

    if len(parsed) < 2:
        raise ValueError(f"Gemini lieferte nur {len(parsed)} valide Samples")

    parsed.sort(key=lambda r: r[0])
    ts = np.array([r[0] for r in parsed])
    cxs = np.array([r[1] for r in parsed])
    cys = np.array([r[2] for r in parsed])
    bx0s = np.array([r[3][0] for r in parsed])
    by0s = np.array([r[3][1] for r in parsed])
    bx1s = np.array([r[3][2] for r in parsed])
    by1s = np.array([r[3][3] for r in parsed])
    phases = [r[4] for r in parsed]

    frame_t = np.arange(n) / fps
    cx_per = np.interp(frame_t, ts, cxs)
    cy_per = np.interp(frame_t, ts, cys)
    bx0_per = np.interp(frame_t, ts, bx0s)
    by0_per = np.interp(frame_t, ts, by0s)
    bx1_per = np.interp(frame_t, ts, bx1s)
    by1_per = np.interp(frame_t, ts, by1s)
    nearest = np.clip(np.searchsorted(ts, frame_t), 0, len(ts) - 1)

    points: list[TrackPoint] = []
    for i in range(n):
        idx = int(nearest[i])
        points.append(TrackPoint(
            i, float(frame_t[i]),
            float(cx_per[i]), float(cy_per[i]),
            0.0,
            (float(bx0_per[i]), float(by0_per[i]),
             float(bx1_per[i]), float(by1_per[i])),
            phases[idx],
        ))
    direction = data.get("direction") if isinstance(data.get("direction"), str) else None
    return points, direction


def merge_leader_with_motion(
    leader: list[TrackPoint], motion: list[TrackPoint]
) -> list[TrackPoint]:
    """Übernimmt Leader-cx/cy + Bbox, behält Motion-energy für Event-Detection."""
    out = []
    for lp in leader:
        e = motion[lp.frame].energy if lp.frame < len(motion) else 0.0
        out.append(TrackPoint(
            lp.frame, lp.t, lp.cx, lp.cy, e, lp.bbox, lp.phase,
        ))
    return out


# ---------------------------------------------------------------------------
# Smoothing + Events
# ---------------------------------------------------------------------------

def smooth(points: list[TrackPoint], fps: float, sec: float) -> list[TrackPoint]:
    if len(points) < 3:
        return points
    n = max(3, int(sec * fps))
    if n % 2 == 0:
        n += 1
    pad = n // 2
    k = np.ones(n) / n

    def smooth1d(arr: np.ndarray) -> np.ndarray:
        return np.convolve(np.pad(arr, pad, mode="edge"), k, mode="valid")

    cxs_s = smooth1d(np.array([p.cx for p in points], dtype=np.float64))
    cys_s = smooth1d(np.array([p.cy for p in points], dtype=np.float64))

    have_bbox = all(p.bbox is not None for p in points)
    if have_bbox:
        bx0_s = smooth1d(np.array([p.bbox[0] for p in points]))
        by0_s = smooth1d(np.array([p.bbox[1] for p in points]))
        bx1_s = smooth1d(np.array([p.bbox[2] for p in points]))
        by1_s = smooth1d(np.array([p.bbox[3] for p in points]))
        return [
            TrackPoint(
                p.frame, p.t, float(cxs_s[i]), float(cys_s[i]),
                p.energy,
                (float(bx0_s[i]), float(by0_s[i]),
                 float(bx1_s[i]), float(by1_s[i])),
                p.phase,
            )
            for i, p in enumerate(points)
        ]
    return [
        TrackPoint(p.frame, p.t, float(x), float(y), p.energy, p.bbox, p.phase)
        for p, x, y in zip(points, cxs_s, cys_s)
    ]


def detect_events(
    points: list[TrackPoint], fps: float,
    top_n: int = EVENT_TOP_N, min_sep_sec: float = EVENT_MIN_SEP_SEC,
) -> list[dict]:
    if not points:
        return []
    es = np.array([p.energy for p in points], dtype=np.float64)
    win = max(3, int(0.4 * fps))
    if win % 2 == 0:
        win += 1
    pad = win // 2
    es_s = np.convolve(np.pad(es, pad, mode="edge"), np.ones(win) / win, mode="valid")
    order = np.argsort(-es_s)
    min_sep = max(1, int(min_sep_sec * fps))
    selected: list[int] = []
    for i in order:
        i = int(i)
        if all(abs(i - s) >= min_sep for s in selected):
            selected.append(i)
            if len(selected) >= top_n:
                break
    selected.sort()
    return [
        {"t": round(points[i].t, 3), "frame": points[i].frame,
         "energy": round(float(es_s[i]), 3)}
        for i in selected
    ]


# ---------------------------------------------------------------------------
# Render + Mux
# ---------------------------------------------------------------------------

def crop_dims(W: int, H: int, tw: int, th: int) -> tuple[int, int, str | None]:
    target_ar = tw / th
    src_ar = W / H
    if abs(src_ar - target_ar) < 1e-3:
        return W, H, None
    if src_ar >= target_ar:
        ch = H
        cw = int(round(H * target_ar))
        cw -= cw % 2
        return cw, ch, "x"
    cw = W
    ch = int(round(W / target_ar))
    ch -= ch % 2
    return cw, ch, "y"


def _frame_crop(
    p: TrackPoint, W: int, H: int, base_cw: int, base_ch: int,
    target_ar: float,
) -> tuple[int, int, int, int]:
    """Aspect-konformes Crop-Fenster, das die Framing-Bbox + Padding fasst.

    base_cw/ch ist das Standard-Crop (Aspect-Anpassung der Quelle). Hat der
    Frame eine Bbox (z.B. ganzes Feld beim Start), wird das Fenster
    proportional vergrössert, bis Bbox * FRAMING_PADDING reinpasst.
    """
    cw = float(base_cw)
    ch = float(base_ch)
    if p.bbox is not None:
        bx0, by0, bx1, by1 = p.bbox
        bw = max(1.0, (bx1 - bx0) * FRAMING_PADDING)
        bh = max(1.0, (by1 - by0) * FRAMING_PADDING)
        cw = max(cw, bw, bh * target_ar)
        ch = max(ch, bh, bw / target_ar)
        if cw / ch > target_ar:
            ch = cw / target_ar
        else:
            cw = ch * target_ar
    cw = min(float(W), cw)
    ch = min(float(H), ch)
    cw_i = max(2, int(cw) - (int(cw) % 2))
    ch_i = max(2, int(ch) - (int(ch) % 2))
    x0 = int(round(p.cx - cw_i / 2))
    y0 = int(round(p.cy - ch_i / 2))
    x0 = max(0, min(W - cw_i, x0))
    y0 = max(0, min(H - ch_i, y0))
    return x0, y0, cw_i, ch_i


def render(
    video: Path, points: list[TrackPoint], meta: dict,
    out: Path, target_w: int, target_h: int,
) -> None:
    cap = cv2.VideoCapture(str(video))
    fps, W, H = meta["fps"], meta["width"], meta["height"]
    base_cw, base_ch, axis = crop_dims(W, H, target_w, target_h)
    target_ar = target_w / target_h
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(out), fourcc, fps, (target_w, target_h))
    by_frame = {p.frame: p for p in points}
    last = points[0] if points else TrackPoint(0, 0.0, W / 2, H / 2, 0.0)
    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        p = by_frame.get(idx, last)
        last = p
        if axis is None and p.bbox is None:
            crop = frame
        else:
            x0, y0, cw_i, ch_i = _frame_crop(
                p, W, H, base_cw or W, base_ch or H, target_ar,
            )
            crop = frame[y0:y0 + ch_i, x0:x0 + cw_i]
        out_frame = cv2.resize(
            crop, (target_w, target_h), interpolation=cv2.INTER_CUBIC
        )
        writer.write(out_frame)
        idx += 1
    cap.release()
    writer.release()


def mux(silent: Path, source: Path, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y",
        "-i", str(silent),
        "-i", str(source),
        "-map", "0:v:0",
        "-map", "1:a:0?",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        "-shortest",
        str(out),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr)
        raise RuntimeError("ffmpeg mux failed")


def write_tracking_json(
    points: list[TrackPoint], meta: dict, events: list[dict],
    leader_method: str, direction: str | None, path: Path,
) -> None:
    payload = {
        "source": meta,
        "direction": direction,
        "leader_method": leader_method,
        "smooth_window_sec": SMOOTH_SEC,
        "events": events,
        "frames": [
            {
                "i": p.frame, "t": round(p.t, 3),
                "cx": round(p.cx, 1), "cy": round(p.cy, 1),
                "energy": round(p.energy, 3),
                "phase": p.phase,
                "framing_bbox": (
                    [round(v, 1) for v in p.bbox] if p.bbox else None
                ),
            }
            for p in points
        ],
    }
    path.write_text(json.dumps(payload, indent=2))


# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------

def process(
    inp: Path,
    aspects: list[str],
    out_path: Path | None = None,
    use_ai: bool = True,
) -> list[Path]:
    print(f"[Analyse] {inp.name}")
    motion_points, meta = analyze(inp)
    print(
        f"          {len(motion_points)} Frames | "
        f"{meta['width']}x{meta['height']} @ {meta['fps']:.2f} fps"
    )

    leader_method = "motion_fallback"
    direction: str | None = None
    points = motion_points

    if use_ai:
        try:
            data = gemini_track_leader(inp, meta)
            leader_pts, direction = gemini_to_points(data, meta)
            points = merge_leader_with_motion(leader_pts, motion_points)
            leader_method = "gemini"
            phase_counts: dict[str, int] = {}
            for lp in leader_pts:
                key = lp.phase or "unknown"
                phase_counts[key] = phase_counts.get(key, 0) + 1
            phase_summary = " ".join(
                f"{k}={v}f" for k, v in sorted(phase_counts.items())
            )
            print(f"[Gemini] OK | direction={direction} | "
                  f"{len(data.get('samples', []))} Samples | {phase_summary}")
        except Exception as exc:
            print(f"[Gemini] Fehler: {exc} -> Fallback Motion-Saliency",
                  file=sys.stderr)

    points = smooth(points, meta["fps"], SMOOTH_SEC)
    events = detect_events(points, meta["fps"])
    if events:
        peaks = ", ".join(f"t={e['t']:.2f}s e={e['energy']:.2f}" for e in events)
        print(f"          Events: {peaks}")

    sidecar = inp.with_name(f"{inp.stem}.tracking.json")
    write_tracking_json(points, meta, events, leader_method, direction, sidecar)
    print(f"OK Tracking : {sidecar} ({leader_method})")

    outputs: list[Path] = []
    out_dir = out_path.parent if out_path else inp.parent

    with tempfile.TemporaryDirectory() as td:
        for aspect in aspects:
            tw, th, label = ASPECTS[aspect]
            if out_path and len(aspects) == 1:
                target = out_path
            else:
                target = out_dir / f"{inp.stem}_{label}.mp4"
            tmp = Path(td) / f"silent_{label}.mp4"
            print(f"[{aspect:<5}] Render -> {tw}x{th}")
            render(inp, points, meta, tmp, tw, th)
            mux(tmp, inp, target)
            print(f"          {target}")
            outputs.append(target)
    return outputs


def main() -> int:
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass

    p = argparse.ArgumentParser(
        description="Smart-Crop auf Social-Formate; folgt dem Anführer "
                    "via Gemini 2.5 Pro.",
    )
    p.add_argument("input", nargs="?", default=str(DEFAULT_INPUT))
    p.add_argument(
        "output", nargs="?", default=None,
        help="Optional. Nur sinnvoll wenn genau ein --aspect gewählt ist.",
    )
    p.add_argument(
        "--aspect", choices=list(ASPECTS.keys()), default="9:16",
        help="Ziel-Aspect-Ratio. Default 9:16 (Instagram Reel / TikTok).",
    )
    p.add_argument(
        "--all", action="store_true",
        help="Rendert alle Plattform-Formate (9:16, 1:1, 16:9) aus einem Pass.",
    )
    p.add_argument(
        "--no-ai", action="store_true",
        help="Skippt Gemini-Leader-Tracking und nutzt nur Motion-Saliency.",
    )
    args = p.parse_args()

    inp = Path(args.input)
    out = Path(args.output) if args.output else None
    aspects = list(ASPECTS.keys()) if args.all else [args.aspect]

    if not inp.exists():
        print(f"Fehler: Input nicht gefunden: {inp}", file=sys.stderr)
        return 2
    if shutil.which("ffmpeg") is None:
        print("Fehler: ffmpeg nicht im PATH.", file=sys.stderr)
        return 2
    if out and len(aspects) > 1:
        print("Hinweis: --all ignoriert den expliziten Output-Pfad.", file=sys.stderr)
        out = None

    use_ai = not args.no_ai
    if use_ai and not os.getenv("GEMINI_API_KEY"):
        print("Hinweis: GEMINI_API_KEY fehlt -> Motion-Saliency-Fallback.",
              file=sys.stderr)
        use_ai = False

    process(inp, aspects, out, use_ai=use_ai)
    return 0


if __name__ == "__main__":
    sys.exit(main())
