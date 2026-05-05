"""Smoke test — stellt sicher, dass die Module importierbar sind."""


def test_imports():
    from src.audience import platforms
    from src.event_detection import events, tracking
    from src.render import pipeline
    from src.story import composer

    assert platforms.PROFILES["tiktok"].aspect_ratio == "9:16"
    assert events.Event.__name__ == "Event"
