"""Dateipfad-Mapping race_id ↔ Tracking-Datei ↔ Video-Datei."""
from __future__ import annotations

from pathlib import Path

from src.data_index.races import DATA_ROOT, Race


def tracking_path(race: Race) -> Path:
    """Erwartete Pfad-Konvention: 'YYYY-MM-DD <BAHN> R<n>.points.ashx.json'.

    Wirft FileNotFoundError wenn nicht vorhanden.
    """
    name = f"{race.date.isoformat()} {race.track_code} R{race.number}.points.ashx.json"
    p = DATA_ROOT / name
    if not p.exists():
        raise FileNotFoundError(f"Tracking-Datei fehlt: {p}")
    return p


def video_path(race: Race) -> Path | None:
    """Sucht das Video per Fuzzy-Match auf 'R<n>' und Datum (DD.MM.YYYY).

    Video-Filenames sind inkonsistent geschnitten — Beispiel:
        'Wettstar-Pferdewetten.de - R1 Riemer Saisoneröffnung - Preis des.mp4'
    Daher Match auf Renn-Nummer + Datum, nicht exakter Filename.

    None wenn nicht gefunden — Render-Layer entscheidet, was dann passiert.
    """
    de_date = race.date.strftime("%d.%m.%Y")
    needle_num = f"R{race.number} "
    candidates = []
    for p in DATA_ROOT.glob("Wettstar*.mp4"):
        name = p.name
        if needle_num in name and de_date in name:
            candidates.append(p)
    if not candidates:
        return None
    candidates.sort(key=lambda p: len(p.name))
    return candidates[0]
