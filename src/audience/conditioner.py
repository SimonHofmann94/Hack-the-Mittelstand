"""Story → ClipPlan pro Plattform (Claude + Templates)."""
from __future__ import annotations

import os

from anthropic import Anthropic

from src.audience.platforms import PROFILES, ClipPlan, Platform
from src.story.composer import Story


def condition_for(story: Story, platform: Platform, *, model: str | None = None) -> ClipPlan:
    """Baut einen plattform-spezifischen ClipPlan aus der Story.

    TODO Person C:
        - Few-shot-Examples pro Plattform
        - Hook-Generierung in 2s-Window
        - Hashtag-Strategie (DE vs EN, plattform-typisch)
    """
    profile = PROFILES[platform]
    client = Anthropic()
    model = model or os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-6")
    raise NotImplementedError("Audience conditioning — Person C")
