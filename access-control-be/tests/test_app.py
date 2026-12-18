from fastapi.testclient import TestClient

from app.main import app


def test_demo_login_and_retrieval():
    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["documents"] > 0
        login = client.post("/auth/demo-login", json={"user_id": "an.finance"})
        assert login.status_code == 200
        result = client.post("/ask", json={"token": login.json()["token"], "question": "Finance bonus"})
        assert result.status_code == 200
        assert any(candidate["decision"] == "denied" for candidate in result.json()["candidates"])
