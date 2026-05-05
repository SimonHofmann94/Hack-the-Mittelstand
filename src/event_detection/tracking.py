"""Tracking-Parser und Drama-Signale.

Eingabe: JSONL pro Rennen mit T (timestamp), I (horse-id), X/Y (GPS),
V (m/s), P (Distanz zum Ziel in m), SF (Schrittfrequenz Hz).
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd


def load_tracking(path: Path) -> pd.DataFrame:
    """Lädt eine .points.ashx.json (JSON-Array von Samples) als DataFrame."""
    with Path(path).open() as f:
        raw = json.load(f)
    df = pd.DataFrame(raw)
    df["T"] = pd.to_datetime(df["T"], utc=True)
    df = df.sort_values(["T", "I"]).reset_index(drop=True)
    return df


def field_spread(df: pd.DataFrame) -> pd.Series:
    """max(P) − min(P) pro Zeitstempel. Bunching = niedriger Spread = Engfeld."""
    return df.groupby("T")["P"].agg(lambda p: p.max() - p.min())


def lead_changes(df: pd.DataFrame) -> pd.DataFrame:
    """Wechsel des Pferds mit min(P). Liefert (T, new_leader, prev_leader)."""
    leaders = df.loc[df.groupby("T")["P"].idxmin(), ["T", "I"]].rename(columns={"I": "leader"})
    leaders["prev_leader"] = leaders["leader"].shift(1)
    return leaders[leaders["leader"] != leaders["prev_leader"]].dropna()


# TODO Person A:
#   - gap_close_rate(horse, t)
#   - accel_spike(horse, t)  # ΔV > 3 m/s in 1s
#   - final_chase(t)         # max gap_close in letzten 200m
#   - start_explosion(t)     # mittlere ΔV im Feld am Start
