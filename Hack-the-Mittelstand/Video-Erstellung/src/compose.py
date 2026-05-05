"""Compose-Engine: Beats → audio-safe Cuts → animierte Captions → Crossfades → Music-Mix.

Reels-Best-Practices (recherchiert 2026):
- Hook in den ersten 1.5–3s (Pattern-Interrupt: bold Frage-Caption upfront)
- Phasen-Tags helfen dem Zuschauer, dem Geschehen zu folgen
- Smoother Übergänge (Crossfade) wirken polierter als harte Cuts
- Outcome-Reveal mit großem Text am Ende
- Hintergrundmusik bei moderater Lautstärke (Original-Audio bleibt vorne)
- Captions garantiert lesbar: bold display font, Auto-Fit auf Safe-Zone, halbtransparente Card hinter Hook/Outcome
- Cuts in Sprechpausen (audio_cut.find_safe_cut), damit der Kommentator nicht abgeschnitten wird
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from moviepy import (
    AudioFileClip,
    ColorClip,
    CompositeAudioClip,
    CompositeVideoClip,
    ImageClip,
    TextClip,
    VideoFileClip,
    concatenate_videoclips,
)
from moviepy.video.fx import CrossFadeIn, CrossFadeOut, FadeIn, FadeOut
from PIL import Image, ImageDraw, ImageFont

from . import audio_cut, tracking, veo
from .fixed_script import Step, resolve_real_clip

ASPECT_TO_SIZE = {
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
    "1:1": (1080, 1080),
}

AI_BG_COLOR = (15, 18, 30)

# Bundled Fonts (siehe assets/fonts/, gitignored, separat heruntergeladen)
ASSET_DIR = Path(__file__).parent.parent / "assets"
DISPLAY_FONT = str(ASSET_DIR / "fonts" / "Anton-Regular.ttf")    # Hook/Tag/Outcome
BODY_FONT = str(ASSET_DIR / "fonts" / "Inter-VF.ttf")            # Subtitle (variable)

# Safe-Zone für 9:16 (in normalisierten Anteilen der Canvas)
SAFE_MARGIN_X = 0.07     # 7% Padding links/rechts
STROKE_PADDING = 16      # Pixel-Puffer für schwarzen Outline-Stroke

# Caption-Größen (Auto-Fit dehnt nach unten)
HOOK_FONT_MAX = 200
HOOK_FONT_MIN = 90
PHASE_TAG_FONT_MAX = 100
PHASE_TAG_FONT_MIN = 56
SUBTITLE_FONT_MAX = 60
SUBTITLE_FONT_MIN = 40
OUTCOME_FONT_MAX = 220
OUTCOME_FONT_MIN = 110

CAPTION_CARD_ALPHA = 0.55  # halbtransparente Box hinter Hook/Outcome

# Music-Bett
MUSIC_DIR = ASSET_DIR / "music"
MUSIC_VOLUME = 0.25
ORIGINAL_AUDIO_VOLUME = 1.0


# ── Auto-Fit ────────────────────────────────────────────────────────────────

def _safe_text_width(target_w: int) -> int:
    return int(target_w * (1 - 2 * SAFE_MARGIN_X)) - 2 * STROKE_PADDING


def _fit_font_size(
    text: str, max_width: int, font_path: str,
    max_font: int, min_font: int = 24, step: int = 4,
) -> int:
    """Größte Schriftgröße, bei der `text` einzeilig in `max_width` passt."""
    for size in range(max_font, min_font - 1, -step):
        font = ImageFont.truetype(font_path, size)
        bbox = font.getbbox(text)
        if (bbox[2] - bbox[0]) <= max_width:
            return size
    return min_font


def _measure_text_height(text: str, font_path: str, font_size: int) -> int:
    """Gibt die Render-Höhe von `text` in der gewählten Größe zurück."""
    font = ImageFont.truetype(font_path, font_size)
    bbox = font.getbbox(text)
    return int(bbox[3] - bbox[1])


def _render_text_image(
    text: str,
    font_path: str,
    font_size: int,
    color: tuple[int, int, int] = (255, 255, 255),
    stroke_color: tuple[int, int, int] = (0, 0, 0),
    stroke_width: int = 0,
    padding: int = 8,
) -> np.ndarray:
    """Pillow-basierter Text-Renderer mit korrekter Höhen-Berechnung.

    Wir umgehen MoviePy 2.2.1's TextClip, weil dessen `__find_text_size` für
    Single-Line-Text zu schmale Canvas-Höhen errechnet und Glyphen wie E/L/F
    deren horizontale Bars unten beschnitten werden.

    Returns: RGBA-numpy-array (H, W, 4) mit transparentem Hintergrund.
    """
    font = ImageFont.truetype(font_path, font_size)
    # `getbbox` mit den tatsächlichen Pixeln, nicht "anchor=ls" mit Baseline-Tricks.
    # Dummy draw, um Bbox zu messen (multiline support):
    measure_img = Image.new("RGBA", (1, 1), (0, 0, 0, 0))
    measure = ImageDraw.Draw(measure_img)
    bbox = measure.multiline_textbbox(
        (0, 0), text, font=font, stroke_width=stroke_width, align="center",
    )
    text_w = int(bbox[2] - bbox[0])
    text_h = int(bbox[3] - bbox[1])
    canvas_w = int(text_w + 2 * padding + 2 * stroke_width)
    canvas_h = int(text_h + 2 * padding + 2 * stroke_width)

    img = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    # Zeichnen mit Offset, damit der bbox-left/top auf padding+stroke landet
    draw_x = int(padding + stroke_width - bbox[0])
    draw_y = int(padding + stroke_width - bbox[1])
    draw.multiline_text(
        (draw_x, draw_y),
        text,
        font=font,
        fill=color + (255,),
        stroke_width=stroke_width,
        stroke_fill=stroke_color + (255,),
        align="center",
    )
    return np.array(img)


def _make_text_clip(
    text: str,
    font_path: str,
    font_size: int,
    duration: float,
    stroke_width: int = 0,
    color: tuple[int, int, int] = (255, 255, 255),
    stroke_color: tuple[int, int, int] = (0, 0, 0),
):
    """ImageClip-Wrapper um den Pillow-gerenderten Text. Mit Alpha-Maske."""
    rgba = _render_text_image(
        text=text, font_path=font_path, font_size=font_size,
        color=color, stroke_color=stroke_color, stroke_width=stroke_width,
    )
    rgb = rgba[:, :, :3]
    alpha = rgba[:, :, 3].astype("float32") / 255.0
    clip = ImageClip(rgb).with_duration(duration)
    mask = ImageClip(alpha, is_mask=True).with_duration(duration)
    return clip.with_mask(mask)


# ── Caption-Bausteine ───────────────────────────────────────────────────────

def _wrap_text_to_lines(text: str, font_path: str, font_size: int, max_width: int) -> str:
    """Greedy word-wrap, gibt Multi-Line-Text mit \\n zurück."""
    font = ImageFont.truetype(font_path, font_size)
    words = text.split()
    if not words:
        return text
    lines: list[str] = []
    current: list[str] = []
    for word in words:
        candidate = " ".join(current + [word])
        bbox = font.getbbox(candidate)
        if (bbox[2] - bbox[0]) <= max_width or not current:
            current.append(word)
        else:
            lines.append(" ".join(current))
            current = [word]
    if current:
        lines.append(" ".join(current))
    return "\n".join(lines)


def _hook_caption(text: str, target_size: tuple[int, int], duration: float):
    """Großer Hook in den ersten ~2.5s. Single-line, Auto-Fit, mit dunkler Card."""
    if not text:
        return None
    tw, th = target_size
    max_w = _safe_text_width(tw)
    size = _fit_font_size(text, max_w, DISPLAY_FONT, HOOK_FONT_MAX, HOOK_FONT_MIN)
    visible_for = min(2.5, max(1.5, duration - 0.3))
    txt = (
        _make_text_clip(text, DISPLAY_FONT, size, visible_for, stroke_width=6)
        .with_position("center")
        .with_effects([FadeIn(0.25), FadeOut(0.4)])
    )
    return _wrap_with_card(txt, target_size, alpha=CAPTION_CARD_ALPHA, duration=visible_for)


def _phase_tag(text: str, target_size: tuple[int, int], duration: float):
    """Dezenter Phasen-Marker oben — sagt dem Zuschauer wo wir sind."""
    if not text:
        return None
    tw, th = target_size
    max_w = _safe_text_width(tw)
    upper = text.upper()
    size = _fit_font_size(upper, max_w, DISPLAY_FONT, PHASE_TAG_FONT_MAX, PHASE_TAG_FONT_MIN)
    show_dur = min(2.5, duration)
    txt = (
        _make_text_clip(upper, DISPLAY_FONT, size, show_dur, stroke_width=4)
        .with_position(("center", int(th * 0.08)))
        .with_effects([FadeIn(0.2), FadeOut(0.4)])
    )
    return txt


def _subtitle(text: str, target_size: tuple[int, int], duration: float):
    """Unten dezent — Kontext (z.B. Pferdenamen), wrap auf Wortgrenzen."""
    if not text:
        return None
    tw, th = target_size
    max_w = _safe_text_width(tw)
    size = _fit_font_size(text, max_w, BODY_FONT, SUBTITLE_FONT_MAX, SUBTITLE_FONT_MIN)
    wrapped = _wrap_text_to_lines(text, BODY_FONT, size, max_w)
    show_dur = min(3.0, duration)
    return (
        _make_text_clip(wrapped, BODY_FONT, size, show_dur, stroke_width=3)
        .with_position(("center", int(th * 0.78)))
        .with_effects([FadeIn(0.3), FadeOut(0.5)])
    )


def _outcome_reveal(text: str, target_size: tuple[int, int], duration: float):
    """Finale Reveal-Caption — riesig zentriert, hält bis Ende, mit Card."""
    if not text:
        return None
    tw, th = target_size
    max_w = _safe_text_width(tw)
    size = _fit_font_size(text, max_w, DISPLAY_FONT, OUTCOME_FONT_MAX, OUTCOME_FONT_MIN)
    visible = min(2.0, duration)
    start = max(0.0, duration - visible)
    txt = (
        _make_text_clip(text, DISPLAY_FONT, size, visible, stroke_width=8)
        .with_start(start)
        .with_position("center")
        .with_effects([FadeIn(0.3)])
    )
    return _wrap_with_card(txt, target_size, alpha=CAPTION_CARD_ALPHA, start=start, duration=visible)


def _wrap_with_card(
    text_clip,
    target_size: tuple[int, int],
    alpha: float = 0.55,
    pad: int = 28,
    start: float = 0.0,
    duration: float | None = None,
):
    """Legt eine halbtransparente schwarze Box hinter den TextClip.

    Wichtig: `start` wird auf den ÄUSSEREN Composite gesetzt — interne Layer
    (Card + Text) starten bei 0, sodass die `with_start`-Logik der äußeren
    `_decorate_with_captions`-Composite korrekt greift.
    """
    text_w, text_h = text_clip.size
    card_w = int(text_w + 2 * pad)
    card_h = int(text_h + 2 * pad)
    dur = duration if duration is not None else text_clip.duration

    card = (
        ColorClip(size=(card_w, card_h), color=(0, 0, 0))
        .with_duration(dur)
        .with_opacity(alpha)
        .with_position("center")
        .with_effects([FadeIn(0.2), FadeOut(0.3)])
    )
    inner_text = text_clip.with_start(0).with_position("center")
    wrapped = CompositeVideoClip([card, inner_text], size=target_size).with_duration(dur)
    if start > 0:
        wrapped = wrapped.with_start(start)
    return wrapped


def _decorate_with_captions(base, step: Step, target_size: tuple[int, int]):
    """Legt alle aktiven Captions des Steps über den Base-Clip."""
    overlays = [base]
    duration = base.duration

    if step.hook:
        c = _hook_caption(step.hook, target_size, duration)
        if c is not None: overlays.append(c)
    if step.phase_tag:
        c = _phase_tag(step.phase_tag, target_size, duration)
        if c is not None: overlays.append(c)
    if step.subtitle:
        c = _subtitle(step.subtitle, target_size, duration)
        if c is not None: overlays.append(c)
    if step.outcome:
        c = _outcome_reveal(step.outcome, target_size, duration)
        if c is not None: overlays.append(c)

    if len(overlays) == 1:
        return base
    return CompositeVideoClip(overlays, size=target_size).with_duration(duration)


# ── Beat-Builder ────────────────────────────────────────────────────────────

def _ai_placeholder(step: Step, target_size: tuple[int, int]):
    tw, th = target_size
    bg = ColorClip(size=target_size, color=AI_BG_COLOR, duration=step.max_duration)
    label = (
        TextClip(
            text=f"[ AI · {step.beat} ]\n(VEO3 nicht verfügbar)",
            font=DISPLAY_FONT, font_size=56,
            color="white", method="caption",
            size=(int(tw * 0.85), None), text_align="center",
        )
        .with_duration(step.max_duration)
        .with_position("center")
    )
    return CompositeVideoClip([bg, label], size=target_size).with_duration(step.max_duration)


def _resolve_beat_end(step: Step, src: Path) -> float:
    """Audio-safe Cut-Punkt für Real-Beats (sucht nahe Kommentator-Pausen)."""
    if not step.audio_safe_cut:
        return step.max_duration
    try:
        return audio_cut.find_safe_cut(src, step.max_duration)
    except Exception as exc:
        print(f"[audio_cut] {step.beat}: {exc} — using fixed max_duration")
        return step.max_duration


def _tracked_real_clip(step: Step, target_size: tuple[int, int]) -> tuple:
    src = resolve_real_clip(step.category) if step.category else None
    if src is None or not src.exists():
        raise FileNotFoundError(
            f"Kein Clip für Beat '{step.beat}' (Kategorie='{step.category}') gefunden — "
            f"Video.json prüfen oder Datei in assets/ ablegen."
        )
    safe_end = _resolve_beat_end(step, src)
    if abs(safe_end - step.max_duration) > 0.01:
        delta = safe_end - step.max_duration
        print(f"[audio_cut] {step.beat}: cut at {safe_end:.2f}s ({delta:+.2f}s vs target)")

    tw, th = target_size
    tracked_path = tracking.crop_to_instagram(
        src=src, start=0.0, end=safe_end, target_w=tw, target_h=th,
    )
    clip = VideoFileClip(str(tracked_path))
    if clip.duration > safe_end + 0.01:
        clip = clip.subclipped(0, safe_end)
    clip = _decorate_with_captions(clip, step, target_size)
    return clip, tracked_path


def _ai_clip(
    step: Step,
    target_size: tuple[int, int],
    aspect: str,
    previous_real_path: Path | None,
):
    if not step.veo_prompt:
        return _ai_placeholder(step, target_size)

    image_path: Path | None = None
    if step.condition_on_previous_last_frame and previous_real_path is not None:
        try:
            image_path = veo.extract_last_frame(previous_real_path)
        except Exception as exc:
            print(f"[veo] last-frame extraction failed for {step.beat}: {exc}")

    try:
        veo_path = veo.generate(
            prompt=step.veo_prompt, image_path=image_path, aspect=aspect,
        )
    except Exception as exc:
        print(f"[veo] generation failed for {step.beat}: {exc} — using placeholder")
        return _ai_placeholder(step, target_size)

    clip = VideoFileClip(str(veo_path))
    if clip.duration > step.max_duration:
        clip = clip.subclipped(0, step.max_duration)
    th = target_size[1]
    if clip.h != th:
        clip = clip.resized(height=th)
    return _decorate_with_captions(clip, step, target_size)


def _apply_crossfade(clip, fade: float):
    if fade <= 0:
        return clip
    return clip.with_effects([CrossFadeIn(fade), CrossFadeOut(fade)])


# ── Music-Bett ──────────────────────────────────────────────────────────────

def _find_music() -> Path | None:
    if not MUSIC_DIR.exists():
        return None
    for ext in ("*.mp3", "*.wav", "*.m4a", "*.aac"):
        for p in sorted(MUSIC_DIR.glob(ext)):
            return p
    return None


def _mix_music(timeline, duration: float):
    music_path = _find_music()
    if music_path is None:
        return timeline
    print(f"[music] mix bed: {music_path.name} @ {MUSIC_VOLUME * 100:.0f}%")
    bed = AudioFileClip(str(music_path))
    if bed.duration > duration:
        bed = bed.subclipped(0, duration)
    bed = bed.with_volume_scaled(MUSIC_VOLUME).with_effects([
        FadeIn(0.4), FadeOut(0.6),
    ])
    if timeline.audio is not None:
        original = timeline.audio.with_volume_scaled(ORIGINAL_AUDIO_VOLUME)
        mixed = CompositeAudioClip([original, bed])
    else:
        mixed = bed
    return timeline.with_audio(mixed)


# ── Top-Level ───────────────────────────────────────────────────────────────

def build_script_timeline(steps: list[Step], aspect: str = "9:16"):
    target_size = ASPECT_TO_SIZE.get(aspect, ASPECT_TO_SIZE["9:16"])
    rendered = []
    last_real_path: Path | None = None

    for step in steps:
        if step.kind == "real":
            clip, processed_path = _tracked_real_clip(step, target_size)
            last_real_path = processed_path
        elif step.kind == "ai":
            clip = _ai_clip(step, target_size, aspect, last_real_path)
        else:
            raise ValueError(f"Unknown step kind: {step.kind}")
        clip = _apply_crossfade(clip, step.crossfade_in)
        rendered.append(clip)

    overlap = max((s.crossfade_in for s in steps), default=0.0)
    if overlap > 0:
        return concatenate_videoclips(rendered, method="compose", padding=-overlap)
    return concatenate_videoclips(rendered, method="compose")


def render_script(
    steps: list[Step],
    out_path: str | Path,
    aspect: str = "9:16",
    fps: int = 25,
) -> Path:
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    timeline = build_script_timeline(steps, aspect=aspect)
    timeline = _mix_music(timeline, timeline.duration)
    timeline.write_videofile(
        str(out),
        codec="libx264",
        audio_codec="aac",
        audio_fps=48000,
        audio_bitrate="192k",
        fps=fps,
        preset="medium",
        threads=4,
    )
    return out
