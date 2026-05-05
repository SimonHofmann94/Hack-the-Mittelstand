# Hack the Mittelstand — Wettstar Clip-Pipeline

Hackathon-Projekt: automatisierte Pipeline zur Clip-Erstellung aus Pferderennen-Material (Video, Tracking, Renndaten).

> **Vollständiges Briefing** liegt in [`CLAUDE.md`](./CLAUDE.md) — Kontext, Architektur, Drama-Signale, Zeitplan, Pitch-Narrativ.

## Quick Start

```bash
# 1. Virtualenv anlegen
python3 -m venv .venv
source .venv/bin/activate

# 2. Dependencies installieren
pip install -r requirements.txt

# 3. Anthropic API-Key setzen
cp .env.example .env
# .env editieren und ANTHROPIC_API_KEY eintragen

# 4. Rohdaten verlinken (siehe data/README.md)
ln -s /pfad/zu/Daten data/raw
```

## Architektur (4 Layer)

```
src/event_detection/  → Layer 1: Drama-Signale aus Tracking + Audio
src/story/            → Layer 2: Claude baut Narrativ aus Events + Stammdaten
src/audience/         → Layer 3: Plattform-spezifische Cuts/Captions/Hooks
src/render/           → Layer 4: ffmpeg/MoviePy rendert finale MP4s
```

## Team-Aufteilung

| Person | Bereich | Modul |
|---|---|---|
| A | Daten & Heuristik | `src/event_detection/` |
| B | Video/Audio | `src/render/` |
| C | LLM/Story | `src/story/`, `src/audience/` |
| D | Frontend/Pitch | `demo_ui/` |

## Repo-Layout

```
.
├── CLAUDE.md             # Vollständiges Challenge-Briefing (für Claude Code + Team)
├── README.md             # Du bist hier
├── requirements.txt
├── .env.example
├── src/
│   ├── event_detection/  # Layer 1
│   ├── story/            # Layer 2
│   ├── audience/         # Layer 3
│   └── render/           # Layer 4
├── notebooks/            # Datenexploration, Drama-Signal-Validierung
├── demo_ui/              # Streamlit-Demo für Pitch
├── data/
│   ├── README.md         # Pfad-Konvention, Schema-Notes
│   └── samples/          # Kleine JSON-/CSV-Köpfe (im Repo, für Schema-Referenz)
└── tests/
```

## Daten

Rohdaten (Videos, Tracking-JSONL, CSVs — ~1 GB) liegen **nicht** im Repo.
Konvention: `data/raw/` (per `.gitignore` ausgeschlossen) → siehe [`data/README.md`](./data/README.md).
