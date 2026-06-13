from tests.conftest import index_text

METFORMIN_DOC = """
Metformin is a first-line medication used to treat type 2 diabetes mellitus.
Common side effects of Metformin include nausea, vomiting, and diarrhea.
"""


def test_health_check(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_register_and_login(client, unique_username):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"{unique_username}@example.com",
            "username": unique_username,
            "password": "TestPassword123!",
            "full_name": "API Test User",
            "is_doctor": False,
        },
    )
    assert response.status_code == 201
    assert response.json()["username"] == unique_username

    login = client.post(
        "/api/v1/auth/login",
        json={"username": unique_username, "password": "TestPassword123!"},
    )
    assert login.status_code == 200
    assert "access_token" in login.json()


def test_ask_question_via_api(client, auth_headers, isolated_vector_store):
    headers = auth_headers["headers"]
    user_id = auth_headers["user_id"]
    index_text(
        isolated_vector_store,
        METFORMIN_DOC,
        user_id=user_id,
        source="api_metformin.txt",
    )

    response = client.post(
        "/api/v1/rag/ask",
        headers=headers,
        json={"question": "What are the side effects of Metformin?"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["conversation_id"] > 0
    answer = body["answer"].lower()
    assert any(word in answer for word in ["nausea", "diarrhea", "vomiting"])


def test_document_search_endpoint(client, auth_headers):
    response = client.get(
        "/api/v1/documents/search",
        headers=auth_headers["headers"],
        params={"q": "medical"},
    )
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_conversation_search_endpoint(client, auth_headers):
    headers = auth_headers["headers"]
    client.post(
        "/api/v1/rag/ask",
        headers=headers,
        json={"question": "What is hypertension?"},
    )

    response = client.get(
        "/api/v1/rag/conversations/search",
        headers=headers,
        params={"q": "hypertension"},
    )
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_unauthenticated_request_rejected(client):
    response = client.get("/api/v1/documents/")
    assert response.status_code == 401
