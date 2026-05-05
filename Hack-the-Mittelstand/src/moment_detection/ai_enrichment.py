"""Gemini-Anreicherung für Moments + Race-Narrative.

Pro Moment ein Call (description + hook), am Ende ein Call für die Renn-Reportage.
Bei jedem Fehler: stiller Fallback auf Template-Text, nie crashen.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from typing import Optional

from src.moment_detection.moment_schema import Moment

GEMINI_MODEL = "gemini-2.5-flash"
SYSTEM_PROMPT = "Du bist ein deutscher Pferderennen-Reporter."

MOMENT_SCHEMA = {
    "type": "object",
    "properties": {
        "description": {"type": "string"},
        "hook": {"type": "string"},
    },
    "required": ["description", "hook"],
}

NARRATIVE_SCHEMA = {
    "type": "object",
    "properties": {
        "narrative": {"type": "string"},
    },
    "required": ["narrative"],
}

# In-Memory-Cache, lebt nur den aktuellen Prozess
_CACHE: dict[str, dict] = {}


# ---------------------------------------------------------------------------
# Client-Setup
# ---------------------------------------------------------------------------

def _get_client():
    """Lädt google-genai lazy, damit das Modul auch ohne SDK importiert werden kann."""
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        # Optional: .env-Datei einlesen, falls vorhanden
        try:
            from dotenv import load_dotenv  # type: ignore
            load_dotenv()
            api_key = os.environ.get("GEMINI_API_KEY")
        except ImportError:
            pass
    if not api_key:
        return None
    try:
        from google import genai  # type: ignore
        return genai.Client(api_key=api_key)
    except Exception as exc:  # pragma: no cover
        print(f"[ai_enrichment] google-genai nicht verfügbar: {exc}", file=sys.stderr)
        return None


def _cache_key(prompt: str, schema_name: str) -> str:
    h = hashlib.sha256()
    h.update(schema_name.encode())
    h.update(b"\n")
    h.update(prompt.encode())
    return h.hexdigest()


def _generate_json(prompt: str, schema: dict, schema_name: str) -> Optional[dict]:
    """Ein Gemini-Call mit JSON-Schema. None bei Fehler."""
    key = _cache_key(prompt, schema_name)
    if key in _CACHE:
        return _CACHE[key]

    client = _get_client()
    if client is None:
        return None

    try:
        from google.genai import types  # type: ignore
        config = types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=schema,
            temperature=0.6,
        )
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
            config=config,
        )
        text = response.text
        if not text:
            return None
        data = json.loads(text)
        _CACHE[key] = data
        return data
    except Exception as exc:  # pragma: no cover
        print(f"[ai_enrichment] Gemini-Call gescheitert ({schema_name}): {exc}", file=sys.stderr)
        return None


# ---------------------------------------------------------------------------
# Moment-Anreicherung
# ---------------------------------------------------------------------------

def _horse_brief(horse: dict, finish_position: Optional[int]) -> dict:
    """Kompakter Pferd-Block für den Prompt."""
    identity = horse.get("identity") or {}
    entry = horse.get("entry") or {}
    tags = horse.get("narrative_tags") or []
    return {
        "name": identity.get("name"),
        "win_odds": entry.get("win_odds"),
        "finish_position": finish_position if finish_position is not None else horse.get("finish_position"),
        "narrative_tags": tags[:3],
        "rider": entry.get("rider_name"),
    }


def _build_moment_prompt(moment: Moment, backstory: dict) -> str:
    horses_by_id = {h.get("horse_id"): h for h in backstory.get("horses", [])}
    horse_blocks: list[dict] = []
    for inv in moment.involved_horses[:5]:
        full = horses_by_id.get(inv.horse_id)
        if full:
            horse_blocks.append(_horse_brief(full, inv.finish_position))
        else:
            horse_blocks.append({
                "name": inv.name,
                "finish_position": inv.finish_position,
            })

    payload = {
        "primary_type": moment.primary_type,
        "secondary_types": moment.secondary_types,
        "duration_seconds": moment.duration_seconds,
        "race_phase_hint": _phase_hint(moment),
        "score_breakdown": moment.score_breakdown,
        "involved_horses": horse_blocks,
    }
    return (
        "Du bekommst Daten zu einem Moment in einem Pferderennen.\n"
        "Schreibe genau einen deutschen Reportage-Satz (~120 Zeichen) als 'description' "
        "und einen 3-5 Wörter starken 'hook' für Social Media.\n"
        "Bleib präzise, lebendig, ohne Floskeln. Nutze Pferde-/Reiternamen wenn vorhanden.\n\n"
        "Daten:\n" + json.dumps(payload, ensure_ascii=False, indent=2)
    )


def _phase_hint(moment: Moment) -> str:
    if moment.primary_type == "start":
        return "Renn-Start"
    if moment.primary_type == "photo_finish":
        return "Photo-Finish"
    if moment.primary_type == "finish":
        return "Zieleinlauf"
    if moment.start_seconds < 30:
        return "Anfangsphase"
    if moment.start_seconds < 90:
        return "Mittelphase"
    return "Schlussphase"


def enrich_moment(moment: Moment, backstory: dict) -> Moment:
    """Setzt ai_description und ai_hook am Moment. Mutiert in-place."""
    prompt = _build_moment_prompt(moment, backstory)
    result = _generate_json(prompt, MOMENT_SCHEMA, "moment")

    if result and "description" in result and "hook" in result:
        moment.ai_description = str(result["description"]).strip()
        moment.ai_hook = str(result["hook"]).strip()
        moment.ai_fallback_used = False
    else:
        moment.ai_description = _fallback_description(moment)
        moment.ai_hook = _fallback_hook(moment)
        moment.ai_fallback_used = True
    return moment


def enrich_moments(moments: list[Moment], backstory: dict) -> list[Moment]:
    for m in moments:
        enrich_moment(m, backstory)
    return moments


def _fallback_description(m: Moment) -> str:
    names = [h.name for h in m.involved_horses[:3] if h.name]
    label = {
        "start": "Start",
        "finish": "Zieleinlauf",
        "photo_finish": "Photo-Finish",
        "pass": "Rangwechsel",
        "closing_run": "Aufholjagd",
    }.get(m.primary_type, m.primary_type)
    if names:
        return f"{label} mit {', '.join(names)}"
    return label


def _fallback_hook(m: Moment) -> str:
    return {
        "start": "Es geht los",
        "finish": "Zieleinlauf",
        "photo_finish": "Photo-Finish im Ziel",
        "pass": "Wachwechsel im Feld",
        "closing_run": "Späte Aufholjagd",
    }.get(m.primary_type, m.primary_type)


# ---------------------------------------------------------------------------
# Race-Narrative
# ---------------------------------------------------------------------------

def _backstory_top3(backstory: dict) -> list[dict]:
    """Top-3-Pferde kompakt für die Reportage."""
    horses = backstory.get("horses", [])
    sorted_h = sorted(
        horses,
        key=lambda h: h.get("finish_position") if h.get("finish_position") is not None else 99,
    )
    out: list[dict] = []
    for h in sorted_h[:3]:
        identity = h.get("identity") or {}
        entry = h.get("entry") or {}
        out.append({
            "finish_position": h.get("finish_position"),
            "name": identity.get("name"),
            "rider": entry.get("rider_name"),
            "win_odds": entry.get("win_odds"),
            "age": identity.get("age"),
            "narrative_tags": (h.get("narrative_tags") or [])[:3],
        })
    return out


def generate_race_narrative(
    moments: list[Moment],
    backstory: dict,
) -> tuple[str, bool]:
    """Liefert (narrative_text, fallback_used)."""
    chronological = sorted(moments, key=lambda m: m.start_seconds)
    moment_briefs = [
        {
            "primary_type": m.primary_type,
            "start_seconds": m.start_seconds,
            "ai_description": m.ai_description,
            "horses": [h.name for h in m.involved_horses if h.name][:3],
        }
        for m in chronological
    ]

    payload = {
        "race_meta": backstory.get("race_meta") or {},
        "top3_horses": _backstory_top3(backstory),
        "moments_chronological": moment_briefs,
        "race_storylines": backstory.get("race_storylines") or [],
    }

    prompt = (
        "Du bekommst Renn-Metadaten, Top-3 Pferde und alle relevanten Moments "
        "in chronologischer Reihenfolge.\n"
        "Schreibe 2–3 zusammenhängende Absätze deutsche Renn-Reportage als "
        "JSON-Feld 'narrative'.\n"
        "Erzähle den Bogen — Start, Schlüsselszenen, Zieleinlauf — als laufenden "
        "Text, KEINE Aufzählung, KEINE Zwischenüberschriften, KEINE Liste.\n"
        "Verwende Namen der Pferde und Reiter, mache es lebendig, knackig.\n\n"
        "Daten:\n" + json.dumps(payload, ensure_ascii=False, indent=2)
    )

    result = _generate_json(prompt, NARRATIVE_SCHEMA, "narrative")
    if result and "narrative" in result:
        return str(result["narrative"]).strip(), False
    return "", True
