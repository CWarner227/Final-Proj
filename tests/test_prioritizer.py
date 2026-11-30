from datetime import date

import pytest

from app.services.prioritizer import calculate_priority


@pytest.mark.parametrize(("deadline", "expected"), [(None, 43), ("2026-12-02", 59), ("2027-01-15", 25)])
def test_deadline_proximity_is_calculated_from_reference_date(deadline, expected):
    priority = calculate_priority({"due_date": deadline}, today=date(2026, 12, 1))
    assert priority["priority_score"] == expected


def test_sentiment_does_not_increase_priority():
    task = {"due_date": "2026-12-30", "ai_analysis": {
        "sentiment": "negative", "urgency": "low", "importance_score": 28, "stress_score": 90,
    }}
    result = calculate_priority(task, today=date(2026, 12, 1))
    assert result["priority_score"] == 27
    assert result["recommended_priority"] == "low"
    assert sum(factor["points"] for factor in result["priority_factors"]) == pytest.approx(26.67)


def test_override_changes_level_without_changing_weighted_calculation():
    result = calculate_priority({"priority_override": "critical"}, today=date(2026, 12, 1))
    assert result["priority_level"] == "critical"
    assert result["recommended_priority"] == "medium"
    assert result["priority_score"] == 43
