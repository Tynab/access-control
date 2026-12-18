import dataclasses

import pytest

from app import config
from app.catalog import CATALOG
from app.passwords import hash_password


def test_health(client):
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["documents"] == 7
    assert body["database"] == config.DATABASE_URL.split(":")[0].split("+")[0]


def test_users_list(client):
    response = client.get("/users")
    assert response.status_code == 200
    assert "an.finance" in {user["user_id"] for user in response.json()}


def test_login_unknown_user_is_404(client):
    assert client.post("/auth/demo-login", json={"user_id": "nobody"}).status_code == 404


def test_login_returns_bearer_token(client):
    body = client.post("/auth/demo-login", json={"user_id": "an.finance"}).json()
    assert body["token_type"] == "bearer" and body["expires_in"] > 0 and body["user"]["user_id"] == "an.finance"


def test_ask_with_bearer_header(client, login):
    result = client.post("/ask", headers=login("an.finance"), json={"question": "Finance bonus"})
    assert result.status_code == 200
    body = result.json()
    assert any(candidate["decision"] == "denied" for candidate in body["candidates"])
    assert body["audit_event"]["user_id"] == "an.finance"


def test_ask_with_legacy_body_token(client):
    token = client.post("/auth/demo-login", json={"user_id": "an.finance"}).json()["token"]
    assert client.post("/ask", json={"token": token, "question": "Finance bonus"}).status_code == 200


def test_ask_rejects_missing_or_bad_token(client):
    assert client.post("/ask", json={"question": "Finance bonus"}).status_code == 401
    bad = client.post("/ask", headers={"Authorization": "Bearer not-a-jwt"}, json={"question": "Finance bonus"})
    assert bad.status_code == 401


def test_ask_validates_question(client, login):
    headers = login("an.finance")
    assert client.post("/ask", headers=headers, json={"question": "   "}).status_code == 422
    too_long = "a" * (config.MAX_QUESTION_LENGTH + 1)
    assert client.post("/ask", headers=headers, json={"question": too_long}).status_code == 422


def test_audit_requires_login(client):
    assert client.get("/audit").status_code == 401


def test_audit_is_scoped_to_user_and_tenant(client, login):
    client.post("/ask", headers=login("an.finance"), json={"question": "audit-marker-an Finance"})
    client.post("/ask", headers=login("lan.hr"), json={"question": "audit-marker-lan nghỉ phép"})
    client.post("/ask", headers=login("hoa.orion.finance"), json={"question": "audit-marker-hoa Finance"})

    own = client.get("/audit", headers=login("an.finance")).json()
    assert own and {event["user_id"] for event in own} == {"an.finance"}

    admin = client.get("/audit", headers=login("tuan.nova.admin")).json()
    admin_users = {event["user_id"] for event in admin}
    assert {"an.finance", "lan.hr"} <= admin_users
    assert "hoa.orion.finance" not in admin_users
    assert all(event["timestamp"].endswith("+00:00") for event in admin)


def test_audit_limit_is_bounded(client, login):
    assert client.get("/audit?limit=1000", headers=login("an.finance")).status_code == 422


def test_demo_login_can_be_disabled(client, monkeypatch):
    monkeypatch.setattr(config, "DEMO_LOGIN_ENABLED", False)
    assert client.get("/users").status_code == 404
    assert client.post("/auth/demo-login", json={"user_id": "an.finance"}).status_code == 404
    assert client.get("/auth/options").json() == {"demo_login": False, "password_login": False}


def test_denied_count_is_returned(client, login):
    body = client.post("/ask", headers=login("an.finance"), json={"question": "Ngân sách thưởng Finance"}).json()
    denied = [item for item in body["candidates"] if item["decision"] == "denied"]
    assert body["denied_count"] == len(denied) > 0


def test_hidden_denied_documents(client, login, monkeypatch):
    monkeypatch.setattr(config, "SHOW_DENIED_DOCUMENTS", False)
    headers = login("an.finance")
    body = client.post("/ask", headers=headers, json={"question": "hidden-marker Ngân sách thưởng Finance"}).json()
    assert body["denied_count"] == 3
    assert all(item["decision"] == "allowed" for item in body["candidates"])
    assert body["audit_event"]["denied_document_ids"] == []
    assert "nova_finance_bonus_plan" not in str(body)

    # The count is the same whatever the question, so it says nothing about any document's content.
    for question in ("trưởng nhóm", "zebra"):
        other = client.post("/ask", headers=headers, json={"question": question}).json()
        assert other["denied_count"] == 3

    own = client.get("/audit", headers=headers).json()
    assert all(event["denied_document_ids"] == [] for event in own)

    # Tenant admins still see everything, including what was blocked for others.
    admin_audit = client.get("/audit", headers=login("tuan.nova.admin")).json()
    marked = next(event for event in admin_audit if event["question"].startswith("hidden-marker"))
    assert "nova_finance_bonus_plan" in marked["denied_document_ids"]


def test_ask_is_rate_limited_per_user(client, login, monkeypatch):
    monkeypatch.setattr(config, "ASK_RATE_LIMIT_PER_MINUTE", 2)
    headers = login("an.finance")
    for _ in range(2):
        assert client.post("/ask", headers=headers, json={"question": "Finance"}).status_code == 200
    limited = client.post("/ask", headers=headers, json={"question": "Finance"})
    assert limited.status_code == 429 and int(limited.headers["Retry-After"]) > 0
    # Another user has their own allowance.
    assert client.post("/ask", headers=login("lan.hr"), json={"question": "Finance"}).status_code == 200


def test_question_can_be_left_out_of_the_audit_log(client, login, monkeypatch):
    monkeypatch.setattr(config, "AUDIT_STORE_QUESTIONS", False)
    headers = login("binh.hr.manager")
    client.post("/ask", headers=headers, json={"question": "redact-marker nghỉ phép"})
    latest = client.get("/audit", headers=headers).json()[0]
    assert "redact-marker" not in latest["question"]


PASSWORD = "correct horse battery staple"


@pytest.fixture()
def with_password(monkeypatch):
    snapshot = CATALOG.get()
    hashes = {"mai.finance.manager": hash_password(PASSWORD, iterations=100_000)}
    monkeypatch.setattr(CATALOG, "_snapshot", dataclasses.replace(snapshot, password_hashes=hashes))


def test_password_login(client, with_password):
    ok = client.post("/auth/login", json={"user_id": "mai.finance.manager", "password": PASSWORD})
    assert ok.status_code == 200 and ok.json()["user"]["user_id"] == "mai.finance.manager"
    assert "password" not in ok.text and "pbkdf2" not in ok.text
    for user_id, password in [("mai.finance.manager", "wrong"), ("an.finance", PASSWORD), ("nobody", PASSWORD)]:
        bad = client.post("/auth/login", json={"user_id": user_id, "password": password})
        assert bad.status_code == 401 and bad.json()["detail"] == "Sai tài khoản hoặc mật khẩu"


def test_users_with_a_password_cannot_use_demo_login(client, with_password):
    assert client.post("/auth/demo-login", json={"user_id": "mai.finance.manager"}).status_code == 404
    assert "mai.finance.manager" not in {user["user_id"] for user in client.get("/users").json()}
    assert client.get("/auth/options").json() == {"demo_login": True, "password_login": True}


def test_login_is_rate_limited(client, with_password, monkeypatch):
    monkeypatch.setattr(config, "LOGIN_RATE_LIMIT_PER_MINUTE", 3)
    codes = [client.post("/auth/login", json={"user_id": "mai.finance.manager", "password": "wrong"}).status_code
             for _ in range(4)]
    assert codes == [401, 401, 401, 429]
