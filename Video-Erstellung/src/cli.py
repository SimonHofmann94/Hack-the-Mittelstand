from __future__ import annotations

import os
from pathlib import Path

import typer
from dotenv import load_dotenv

from . import compose, fixed_script

load_dotenv()

app = typer.Typer(help="Fotofinish storytelling pipeline")


@app.command("render-script")
def cmd_render_script(
    out: Path = Path("output/fotofinish_script.mp4"),
    aspect: str = typer.Option("9:16", help="9:16 | 16:9 | 1:1"),
) -> None:
    """Rendert das feste 6-Beat-Skript (Suspense → Start → Overtake → AI-1P → Finish → AI-180°).

    Reale Beats werden aus assets/Video.json (Feld `kategorie`) aufgelöst —
    AI-Beats werden via VEO3 (image-to-video, conditioned auf den letzten Frame
    des vorigen Beats) generiert und auf 2s getrimmt; ohne GEMINI_API_KEY
    fallen sie auf Platzhalter-Karten zurück.
    """
    result = compose.render_script(fixed_script.SCRIPT, out, aspect=aspect)
    typer.echo(f"Wrote {result}")


@app.command("plan-script")
def cmd_plan_script() -> None:
    """Zeigt das aufgelöste Skript ohne zu rendern."""
    has_key = bool(os.environ.get("GEMINI_API_KEY"))
    total = 0.0
    for step in fixed_script.SCRIPT:
        if step.kind == "real":
            path = fixed_script.resolve_real_clip(step.category) if step.category else None
            status = path.name if path and path.exists() else "FEHLT"
        else:
            cond = " [img→vid]" if step.condition_on_previous_last_frame else ""
            mode = "VEO3" if has_key else "Placeholder"
            status = f"{mode}{cond}"
        captions = []
        if step.hook:       captions.append(f"hook='{step.hook}'")
        if step.phase_tag:  captions.append(f"tag='{step.phase_tag}'")
        if step.subtitle:   captions.append(f"sub='{step.subtitle}'")
        if step.outcome:    captions.append(f"reveal='{step.outcome}'")
        cap_str = " " + " ".join(captions) if captions else ""
        typer.echo(
            f"  [{step.beat:>18}] {step.kind:<4} max={step.max_duration:>4.1f}s  "
            f"xfade={step.crossfade_in:.2f}s  → {status}{cap_str}"
        )
        total += step.max_duration
    typer.echo(f"  Gesamtlänge (vor Crossfade-Overlap): {total:.1f}s")


if __name__ == "__main__":
    app()
