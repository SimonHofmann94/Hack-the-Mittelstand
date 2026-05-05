# Wettstar Hackathon — Challenge Brief & Working Notes

> Bootstrap-Dokument für das Team. Stand: Hackathon-Tag, ~7h Zeit, 4-köpfiges Team.
> Soll als `CLAUDE.md` ins Repo, damit Claude Code beim Start automatisch den Kontext hat.

---

## 1. Der Challenge-Geber: Wettstar

Technischer Dienstleister für Pferderennbahnen. Stack:
- Rennbahn-Infrastruktur und Terminals
- Online-Schnittstellen für Wetten
- Live-Streaming der Pferderennen
- Tracking-System auf der Rennbahn (cm-genau, 1 Hz, wird in TV-Übertragung genutzt)

**Wettmodell**: Pari-Mutuel (wie Lotto). Alle Einsätze gehen in einen Pot, 20% Kosten/Marge werden abgezogen, Rest geht an die Gewinner. Pot ist offen bis Rennstart, Quoten ändern sich kontinuierlich je nach Einstiegsverhalten. Es gibt verschiedene Wettarten (Siegeswette, Platzwette, Kombiwetten etc.).

## 2. Das eigentliche Problem (Imagewechsel)

**Stated Problem**: Manuelle Clip-Produktion ist zu aufwendig. Wettstar will eine Pipeline, die automatisch interessantes Material erkennt, Clips schneidet und veröffentlicht.

**Strategic Problem dahinter**: Imagewechsel.
- Aktuelles Image: "Ich verzocke mein Geld" (Schmuddelecke)
- Ziel-Image: "Ich habe Spaß mit meinen Freunden auf der Rennbahn"
- Beobachtung: Leute kommen gerne auf die Rennbahn, wetten aber zu wenig
- Mehr Reichweite & neue Zielgruppen über Social Media

**Aktuelle Audience (das, von dem sie weg wollen)**:
- 76% männlich
- Auf YouTube: 56% > 55 Jahre alt
- Wenig junge Familien als wettende Kundschaft

## 3. Verfügbare Daten

| Quelle | Inhalt | Status |
|---|---|---|
| Video-Clips | Vergangene Rennen, einzelne Cuts | Verfügbar |
| Live-Streams | Komplette Tagesstreams | Verfügbar |
| **2 aufbereitete Renntage** | Vollständig synchronisiert (?) | Verfügbar |
| Renndaten | CSV: race, runner, rider, horse_performance | Verfügbar |
| Tracking-Rohdaten | JSONL pro Rennen, 1 Hz, cm-genau | Verfügbar |

### ⚠️ Zentrales Sync-Issue im Sample

Das Tracking-Sample (`2026-04-19_MUN_R1_points_ashx.json`) ist von **Munich, 19. April**.
Die CSV-Renndaten sind von **Düsseldorf, 25. April** (7 Rennen, ID 2655215–2655221).
→ **Komplett unterschiedliche Renntage.** Für End-to-End-Demo zwingend mit Wettstar klären, dass Tracking + Renndaten + Video für **dasselbe Rennen** vorliegen. Idealerweise einen der "2 aufbereiteten Renntage" nehmen.

### Schema-Highlights (signal-reiche Felder)

**`tracking JSONL`** — pro Zeile ein Sample:
```json
{"T":"2026-04-19T09:02:07.0Z","I":"MU20260419110001","X":11.6748059,"Y":48.1493839,"V":0.40,"P":2200.0,"SF":null}
```
- `T` Timestamp (1 Hz)
- `I` Pferd-ID, race-day-spezifisch (`MU` = Munich, Datum, lfd. Nr.)
- `X` / `Y` GPS (Längengrad / Breitengrad)
- `V` Geschwindigkeit in m/s (Galopp-Maximum bei ~18 m/s ≈ 65 km/h)
- `P` **Distanz zum Ziel in Metern**, zählt von Renndistanz auf 0 runter ← Killer-Feld
- `SF` Schrittfrequenz in Hz (~2.0–2.5 im Galopp), ~80% der Samples

