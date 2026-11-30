import mongomock

from app import create_app


def test_health_pings_database():
    database = mongomock.MongoClient().taskpulse_test
    client = create_app({"TESTING": True}, database=database).test_client()
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json == {"status": "ok", "database": "ok"}
