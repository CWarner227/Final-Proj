import mongomock
from flask import url_for

from app import create_app


def test_flask_serves_dashboard_and_its_same_origin_assets():
    app = create_app({"TESTING": True, "AI_MODE": "mock"}, database=mongomock.MongoClient().test)
    client = app.test_client()
    assert b"What Should I Do Next?" in client.get("/").data
    with app.test_request_context():
        for filename in ("css/styles.css", "js/app.js", "js/api.js", "js/tasks.js"):
            assert client.get(url_for("static", filename=filename)).status_code == 200