**`race.csv`** — 60 Spalten, davon relevant:
- `winpoolsize`, `plcpoolsize` → Pot-Größe (Drama-Verstärker)
- `tendency` → "Tendenzreihe: 1,2,4,6,7,3,9,10,5,8" (vorhergesagte Reihenfolge → Surprise-Signal)
- `finishtime`, `class`, `trackcondition`, `distance`, `purse`

**`runner.csv`** — 53 Spalten, davon Killer-Felder:
- `winodd`, `winodd2`, `winodd3`, `winodd4` mit Zeitstempeln → Quoten-Zeitreihe ~5 Min vor Start
- `finishorder`, `finishtext` ("kurzer Kopf", "1 1/2 Längen", "nk") → Drama-Vokabular
- `shortperformance` ("9 - 4") → Recent Form für Comeback-Stories
- `jockeycolour` → Visuelle Pferd-Identifikation in Video-Frames
- `startbox`, `prognr`, `horse_id`, `rider_id`

**`horse_performance.csv`** — 1008 historische Starts. Pro Pferd: Datum, Bahn, Distanz, Platz, Quote, Jockey, Preisgeld, Konkurrenten ("Louvre - World Vision - Freigeist"). **Story-Mining-Treibstoff.**

**`rider.csv`** — Trivial: 34 Reiter mit Name + Land. Nur zum Joinen.

## 4. Strategischer Ansatz

Zwei Pfeiler, vom Challenge-Geber positiv aufgenommen:

### A) Audience-Conditioned Clipping
Gleiche Rohdaten → unterschiedliche Cuts pro Plattform und Zielgruppe.
Adressiert das Image-Problem direkt: nicht "ein Clip für alle", sondern "die richtige Story für die richtige Audience".

| Plattform | Zielgruppe | Format | Stil |
|---|---|---|---|
| **TikTok** | Breite Masse, jung | 15–25s, 9:16 | Hook in 2s, casual, schnelle Cuts, laut |
| **Instagram Reels** | Breite Masse | 20–40s, 9:16 | Polished, ästhetisch, Pferd/Reiter im Fokus |
| **Facebook** | Insider, Stammpublikum | 60–90s, 16:9 oder 1:1 | Nostalgie + Insider-Wissen, ruhiger Cut |
| **X (Twitter)** | International | 30–45s, 16:9 | Englisch, internationale Reiter/Stallions framen |

### B) Story Mining
Aus Stammdaten + Renndaten + Tracking Narrative bauen, dann Video drumherum schneiden:
- "Underdog gewinnt nach drei Niederlagen"
- "Comeback eines Reiters"
- "Photo-Finish in den letzten 5 Sekunden"
- "Favoritenstürz: Tippreihe vs. Realität"

**Story Mining liefert das WAS, Audience Conditioning das WIE.**

## 5. Architektur (4 Layer, bewusst simpel für 7h)

```
┌──────────────────────────────────────────────────────────┐
│ Layer 1: EVENT DETECTION (Heuristisch, kein ML-Training) │
│   Input: tracking JSONL + audio + odds                   │
│   Output: List[(timestamp, event_type, intensity)]       │
└──────────────────────────────────────────────────────────┘
                            ↓
┌──────────────────────────────────────────────────────────┐
│ Layer 2: STORY COMPOSITION (Claude API)                  │
│   Input: Events + horse_performance + race metadata      │
│   Output: {type, protagonist, arc, key_moments[]}        │
└──────────────────────────────────────────────────────────┘
                            ↓
┌──────────────────────────────────────────────────────────┐
│ Layer 3: AUDIENCE CONDITIONING (Claude + Templates)      │
│   Input: Story + Plattform                               │
│   Output: {caption, hook, cuts[], hashtags, aspect}      │
└──────────────────────────────────────────────────────────┘
                            ↓
┌──────────────────────────────────────────────────────────┐
│ Layer 4: RENDER (ffmpeg / MoviePy)                       │
│   Input: Cut-Anweisungen + Video                         │
│   Output: Plattform-fertige MP4-Dateien                  │
└──────────────────────────────────────────────────────────┘
```

