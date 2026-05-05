"""Plattform-Profile und Cut-Schema für den Render-Layer."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Platform = Literal["tiktok", "instagram", "facebook", "x"]


class PlatformProfile(BaseModel):
    platform: Platform
    duration_s: tuple[int, int]
    aspect_ratio: str
    audience: str
    style: str


PROFILES: dict[Platform, PlatformProfile] = {
    "tiktok": PlatformProfile(
        platform="tiktok",
        duration_s=(15, 25),
        aspect_ratio="9:16",
        audience="Breite Masse, jung",
        style="Hook in 2s, casual, schnelle Cuts, laut",
    ),
    "instagram": PlatformProfile(
        platform="instagram",
        duration_s=(20, 40),
        aspect_ratio="9:16",
        audience="Breite Masse",
        style="Polished, ästhetisch, Pferd/Reiter im Fokus",
    ),
    "facebook": PlatformProfile(
        platform="facebook",
        duration_s=(60, 90),
        aspect_ratio="16:9",
        audience="Insider, Stammpublikum",
        style="Nostalgie + Insider-Wissen, ruhiger Cut",
    ),
    "x": PlatformProfile(
        platform="x",
        duration_s=(30, 45),
        aspect_ratio="16:9",
        audience="International",
        style="Englisch, internationale Reiter/Stallions framen",
    ),
}


class Cut(BaseModel):
    start_s: float
    end_s: float
    label: str = ""


class ClipPlan(BaseModel):
    """Was der Render-Layer (Layer 4) ausführt."""

    platform: Platform
    aspect_ratio: str
    cuts: list[Cut]
    hook_text: str = Field(description="Erste 2s, on-screen text")
    caption: str
    hashtags: list[str] = Field(default_factory=list)
    music_mood: str = ""
