from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from app.models.task import PRIORITIES, now

WEIGHTS = {"deadline": 35, "urgency": 25, "importance": 25, "stress": 15}
URGENCY = {"low": 20, "medium": 50, "high": 75, "critical": 100}
DEADLINE_WINDOW = 30


def priority_level(score):
    for threshold, level in ((80, "critical"), (60, "high"), (35, "medium")):
        if score >= threshold:
            return level
    return "low"


def calculate_priority(task, *, today=None):
    today = today or now().date()
    due_date = task.get("due_date")
    days_remaining = (date.fromisoformat(due_date) - today).days if due_date else None
    deadline = 50 if days_remaining is None else max(
        0, min(100, (DEADLINE_WINDOW - days_remaining) * 100 / DEADLINE_WINDOW)
    )
    analysis = (task.get("ai_analysis") or {}) if task.get("analysis_current", True) else {}
    values = {
        "deadline": (deadline, due_date is None),
        "urgency": (URGENCY.get(analysis.get("urgency"), 50), not analysis),
        "importance": (analysis.get("importance_score", 50), not analysis),
        "stress": (analysis.get("stress_score", 0), not analysis),
    }
    factors = []
    total = Decimal(0)
    for name, weight in WEIGHTS.items():
        value, defaulted = values[name]
        points = Decimal(str(value)) * weight / 100
        total += points
        factors.append({"factor": name, "weight": weight, "value": round(value, 2),
                        "points": float(round(points, 2)), "defaulted": defaulted})

    score = int(total.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    recommended = priority_level(score)
    return {"priority_score": score, "recommended_priority": recommended,
            "priority_level": task.get("priority_override") or recommended,
            "priority_factors": factors, "days_remaining": days_remaining}


def ranking_key(task):
    return (PRIORITIES.index(task["priority_level"]), task["priority_score"])


def recommendation_key(task):
    level, score = ranking_key(task)
    return (-level, -score, task["due_date"] or "9999-12-32", task["created_at"], task["id"])