## 6. Drama-Signale (alles aus Pandas, keine ML)

Berechnet aus reinem Tracking — keine Labels, kein Training nötig.

| Signal | Berechnung | Clip-Trigger |
|---|---|---|
| `field_spread(t)` | max(P) − min(P) zur Zeit t | Bunching = Engfeld-Spannung |
| `lead_change(t)` | Wechsel des Pferds mit min(P) | "Überraschung an der Spitze" |
| `gap_close_rate(horse, t)` | Δ(gap_to_leader) pro Sekunde | "X holt 5m auf in 2 Sekunden" |
| `accel_spike(horse, t)` | ΔV > 3 m/s in 1s | Sprint-Antritt, Endspurt |
| `final_chase(t)` | max gap_close in letzten 200m | Klassische Underdog-Aufholjagd |
| `surprise_score(race)` | Spearman(actual, tendency) | Tippreihe vs. Realität — Underdog-Sieg |
| `odds_volatility(horse)` | std(winodd_history) | Markt war unsicher → mehr Drama |
| `start_explosion(t)` | Mittlere ΔV im Feld bei Rennstart | Klassisches Eröffnungs-Bild |

### Validierung am Munich-R1-Sample

Aus dem Tracking allein automatisch extrahierter Story-Bogen:

- **t+0–10s**: Startboxen, alle V<3 m/s
- **t+11s**: Explosivstart — alle Pferde +4 bis +5 m/s in einer Sekunde (Beschleunigungs-Spike)
- **t+16s**: Erster Führungswechsel, **#002 übernimmt von #001**
- **t+30s bis t+150s**: #002 führt durchgehend, baut Vorsprung kontinuierlich aus
- **t+150s**: 85m Restdistanz, #002 nur noch **1.4m** vor #005, #003 schließt mit 17 m/s auf
- **t+156s: Photo Finish.** #002, #003 und #005 überqueren in **derselben Sekunde** die Ziellinie
- **t+157–158s**: Restfeld trudelt 1–2 Sekunden hinterher

→ 3 saubere Drama-Events automatisch detektiert. Genau das Signal-Material, das Layer 1 produziert.

## 7. Team & Zeitplan (4 Personen, 7h)

### Rollen

- **Person A — Daten & Heuristik**: Tracking-Parser, Drama-Signale, Event-Detection. Pandas + numpy. Output: JSON `[{t, event_type, intensity, horses_involved}]`
- **Person B — Video/Audio**: ffmpeg-Pipeline, Audio-Peak-Detection (librosa), Schnitt-Engine, Render-Templates pro Plattform. **Größter Zeitfresser.**
- **Person C — LLM/Story**: Claude-Prompts für Story-Mining + Audience-Conditioning. Startet parallel mit Mock-Events, sobald Schema von A klar ist.
- **Person D — Frontend/Pitch**: Demo-UI (Streamlit oder simples React), Drama-Timeline-Visualisierung, Pitch-Deck, Storyline.

### Time-Boxing

| Zeit | Aktivität |
|---|---|
| 0:00–0:45 | Datenexploration (alle 4), Architektur final, Schema festzurren |
| 0:45–1:00 | Aufteilung, jeder hat seinen Slice |
| 1:00–4:00 | Parallel-Build. C arbeitet mit Mock-Events. B baut Render-Pipeline mit Mock-Cuts |
| 4:00–5:00 | Integration: A+B verbinden, dann C dazu. Erstes End-to-End muss stehen |
| 5:00–6:00 | Polish: einen *richtig guten* Clip finden. Drama-Timeline-Viz. UI hübsch |
| 6:00–7:00 | Pitch bauen, Demo proben. **Niemand committet nach 6:00 noch Code.** |

