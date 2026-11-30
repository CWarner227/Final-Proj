from bson import ObjectId
import mongomock
import pytest

from app import create_app


@pytest.fixture
def client():
    db = mongomock.MongoClient().taskpulse_test
    return create_app({"TESTING": True, "AI_MODE": "mock"}, database=db).test_client()


def create_task(client, title="Finish project", **fields):
    response = client.post("/api/tasks", json={"title": title, **fields})
    assert response.status_code == 201
    return response.json["data"]


def test_task_lifecycle(client):
    task = create_task(client, description="Plan the remaining work")
    url = "/api/tasks/" + task["id"]
    assert ObjectId.is_valid(task["id"])
    assert client.get(url).json["data"]["title"] == "Finish project"
    assert client.get("/api/tasks").json["data"][0]["id"] == task["id"]
    result = client.patch(url, json={"title": "Submit project", "status": "completed"})
    assert result.json["data"]["status"] == "completed"
    assert client.get(url).json["data"]["title"] == "Submit project"
    assert client.get("/api/tasks?status=pending").json["data"] == []
    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404


@pytest.mark.parametrize("payload", [
    {}, {"title": ""}, {"title": "a" * 201},
    {"title": "Test", "estimated_minutes": True},
    {"title": "Test", "due_date": "2026-02-30"},
    {"title": "Test", "priority_score": 100},
])
def test_rejects_invalid_tasks(client, payload):
    result = client.post("/api/tasks", json=payload)
    assert result.status_code == 400
    assert result.json["error"]["code"] == "invalid_input"


def test_validates_task_ids(client):
    assert client.get("/api/tasks/invalid").status_code == 400
    assert client.get("/api/tasks/" + str(ObjectId())).status_code == 404


def test_override_changes_recommendation_but_keeps_calculated_score(client):
    first = create_task(client, "Lower manually", due_date="2000-01-01")
    second = create_task(client, "Higher manually")
    assert client.get("/api/tasks/recommended").json["data"]["id"] == first["id"]
    updated = client.patch("/api/tasks/" + second["id"], json={"priority_override": "critical"})
    assert updated.json["data"]["priority_level"] == "critical"
    assert updated.json["data"]["priority_score"] == second["priority_score"]
    assert client.get("/api/tasks/recommended").json["data"]["id"] == second["id"]
    client.patch("/api/tasks/" + second["id"], json={"status": "completed"})
    assert client.get("/api/tasks/recommended").json["data"]["id"] == first["id"]


def test_filters_and_statistics_use_effective_priority(client):
    create_task(client, "Third", category="School")
    high = create_task(client, "First", category="School", priority_override="high")
    create_task(client, "Second", category="Home", status="completed")
    query = "/api/tasks?category=School&status=pending&priority=high&sort=title&order=asc"
    assert [task["id"] for task in client.get(query).json["data"]] == [high["id"]]
    stats = client.get("/api/stats").json["data"]
    assert (stats["total"], stats["pending"], stats["completed"], stats["high_priority"]) == (3, 2, 1, 1)
    assert client.get("/api/tasks?sort=invalid").status_code == 400


def test_analysis_is_retained_on_edit_but_flagged_outdated(client):
    task = create_task(client)
    url = "/api/tasks/" + task["id"]
    result = client.post(url + "/analyze")
    assert result.status_code == 200
    assert result.json["data"]["ai_analysis"]["model"] == "mock"
    updated = client.patch(url, json={"description": "New scope"}).json["data"]
    assert updated["analysis_status"] == "outdated"
    assert updated["ai_analysis"]["model"] == "mock"
    assert updated["priority_score"] == task["priority_score"]
    batch = client.post("/api/tasks/analyze-all").json["data"]
    assert batch["analyzed"] == 1
    assert client.get(url).json["data"]["analysis_status"] == "completed"


def test_failed_reanalysis_keeps_last_good_result(client, monkeypatch):
    from app.services.ai_service import AIError, AIService

    task = create_task(client)
    url = "/api/tasks/" + task["id"]
    previous = client.post(url + "/analyze").json["data"]["ai_analysis"]

    def unavailable(self, task):
        raise AIError("ai_unavailable", "AI service unavailable.", 503)

    monkeypatch.setattr(AIService, "analyze", unavailable)
    assert client.post(url + "/analyze").status_code == 503
    record = client.get(url).json["data"]
    assert record["ai_analysis"] == previous
    assert record["analysis_status"] == "failed"
    assert client.patch(url, json={"status": "completed"}).status_code == 200
