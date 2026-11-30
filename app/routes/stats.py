from flask import Blueprint, jsonify

from app.routes.tasks import task_sentiment, task_view
from app.services.ai_service import SENTIMENTS

bp = Blueprint("stats", __name__, url_prefix="/api")


@bp.get("/stats")
def stats():
    tasks = task_view({})
    sentiments = dict.fromkeys(SENTIMENTS, 0)
    completed = high_priority = 0
    for task in tasks:
        sentiment = task_sentiment(task)
        if sentiment in sentiments:
            sentiments[sentiment] += 1
        if task["status"] == "completed":
            completed += 1
        elif task["priority_level"] in {"high", "critical"}:
            high_priority += 1
    return jsonify(data={"total": len(tasks), "pending": len(tasks) - completed,
                         "completed": completed, "high_priority": high_priority,
                         "sentiments": sentiments, "unanalysed": len(tasks) - sum(sentiments.values())})
