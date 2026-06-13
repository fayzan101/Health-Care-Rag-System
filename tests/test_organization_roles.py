from app.constants.roles import ROLE_ORG_ADMIN, ROLE_PATIENT


def _register(client, username, password, organization_name=None, is_doctor=False):
    payload = {
        "email": f"{username}@example.com",
        "username": username,
        "password": password,
        "full_name": username,
        "is_doctor": is_doctor,
    }
    if organization_name:
        payload["organization_name"] = organization_name
    return client.post("/api/v1/auth/register", json=payload)


def _login(client, username, password):
    response = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def test_first_org_member_becomes_org_admin(client, unique_username):
    org_name = f"RoleClinic_{unique_username}"
    password = "TestPassword123!"
    response = _register(client, unique_username, password, org_name)
    assert response.status_code == 201

    token = _login(client, unique_username, password)
    members = client.get(
        "/api/v1/organizations/me/members",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert members.status_code == 200
    assert len(members.json()) == 1
    assert members.json()[0]["role"] == ROLE_ORG_ADMIN


def test_org_admin_can_update_member_role(client, unique_username):
    org_name = f"RoleClinic_{unique_username}"
    password = "TestPassword123!"
    admin_user = f"admin_{unique_username}"
    member_user = f"member_{unique_username}"

    assert _register(client, admin_user, password, org_name).status_code == 201
    member_response = _register(client, member_user, password, org_name)
    assert member_response.status_code == 201
    member_id = member_response.json()["id"]

    admin_token = _login(client, admin_user, password)
    update_response = client.patch(
        f"/api/v1/organizations/me/members/{member_id}/role",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"role": ROLE_PATIENT},
    )
    assert update_response.status_code == 200
    assert update_response.json()["role"] == ROLE_PATIENT


def test_non_admin_cannot_update_member_role(client, unique_username):
    org_name = f"RoleClinic_{unique_username}"
    password = "TestPassword123!"
    admin_user = f"admin2_{unique_username}"
    member_user = f"member2_{unique_username}"

    assert _register(client, admin_user, password, org_name).status_code == 201
    member_response = _register(client, member_user, password, org_name)
    assert member_response.status_code == 201
    member_id = member_response.json()["id"]

    member_token = _login(client, member_user, password)
    update_response = client.patch(
        f"/api/v1/organizations/me/members/{member_id}/role",
        headers={"Authorization": f"Bearer {member_token}"},
        json={"role": ROLE_ORG_ADMIN},
    )
    assert update_response.status_code == 403


def test_org_admin_endpoints_require_admin_role(client, unique_username):
    password = "TestPassword123!"
    response = _register(client, unique_username, password)
    assert response.status_code == 201

    token = _login(client, unique_username, password)
    summary = client.get(
        "/api/v1/users/analytics/summary",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert summary.status_code == 403
