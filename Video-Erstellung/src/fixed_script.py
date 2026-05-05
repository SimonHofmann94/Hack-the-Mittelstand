"""Hartcodiertes 6-Beat-Skript für das Fotofinish-Storytelling.

Beat-Reihenfolge:
    1. Spannender Moment ohne Outcome  (real clip)
    2. Start                           (real clip)
    3. Überholmanöver                  (real clip)
    4. AI 1st-Person Überholmanöver    (VEO3 — Platzhalter solange nicht da)
    5. Zieleinlauf                     (real clip)
    6. AI 180° Kamerafahrt Fotofinish  (VEO3 — Platzhalter solange nicht da)

Reale Clips werden über `Video.json` (Schlüssel `kategorie`) aufgelöst; ist die
Datei leer oder fehlt eine Kategorie, greift ein Filename-Fallback.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

ASSET_DIR = Path(__file__).parent.parent / "assets"
VIDEO_JSON = ASSET_DIR / "Video.json"

# Filename-Fallback wenn Video.json keine Treffer liefert.
# Mapping passt zur aktuellen Video.json (Riem Race 1, Dastan):
#   Clip1 = Zieleinlauf, Clip2 = spannender Moment, Clip4 = Angriffsphase,
#   Clip7 = Start.
FALLBACK = {
    "spannender_moment": "Clip2.MP4",
    "start": "Clip7.MP4",
    "angriffsphase": "Clip4.MP4",
    "zieleinlauf": "Clip1.MP4",
}


@dataclass
class Step:
    beat: str
    kind: str  # "real" | "ai"
    category: str | None = None  # für real
    max_duration: float = 6.0
    # Storytelling-Captions (Reels-Best-Practice: Bold Hook in den ersten Sekunden,
    # dann dezente Phasen-Tags, am Ende ein Outcome-Reveal):
    hook: str = ""             # großer Text Beat 1 — Pattern-Interrupt-Frage
    phase_tag: str = ""        # dezenter Phasen-Marker oben ("DER START")
    subtitle: str = ""         # Subzeile, kontextueller Text ("Dastan vs. Four Seasons")
    outcome: str = ""          # finaler Reveal ("DASTAN GEWINNT!")
    crossfade_in: float = 0.0  # Crossfade-Dauer am Beat-Anfang (Sekunden)
    veo_prompt: str | None = None  # für ai
    condition_on_previous_last_frame: bool = False  # ai: image-to-video continuity
    # Cut-Punkt darf in einer Sprechpause des Kommentators landen (statt fix bei
    # max_duration). Nur sinnvoll für Real-Clips mit Audio-Kommentar.
    audio_safe_cut: bool = True


# Race-Metadata für Captions (aus Video.json kontext-Feldern abgeleitet).
RACE_TITLE = "Riem · Rennen 1"
WINNER_NAME = "DASTAN"
RUNNERS = "Dastan · Four Seasons · Vali"


SCRIPT: list[Step] = [
    # ── BEAT 1: HOOK ─────────────────────────────────────────────────────────
    # Reels-Best-Practice: dramatischsten Moment NICHT als Buildup, sondern
    # upfront als Pattern-Interrupt. Suspense-Clip mit Frage-Caption hält die
    # ersten 3 Sekunden Attention.
    Step(
        beat="suspense",
        kind="real",
        category="spannender_moment",
        max_duration=5.0,
        hook="WER GEWINNT?",
        phase_tag=RACE_TITLE,
        subtitle="Kopf-an-Kopf in der Schlussphase",
    ),
    # ── BEAT 2: START ───────────────────────────────────────────────────────
    Step(
        beat="start",
        kind="real",
        category="start",
        max_duration=4.0,
        phase_tag="DER START",
        subtitle=RUNNERS,
        crossfade_in=0.25,
    ),
    # ── BEAT 3: ATTACKE ────────────────────────────────────────────────────
    Step(
        beat="overtake",
        kind="real",
        category="angriffsphase",
        max_duration=6.0,
        phase_tag="ATTACKE",
        subtitle="Four Seasons greift Dastan an",
        crossfade_in=0.25,
    ),
    # ── BEAT 4: AI 1st-Person ───────────────────────────────────────────────
    Step(
        beat="ai_overtake_1p",
        kind="ai",
        max_duration=2.0,
        crossfade_in=0.2,
        condition_on_previous_last_frame=True,
        veo_prompt=(
            "Hyperrealistic, photorealistic first-person POV from the second-place "
            "rider in a horse race, charging hard down the straight to overtake the "
            "leader directly ahead, head and shoulders of the rival horse visible "
            "just in front, intense motion blur, dust kicked up by hooves, reins and "
            "horse mane in the foreground, shallow depth of field, cinematic 35mm, "
            "natural daylight, ultra realism, no captions, no text, continuous "
            "motion from the previous shot."
        ),
    ),
    # ── BEAT 5: SUSPENSE-REPRISE ────────────────────────────────────────────
    # Kurzer Rückbezug auf den Hook-Visual: nochmal das Kopf-an-Kopf-Bild,
    # bevor die Auflösung kommt — verstärkt die Spannung kurz vor dem Ziel.
    # Keine Captions (würden die im ersten Beat wiederholen), nur ein
    # Bridge-Tag, der den Übergang signalisiert.
    Step(
        beat="suspense_reprise",
        kind="real",
        category="spannender_moment",
        max_duration=2.5,
        phase_tag="GLEICH...",
        crossfade_in=0.2,
    ),
    # ── BEAT 6: ZIELEINLAUF ─────────────────────────────────────────────────
    Step(
        beat="finish",
        kind="real",
        category="zieleinlauf",
        max_duration=6.0,
        phase_tag="ZIELEINLAUF",
        crossfade_in=0.25,
    ),
    # ── BEAT 7: AI 180° + REVEAL ────────────────────────────────────────────
    Step(
        beat="ai_fotofinish_180",
        kind="ai",
        max_duration=2.5,
        crossfade_in=0.2,
        outcome=f"{WINNER_NAME} GEWINNT",
        condition_on_previous_last_frame=True,
        veo_prompt=(
            "Slow 180-degree arc camera move around the winning jockey celebrating, "
            "tight close-up framing, raised arms in a triumphant gesture, "
            "face deliberately not clearly visible — partially obscured by helmet "
            "visor, motion blur, and dust haze, identity intentionally indistinct, "
            "stadium lights bokeh in the background, hyperrealistic, photorealistic, "
            "cinematic 35mm, no captions, no text, continuous motion from the "
            "previous shot."
        ),
    ),
]


def _load_video_json() -> dict:
    if not VIDEO_JSON.exists():
        return {"clips": []}
    raw = VIDEO_JSON.read_text(encoding="utf-8").strip()
    if not raw:
        return {"clips": []}
    return json.loads(raw)


def resolve_real_clip(category: str) -> Path | None:
    """Find the first asset matching `category` in Video.json, else fallback."""
    data = _load_video_json()
    for clip in data.get("clips", []):
        if clip.get("kategorie") == category:
            return ASSET_DIR / clip["file"]
    fallback_name = FALLBACK.get(category)
    if fallback_name:
        candidate = ASSET_DIR / fallback_name
        if candidate.exists():
            return candidate
    return None
