"""Found on 2026-12-23: questions were counted as news, and stories blaming high yields or rate fears were missed."""
from datetime import datetime, timezone

import pytest

from app.services.sentiment.gold_impact import evaluate_gold_impact


@pytest.mark.parametrize("title, impact", [
    ("Gold rates already crashed over 16% in 2026; can upcoming US inflation data ease Fed rate hike fears? Buy, sell or hold? - Livemint", "UNKNOWN"),
    ("Gold prices have plunged: Should you buy yellow metal this Diwali? - The Times of India", "UNKNOWN"),
    ("Gold hits more than three-week low as energy-driven inflation fears lift yields - Reuters", "BEARISH"),
    ("Gold, Silver Prices Drop on High Yields and Fed Rate Expectations - IndexBox", "BEARISH"),
    ("Gold Slides Below $3,600 as Oil Surge Lifts U.S. Rate Fears - Garowe Online", "BEARISH"),
    # What a headline states still counts when a question follows it
    ("Fed cuts interest rates. What next for gold? - Mint", "BULLISH"),
])
def test_direction_comes_from_what_the_headline_states(title, impact):
    assert evaluate_gold_impact(title=title, published_at=datetime.now(timezone.utc))["gold_impact"] == impact
