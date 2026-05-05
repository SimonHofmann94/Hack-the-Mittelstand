# Wettstar Clip-Pipeline — Hack the Mittelstand

MVP einer Pipeline, die aus Pferderenn-Rohdaten (Tracking, Renndaten, Stammdaten, Video) automatisch
**dramaturgisch interessante Momente** findet, sie mit **Story-Kontext** anreichert und in **plattform-spezifische
Clip-Briefings** überführt.

> **Hackathon-Kontext (7h, 4 Personen):** Bewusst zweigeteilt in zwei separate Workflows, die in der
> verbleibenden Zeit **noch nicht integriert** wurden:
> - **Workflow A — Analyse & Moment-Findung** (Top-Level-Projekt): läuft end-to-end, JSON-Outputs für
>   alle 14 Rennen liegen im Repo.
> - **Workflow B — Video-Erstellung** ([`Video-Erstellung/`](./Video-Erstellung/)): eigenständiges
>   Sub-Projekt mit fertiger 7-Beat-Render-Pipeline (Veo-3-AI-Generation + MoviePy-Compose). Liest aktuell
>   aus einer hand-gepflegten `assets/Video.json` — Verheiratung mit den Moment-JSONs aus Workflow A
>   ist offen.
>
> Siehe [Status](#status--was-läuft-was-nicht).

Das vollständige Briefing (Challenge, Architektur, Drama-Signale, Pitch-Narrativ) liegt in [`CLAUDE.md`](./CLAUDE.md).

---

## Für Judges — Schnellster Weg zum Ausprobieren

**Du brauchst keine Rohdaten und keinen Setup, um die Ergebnisse zu sehen.** Die Pipeline-Outputs für alle
14 Rennen sind im Repo committet:

| Pfad | Inhalt | Schritt der Pipeline |
|---|---|---|
| [`data/backstory/<race_id>.json`](./data/backstory/) | Pro Rennen: Story-Kontext (Pferde, Reiter, Form, Quoten, Vorgeschichten) aus den CSV-Stammdaten | Layer 2 — Story |
| [`data/events/<race_id>.json`](./data/events/) | Detektierte Drama-Events aus Tracking (z.B. Photo-Finishes mit Δt) | Layer 1 — Event Detection |
| [`data/moments/<race_id>.json`](./data/moments/) | **Finales Output:** scored Clip-Momente + Race-Narrative + Hooks (mit Gemini angereichert) | Layer 1 + 2 + AI |
| [`data/briefings/2655216.json`](./data/briefings/) | Beispiel-Briefing (Backstory + Events kombiniert für Layer 3) | Brücke zu Audience-Layer |

**Empfehlung zum Reinschauen:** [`data/moments/2652576.json`](./data/moments/2652576.json) — München R1, klassisches
Photo-Finish (Dastan vs. Four Seasons, 0,081 s Vorsprung), enthält das vom Modell erzeugte Race-Narrative
sowie scored & gehookte Clip-Momente.

---

## Setup (nur nötig, wenn du selbst Pipelines re-runnen willst)

### 1. Environment

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. API-Keys

```bash
cp .env.example .env
# .env editieren:
#   ANTHROPIC_API_KEY=...   (Story-Layer, optional)
#   GEMINI_API_KEY=...      (Moment-Anreicherung, optional — fällt auf Templates zurück)
```

### 3. Rohdaten verlinken

Rohdaten (~1 GB Video + Tracking-JSONLs + CSVs) liegen **nicht** im Repo. Sie müssen unter `data/raw/`
verfügbar gemacht werden — entweder direkt oder per Symlink:

```bash
ln -s /pfad/zu/Daten data/raw
./scripts/setup_data_links.sh    # legt Symlinks für CSV-Snapshots an
```

Erwartete Dateien siehe [`data/README.md`](./data/README.md).

---

## Workflow A — Analyse & Moment-Findung (läuft)

Das ist der Teil, der für die Demo zählt: Aus reinen Daten → JSON-Beschreibung dramaturgisch interessanter
Momente, ready für ein Schnitt-Briefing.

```bash
# Drama-Events (Photo-Finish-Detector) für alle 14 Rennen
python -m src.event_detection.run
#   → data/events/<race_id>.json

# Moment-Detection + Story-Anreicherung (Backstory wird automatisch erzeugt, falls fehlend)
python -m src.moment_detection.run                  # alle 14 Rennen, Template-Mode
python -m src.moment_detection.run --ai             # alle 14 Rennen, mit Gemini-Anreicherung
python -m src.moment_detection.run 2652576 --ai     # einzelnes Rennen
#   → data/backstory/<race_id>.json
#   → data/moments/<race_id>.json

# Optional: Backstory + Events zu einem Clip-Briefing mergen
python -m src.story.clip_briefing 2655216
```

Was passiert dabei:

1. **Layer 1 — Event Detection** ([`src/event_detection/`](./src/event_detection/)):
   Heuristiken auf Tracking-JSONL (1 Hz, cm-genau). Aktuell implementiert: Photo-Finish-Detector
   (`Δt zwischen Top-2 ≤ 0.15 s`).
2. **Layer 2 — Story** ([`src/story/`](./src/story/)):
   `backstory_builder.py` joint Renndaten + Stammdaten + historische Performances zu einem `BackstoryPackage`
   (Pferd-Identität, Form, Quoten, Vorgeschichten, Spezialisten-Stats).
3. **Moment-Detector** ([`src/moment_detection/`](./src/moment_detection/)):
   Scored Clip-Kandidaten (Überholmanöver, Schlussabschnitt, Photo-Finishes), reichert mit
   Gemini Hooks und Beschreibungen an, generiert das Race-Narrative.

---

## Workflow B — Video-Erstellung (separates Sub-Projekt)

Liegt eigenständig in [`Video-Erstellung/`](./Video-Erstellung/) — eigene `pyproject.toml`, eigene `.env`,
eigene Dependencies. Bewusst entkoppelt: ein 7-Beat-Storytelling-Skript für ein konkretes Showcase-Rennen
(Riem R1, Dastan-Sieg), das einen **Instagram-fertigen 9:16-Highlight-Clip** baut.

**Beat-Struktur (fest):** Suspense → Start → Überholmanöver → AI-1st-Person → Suspense-Reprise →
Zieleinlauf → AI-180°-Outcome-Reveal. Reale Beats kommen aus vorgeschnittenen Quellclips, AI-Beats werden
mit **Veo 3 image-to-video** generiert (conditioned auf den letzten Frame des vorigen Beats — Continuity).

```bash
cd Video-Erstellung/
python3 -m venv .venv && source .venv/bin/activate
pip install -e .

cp .env.example .env
# .env: GEMINI_API_KEY=...   (für Veo 3; ohne Key fallen AI-Beats auf Platzhalter zurück)

fotofinish plan-script        # zeigt das aufgelöste 7-Beat-Skript ohne zu rendern
fotofinish render-script      # rendert nach output/fotofinish_script.mp4 (9:16)
fotofinish render-script --aspect 16:9
```

Beteiligte Module (alle in [`Video-Erstellung/src/`](./Video-Erstellung/src/)):
- `fixed_script.py` — 7-Beat-Konstanten + Captions + Crossfades + audio-safe Cutting
- `tracking.py` — motion-tracked 9:16-Crop (Optical Flow, Dead-Zone + Lerp + Boxcar)
- `audio_cut.py` — `ffmpeg silencedetect`-Wrapper, schneidet in Kommentator-Pausen statt mid-sentence
- `veo.py` — Veo-3-Client mit persistentem Cache, image-to-video conditioning
- `compose.py` — MoviePy-Compose mit eigenem Pillow-Text-Renderer (umgeht den MoviePy-2.2.1-TextClip-Bug)

**Quellmaterial:** [`Video-Erstellung/assets/Video.json`](./Video-Erstellung/assets/Video.json) mappt 7
Clip-Dateien (`Clip1.MP4`–`Clip7.MP4`, *gitignored*) auf Beat-Kategorien. Die Source-Clips liegen nicht im
Repo — wer rendern will, braucht sie unter `Video-Erstellung/assets/`.

**Was noch offen ist:** Workflow A (Moment-Detector liefert `data/moments/<race_id>.json` mit Cuts und
Hooks) und Workflow B (erwartet hand-gepflegte `Video.json` mit fertig geschnittenen Quellclips) sind
**noch nicht verheiratet**. Der Adapter würde Moments → Source-Cuts mappen, war im Zeitfenster nicht drin.

---

## Tests

```bash
pytest                          # alle Tests
pytest tests/test_smoke.py      # Imports & Konstanten
pytest tests/test_photo_finish.py
pytest tests/test_backstory.py
pytest tests/test_clip_briefing.py
```

Die Tests laufen mit Fixtures aus [`tests/fixtures/`](./tests/fixtures/) — keine Rohdaten nötig.

---

## Repo-Layout

```
.
├── CLAUDE.md                 # Vollständiges Challenge-Briefing
├── README.md                 # Du bist hier
├── requirements.txt
├── .env.example
├── scripts/
│   └── setup_data_links.sh   # CSV-Symlinks
├── src/                      # Workflow A — Analyse & Moment-Findung
│   ├── data_index/           # Rohdaten-Loader (Races, Tracking-IO, Pfade)
│   ├── event_detection/      # Layer 1 — Drama-Signale (Photo-Finish u.a.)
│   ├── story/                # Layer 2 — Backstory + Clip-Briefing
│   ├── moment_detection/     # Scored Moments + Gemini-Anreicherung
│   ├── audience/             # Plattform-Profile (Scaffold, ungenutzt)
│   └── render/               # Stub aus erster Architektur-Skizze (ungenutzt)
├── Video-Erstellung/         # Workflow B — eigenständiges Render-Sub-Projekt
│   ├── pyproject.toml        # eigene Dependencies (MoviePy, ffmpeg, Veo 3)
│   ├── src/                  # fixed_script · tracking · audio_cut · veo · compose · cli
│   └── assets/Video.json     # Clip-Datei → Beat-Kategorie Mapping
├── data/
│   ├── README.md             # Pfad-Konvention für data/raw/
│   ├── backstory/            # Outputs Layer 2  (committed, 14 Rennen)
│   ├── events/               # Outputs Layer 1  (committed, 14 Rennen)
│   ├── moments/              # Finale Outputs   (committed, 14 Rennen)
│   ├── briefings/            # Beispiel-Merge   (1 Rennen)
│   └── samples/              # Schema-Köpfe von CSV/JSON
├── docs/
│   └── events_schema.md      # Schema von data/events/*.json
├── notebooks/                # Datenexploration
├── demo_ui/                  # Streamlit-Stub fürs Pitch-UI
└── tests/
```

---

## Status — was läuft, was nicht

✅ **Workflow A — Analyse:**
- Tracking-Parser, Race-Index, Pfad-Auflösung über zwei Renntage (München, Düsseldorf, je 7 Rennen)
- Photo-Finish-Detector, validiert auf 14 echten Rennen
- Backstory-Builder (Pferd × Form × Stammdaten × historische Starts)
- Moment-Detector mit Scoring + Gemini-Anreicherung (Race-Narrative, Hooks, Descriptions)
- Test-Suite läuft ohne Rohdaten (Fixtures-basiert)

✅ **Workflow B — Video-Erstellung:**
- 7-Beat-Skript mit Captions, Crossfades, audio-safe Cutting
- Veo-3-Integration (image-to-video, conditioned auf vorigen Last-Frame)
- Motion-tracked 9:16-Crop, Multi-Aspect-Output (9:16 / 16:9 / 1:1)
- Eigener Pillow-Text-Renderer (umgeht MoviePy-2.2.1-TextClip-Bug)

🚧 **MVP / nicht fertig:**
- **Verheiratung A ↔ B**: Moment-JSONs → `Video.json`-Adapter fehlt; Workflow B nutzt aktuell
  hand-gepflegtes Mapping
- Audience-Conditioning für mehrere Plattformen (TikTok / IG Reels / Facebook / X) mit unterschiedlichen
  Hooks und Cuts pro Zielgruppe
- Weitere Drama-Signale (Lead-Change, Gap-Close-Rate, Surprise-Score, Odds-Volatility) — geplant in
  [CLAUDE.md §6](./CLAUDE.md), nicht implementiert
- Demo-UI ([`demo_ui/app.py`](./demo_ui/app.py)): Streamlit-Stub ohne Inhalte

📅 **Daten-Sync:** Düsseldorf 25.04. ist der saubere End-to-End-Renntag (Tracking + CSV + Video alle
vorhanden). München 19.04. hat Tracking + Video, CSV-Match teilweise. Siehe [`data/README.md`](./data/README.md).
