from tests.conftest import METFORMIN_DOC, index_text


def test_organization_scoped_retrieval(isolated_vector_store):
    org_id = 77001
    user_a = 770010
    user_b = 770011

    index_text(
        isolated_vector_store,
        METFORMIN_DOC,
        user_id=user_a,
        source="org_shared_metformin.txt",
        document_id=701,
        organization_id=org_id,
    )

    user_b_chunks = isolated_vector_store.search_similar_chunks(
        "What are Metformin side effects?",
        user_id=user_b,
        organization_id=org_id,
    )
    assert len(user_b_chunks) > 0
    assert all(chunk["metadata"]["organization_id"] == org_id for chunk in user_b_chunks)

    isolated_chunks = isolated_vector_store.search_similar_chunks(
        "What are Metformin side effects?",
        user_id=user_b,
        organization_id=None,
    )
    assert len(isolated_chunks) == 0


def test_register_with_organization(client, unique_username):
    org_name = f"Clinic_{unique_username}"
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"{unique_username}@example.com",
            "username": unique_username,
            "password": "TestPassword123!",
            "full_name": "Org User",
            "organization_name": org_name,
        },
    )
    assert response.status_code == 201
    assert response.json()["organization_id"] is not None

    org_response = client.get(
        "/api/v1/organizations/me",
        headers={
            "Authorization": f"Bearer {client.post('/api/v1/auth/login', json={'username': unique_username, 'password': 'TestPassword123!'}).json()['access_token']}"
        },
    )
    assert org_response.status_code == 200
    assert org_response.json()["name"] == org_name
