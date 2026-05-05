"""Smoke test — stellt sicher, dass die Module importierbar sind."""


def test_imports():
    from src.audience import platforms
    from src.data_index import races, tracking_io
    from src.event_detection import photo_finish
    from src.render import pipeline
    from src.story import composer

    assert platforms.PROFILES["tiktok"].aspect_ratio == "9:16"
    assert photo_finish.THRESHOLD_S == 0.15
    assert tracking_io.prognr_from_tracking_id("MU20260419110002") == 2
