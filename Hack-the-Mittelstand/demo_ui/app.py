"""Streamlit-Demo für den Pitch.

Zeigt: Drama-Timeline + 4 Plattform-Cuts side-by-side.
Run: `streamlit run demo_ui/app.py`
"""
from __future__ import annotations

import streamlit as st

st.set_page_config(page_title="Wettstar Clip Pipeline", layout="wide")
st.title("Wettstar — Audience-Conditioned Clip Pipeline")

st.markdown(
    """
    **Ein Rennen → vier Clips für vier Plattformen.**
    Gleiches Rohmaterial, unterschiedliche Stories, unterschiedliche Cuts.
    """
)

# TODO Person D:
#   - Drama-Timeline plotly chart (events × intensity)
#   - 4 Video-Player nebeneinander (TikTok / Instagram / Facebook / X)
#   - Story-JSON-Viewer (welche Story → welche Plattform)
#   - "Render new clip"-Button mit Race-Selector
