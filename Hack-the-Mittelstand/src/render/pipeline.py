"""Render-Pipeline: Cuts → Concat → Aspect-Crop → Overlays → Export.

Hinweis: ffmpeg ist schneller, MoviePy ist hackathon-friendlier.
Für Sub-60s-Clips reicht beides; bei langen Streams nur Segmente extrahieren.
"""
from __future__ import annotations

from pathlib import Path

from src.audience.platforms import ClipPlan


def render(plan: ClipPlan, source_video: Path, out: Path) -> Path:
    """Rendert einen Clip nach plan-Spezifikation.

    TODO Person B:
        - ffmpeg-Cuts via -ss/-to extrahieren
        - concat (lossless wenn möglich)
        - Aspect-Crop (9:16 → center crop oder smart crop)
        - Hook-Text als drawtext-Overlay (erste 2s)
        - Caption als Burn-In oder separate SRT
        - Audio: optional Music-Bed
    """
    raise NotImplementedError("Render pipeline — Person B")
