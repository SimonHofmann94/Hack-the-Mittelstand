"""Layer 1 — Event Detection.

Detektiert dramatische Renn-Events aus Tracking-Daten und schreibt
Schema-konforme JSON-Files unter data/events/<race_id>.json.

Siehe docs/events_schema.md für den Output-Vertrag.
"""
from src.event_detection import photo_finish

__all__ = ["photo_finish"]
