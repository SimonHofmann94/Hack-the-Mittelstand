"""Bild + grober Startprompt -> Gemini verfeinert Prompt -> Veo 3 erzeugt Reels-Video.

Konfig unten anpassen, dann: python ai-video-erstellen.py
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

# ──────────────────────────────────────────────────────────
# KONFIGURATION — hier Bild und Startprompt setzen
# ──────────────────────────────────────────────────────────
STARTBILD   = "data/startbild.jpg"
STARTPROMPT = (
    "Fotofinish eines Pferderennens auf der Zielgeraden. Ein enges Feld Vollblüter "
    "galoppiert mit voller Wucht Richtung Ziellinie, Jockeys in bunten Seidenfarben "
    "(grün, rot, blau, gelb) treiben die Pferde an. Die Kamera macht eine flüssige "
    "180-Grad-Bogenfahrt: Start FRONTAL direkt vor den Pferden auf Hufhöhe, schwingt "
    "in einem Halbkreis zur Seite und endet im Profil neben den Pferden — genau im "
    "Moment, in dem zwei Pferde Kopf an Kopf die Ziellinie überqueren. Im letzten "
    "Drittel zarte Slow-Motion, Schweiß und Rasenstücke fliegen, Tiefenschärfe auf "
    "den führenden Pferden, Hintergrund leicht unscharf. Stimmung: dramatisch, episch."
)
AUSGABE_MP4 = "output/fotofinish.mp4"

TEXT_MODEL   = "gemini-2.5-pro"         # alt: "gemini-2.5-flash"
VEO_MODEL    = "veo-3.0-generate-001"   # alt: "veo-3.0-fast-generate-001"
ASPECT_RATIO = "9:16"                   # Instagram-Reels-Hochformat
# Hinweis: Veo 3 erzeugt im Gemini-API-Pfad immer Audio (nicht abschaltbar).

POLL_INTERVAL_SEC = 10
TIMEOUT_SEC       = 600

SYSTEM_INSTRUCTION = """Du bist ein erfahrener Filmemacher, der Prompts für Googles Veo-3 Video-Modell schreibt.
Aus der Idee des Nutzers machst du einen ausführlichen, kinematischen Prompt für ein VERTIKALES 9:16-Instagram-Reels-Video (Hochformat!).

Der Prompt muss konkret beschreiben:
- Subjekt: was zu sehen ist, charakterliche Details, Materialität
- Aktion: Bewegung und Ablauf in den nächsten 5–8 Sekunden
- Kamera: Brennweite, Kamerabewegung, Höhe — passend für 9:16-Hochformat
- Komposition: vertikaler Bildaufbau, Vorder-/Mittel-/Hintergrund, Schärfeebenen
- Licht & Atmosphäre: Tageszeit, Lichtquellen, Stimmung
- Stil & Look: Filmlook, Farbpalette, Korn/digital, optional Referenzen
- Audio: Umgebungsgeräusche, Musik-Idee, ggf. Dialog (Veo 3 erzeugt Sound nativ)

Ausgabe: NUR der reine Prompt-Text, ohne Markdown, ohne Zwischenüberschriften,
80–200 Wörter in einem Fließtext-Absatz. Sprache: Englisch (Veo versteht Englisch am zuverlässigsten)."""


def _mime_for(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in {".jpg", ".jpeg"}:
        return "image/jpeg"
    if suffix == ".png":
        return "image/png"
    raise ValueError(f"Nicht unterstütztes Bildformat: {suffix} (nur .jpg/.jpeg/.png)")


def enhance_prompt(client: genai.Client, roher_prompt: str) -> str:
    response = client.models.generate_content(
        model=TEXT_MODEL,
        contents=roher_prompt,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION,
            temperature=0.7,
        ),
    )
    text = (response.text or "").strip()
    if not text:
        raise RuntimeError("Gemini hat einen leeren Prompt zurückgegeben.")
    return text


def generate_video(client: genai.Client, prompt: str, bild_pfad: Path, ziel: Path) -> None:
    image = types.Image(
        image_bytes=bild_pfad.read_bytes(),
        mime_type=_mime_for(bild_pfad),
    )

    op = client.models.generate_videos(
        model=VEO_MODEL,
        prompt=prompt,
        image=image,
        config=types.GenerateVideosConfig(
            aspect_ratio=ASPECT_RATIO,
            number_of_videos=1,
            resolution="1080p",
        ),
    )

    print(f"Veo-3-Job läuft (Modell={VEO_MODEL}, Aspect={ASPECT_RATIO})", end="", flush=True)
    waited = 0
    while not op.done:
        if waited >= TIMEOUT_SEC:
            raise TimeoutError(f"Veo-Job nach {TIMEOUT_SEC}s nicht fertig.")
        time.sleep(POLL_INTERVAL_SEC)
        waited += POLL_INTERVAL_SEC
        op = client.operations.get(op)
        print(".", end="", flush=True)
    print(" fertig.")

    if not op.response or not op.response.generated_videos:
        raise RuntimeError(f"Veo-Job ohne Ergebnis: error={getattr(op, 'error', None)}")

    video = op.response.generated_videos[0].video
    ziel.parent.mkdir(parents=True, exist_ok=True)
    client.files.download(file=video)
    video.save(str(ziel))


def main() -> None:
    load_dotenv()

    if not os.getenv("GEMINI_API_KEY"):
        sys.exit("Fehler: GEMINI_API_KEY ist nicht in .env gesetzt.")

    bild = Path(STARTBILD)
    if not bild.is_file():
        sys.exit(f"Fehler: Startbild nicht gefunden: {bild.resolve()}")

    ziel = Path(AUSGABE_MP4)
    client = genai.Client()

    print("Schritt 1/2 — Prompt mit Gemini anreichern …")
    enhanced = enhance_prompt(client, STARTPROMPT)
    print("\nVerbesserter Prompt:")
    print("─" * 60)
    print(enhanced)
    print("─" * 60)

    print("\nSchritt 2/2 — Video mit Veo 3 erzeugen …")
    generate_video(client, enhanced, bild, ziel)

    print(f"\nFertig: {ziel.resolve()}")


if __name__ == "__main__":
    main()