## 8. Risiken (proaktiv flaggen)

1. **Video-Encoding-Zeit**: ffmpeg auf Stunden-Streams ist langsam. → **Erst Segmente extrahieren** (60s um ein Event), dann darauf rendern. Niemals den ganzen Tagesstream verarbeiten.
2. **Tracking-Daten-Format unbekannt**: Im Sample wars JSONL, könnte aber anders sein. Erste 30 Min rein darauf verwenden.
3. **Sync zwischen Video, Audio, Tracking**: Zeitstempel müssen alignen. **In den ersten 30 Min mit den 2 aufbereiteten Renntagen klären.** Falls Sync nicht trivial: 2h Sync-Hölle einplanen.
4. **Skill-Lücke ffmpeg**: Falls niemand fluent → MoviePy nehmen (Python-Wrapper, schwerfälliger aber zugänglicher).
5. **Renndaten ↔ Tracking-Sample sind aus verschiedenen Renntagen** (siehe oben). Vor Bauphase fixen.

## 9. Klärfragen ans Wettstar-Team

Morgens als Erstes klären:

1. **Synchronisation**: Tracking-Zeitstempel ↔ Video-Zeitstempel ↔ Quoten-Updates. Existiert ein gemeinsamer Anker?
2. **Video-Format**: MP4? Mehrere Kamerawinkel? Auflösung? Audiokanal vorhanden?
3. **Quoten als echte Zeitreihe**: Runner-CSV hat nur 4 Snapshots (winodd, winodd2, ...). Gibt es feiner aufgelöste Quoten-Logs? Volatilität in den letzten 60s vor Start ist das wertvollste Signal.
4. **Pferd-ID-Mapping**: `MU20260419110001` (Tracking) ↔ `horse_id` (CSV) ↔ `startnr` ↔ Video-Kameraposition. Wie joinen?
5. **2 aufbereitete Renntage**: Sind Tracking + Renndaten + Video für **dieselben Renntage** verfügbar? → Falls ja: ~14 Rennen × 8 Pferde = ~112 vollständige Pferde-Trajektorien für den Prototyp.
6. **Erfolgsmetrik**: Was ist für sie ein "guter Clip"? Reichweite, Engagement, neue User, Wettumsatz, Image-Score? Gibt es existierende Benchmarks?
7. **Editorial-Linie**: Voll automatisiert oder Human-in-the-Loop? Vorschlag: HitL als MVP, voll-auto als Vision.

## 10. Pitch-Narrativ (5 Min)

1. **Anchoring auf ihrem Asset**: "Ihr habt Daten, die niemand sonst hat — cm-genaues Tracking, Quoten-Zeitreihen, Stammdaten."
2. **Diagnose**: "Aktueller Clip-Prozess produziert *einen* Clip pro Rennen für *eine* Audience. Das verstärkt euer aktuelles Image-Problem."
3. **Lösung**: "Unsere Pipeline produziert N Clips pro Rennen, jeden für eine andere Audience und Plattform — gleiche Rohdaten, andere Story."
4. **Killer-Demo**: ein Rennen → 4 Plattform-Cuts (TikTok, Instagram, Facebook, X), side-by-side abspielen.
5. **Drama-Timeline zeigen**: "So entscheidet die Pipeline, was wichtig ist."
6. **Vision**: "Skalierbar auf alle Renntage rückwirkend, plus Live-Modus als nächster Schritt."

## 11. Killer-Demo-Definition

**Ein Rennen → vier Clips für vier Plattformen, side-by-side im Pitch.**

Gleiches Rohmaterial, unterschiedliche Cuts, unterschiedliche Hooks, unterschiedliche Captions, unterschiedliche Aspect Ratios. Plus Drama-Timeline-Visualisierung, die zeigt, *warum* die Pipeline genau diese Sekunden ausgewählt hat.

Wenn das steht, gewinnt der Pitch.
