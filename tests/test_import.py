import io

import mongomock
import pytest

from app import create_app


@pytest.fixture
def client():
    return create_app({"TESTING": True}, database=mongomock.MongoClient().test).test_client()


def upload(client, name, content, preview=True):
    query = "?preview=true" if preview else ""
    return client.post("/api/tasks/import" + query, data={"file": (io.BytesIO(content), name)})


def test_preview_does_not_save_text_and_confirm_imports_tasks(client):
    response = upload(client, "tasks.txt", b"First task\n\n Second task\r\n")
    assert response.status_code == 200
    tasks = response.json["data"]
    assert [task["title"] for task in tasks] == ["First task", "Second task"]
    assert client.get("/api/tasks").json["data"] == []
    saved = client.post("/api/tasks/import", json={"tasks": tasks})
    assert saved.status_code == 201
    assert len(client.get("/api/tasks").json["data"]) == 2


def test_csv_imports_optional_columns(client):
    response = upload(client, "tasks.CSV", (
        b'\xef\xbb\xbftitle,description,due_date,estimated_minutes,category\r\n'
        b'"Work, part 1","First line\nSecond line",2026-12-04,25,School\r\n'
        b'Work part 2,,,,\r\n'
    ))
    assert response.status_code == 200
    first, second = response.json["data"]
    assert first["estimated_minutes"] == 25
    assert first["description"] == "First line\nSecond line"
    assert second["due_date"] is None


@pytest.mark.parametrize(("name", "contents", "status"), [
    ("tasks.pdf", b"Task", 400),
    ("tasks.csv", b"description\nNo title header", 400),
    ("tasks.csv", b"title,description\n,Missing title", 400),
    ("tasks.csv", b'title\n"Broken quote', 400),
    ("tasks.txt", b"\n ", 400),
    ("tasks.txt", b"Task\n" * 51, 400),
    ("tasks.txt", b" " * (513 * 1024), 413),
], ids=["extension", "header", "title", "quoting", "empty", "count", "size"])
def test_bad_uploads_are_rejected(client, name, contents, status):
    assert upload(client, name, contents, preview=False).status_code == status
    assert client.get("/api/tasks").json["data"] == []


def test_pasted_lines_use_the_same_preview(client):
    response = client.post("/api/tasks/import?preview=true", json={"text": "One\n\nTwo"})
    assert [task["title"] for task in response.json["data"]] == ["One", "Two"]
