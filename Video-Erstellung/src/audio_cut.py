"""Audio-aware Cut-Punkte via ffmpeg `silencedetect`.

Damit Cuts nicht mitten in einen Satz des Rennkommentators fallen, suchen wir
in einem Fenster um `target_end` nach einer Stille-Phase und cutten dort.
Falls keine Stille im Suchfenster liegt, fallback auf `target_end`.

Cache pro Source-Pfad in `cache/silence/<hash>.json`, damit ffmpeg nicht bei
jedem Render neu läuft (silencedetect dekodiert das ganze Audio).
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

CACHE_DIR = Path(__file__).parent.parent / "cache" / "silence"

# Silencedetect-Parameter, kalibriert für Rennkommentar mit lauten Hintergrund-
# Galopp/Publikum-Geräuschen: -18dB ist hoch genug um Sprechpausen ZWISCHEN
# Kommentator-Phrases zu finden, ohne dass durchgehender Hintergrund-Sound die
# Detection blockiert. 0.15s = natürliche Atemzug-/Komma-Pause.
DEFAULT_NOISE_DB = -18.0
DEFAULT_MIN_SILENCE = 0.15

_SILENCE_START_RE = re.compile(r"silence_start:\s*([-\d.]+)")
_SILENCE_END_RE = re.compile(r"silence_end:\s*([-\d.]+)")


def _cache_path(src: Path, noise_db: float, min_dur: float) -> Path:
    key = f"{src.resolve()}|{src.stat().st_mtime}|{noise_db}|{min_dur}"
    digest = hashlib.sha1(key.encode()).hexdigest()[:16]
    return CACHE_DIR / f"{src.stem}_{digest}.json"


def _detect_silence_windows(
    src: Path, noise_db: float, min_dur: float,
) -> list[tuple[float, float]]:
    """ffmpeg silencedetect → Liste von (start, end) Stille-Phasen in Sekunden."""
    cmd = [
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(src),
        "-af", f"silencedetect=noise={noise_db}dB:d={min_dur}",
        "-f", "null", "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    # silencedetect schreibt nach stderr
    starts = [float(m.group(1)) for m in _SILENCE_START_RE.finditer(proc.stderr)]
    ends = [float(m.group(1)) for m in _SILENCE_END_RE.finditer(proc.stderr)]
    # Manche ffmpeg-Versionen melden einen offenen End-Wert — das letzte silence_start
    # ohne silence_end wird auf "Ende des Clips" gestreckt.
    windows = []
    for i, s in enumerate(starts):
        e = ends[i] if i < len(ends) else s + min_dur
        windows.append((max(0.0, s), e))
    return windows


def _load_or_detect(
    src: Path, noise_db: float, min_dur: float,
) -> list[tuple[float, float]]:
    cache = _cache_path(src, noise_db, min_dur)
    if cache.exists():
        try:
            return [tuple(w) for w in json.loads(cache.read_text())]
        except (json.JSONDecodeError, OSError):
            pass
    windows = _detect_silence_windows(src, noise_db, min_dur)
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(windows))
    return windows


def find_safe_cut(
    src: str | Path,
    target_end: float,
    search_before: float = 0.5,
    search_after: float = 1.8,
    min_silence_db: float = DEFAULT_NOISE_DB,
    min_silence_dur: float = DEFAULT_MIN_SILENCE,
) -> float:
    """Liefert einen Cut-Zeitpunkt nahe `target_end`, der in einer Stille liegt.

    Strategie: Im Fenster [target - search_before, target + search_after] wird
    der **silence_start** gewählt, der dem `target_end` am nächsten ist. So
    fällt der Cut in den Beginn einer Sprechpause statt mitten in einen Satz.

    Wenn keine Stille im Fenster ist (oder Audio fehlt), wird `target_end`
    selbst zurückgegeben — also Verhalten = wie vorher.
    """
    src = Path(src)
    try:
        windows = _load_or_detect(src, min_silence_db, min_silence_dur)
    except (subprocess.CalledProcessError, FileNotFoundError):
        return target_end

    if not windows:
        return target_end

    lo = target_end - search_before
    hi = target_end + search_after
    candidates = [s for s, _e in windows if lo <= s <= hi]
    if not candidates:
        return target_end

    return min(candidates, key=lambda t: abs(t - target_end))
