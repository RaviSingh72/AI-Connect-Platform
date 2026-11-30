import pytest
from httpx import AsyncClient

from app.core.security import CredentialCipher


async def register_and_get_tokens(
    client: AsyncClient,
    *,
    email: str,
    full_name: str = "Ravi Kumar",
    password: str = "StrongPass123",
    phone_number: str | None = None,
) -> dict:
    payload = {
        "email": email,
        "full_name": full_name,
        "password": password,
    }
    if phone_number:
        payload["phone_number"] = phone_number
    response = await client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.asyncio
async def test_health_reports_honest_integration_readiness(client: AsyncClient) -> None:
    res = await client.get("/api/v1/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["integrations"]["gemini"] == "awaiting_configuration"
    assert body["integrations"]["whatsapp"] == "awaiting_configuration"
    assert body["integrations"]["voice"] == "awaiting_configuration"


@pytest.mark.asyncio
async def test_register_creates_user_and_personal_workspace(client: AsyncClient) -> None:
    data = await register_and_get_tokens(
        client, email="ravi@example.com", full_name="Ravi Sharma", phone_number="+919876543210"
    )
    assert data["access_token"]
    assert data["refresh_token"]
    assert data["user"]["email"] == "ravi@example.com"
    assert data["default_workspace_id"] is not None

    headers = {"Authorization": f"Bearer {data['access_token']}"}
    ws_res = await client.get("/api/v1/workspaces", headers=headers)
    assert ws_res.status_code == 200
    workspaces = ws_res.json()
    assert len(workspaces) == 1
    assert workspaces[0]["mode"] == "personal"
    assert workspaces[0]["role"] == "owner"


@pytest.mark.asyncio
async def test_weak_password_and_duplicate_email_rejected(client: AsyncClient) -> None:
    weak_res = await client.post(
        "/api/v1/auth/register",
        json={"email": "weak@example.com", "full_name": "Weak User", "password": "password"},
    )
    assert weak_res.status_code == 422

    await register_and_get_tokens(client, email="dup@example.com")
    dup_res = await client.post(
        "/api/v1/auth/register",
        json={"email": "dup@example.com", "full_name": "Dup", "password": "StrongPass123"},
    )
    assert dup_res.status_code == 409


@pytest.mark.asyncio
async def test_login_refresh_rotation_and_logout_revocation(client: AsyncClient) -> None:
    await register_and_get_tokens(client, email="authflow@example.com")

    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": "authflow@example.com", "password": "StrongPass123"},
    )
    assert login_res.status_code == 200
    tokens = login_res.json()

    # Refresh rotates the refresh token and revokes the old one
    refresh_res = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert refresh_res.status_code == 200
    rotated = refresh_res.json()

    reuse_old = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert reuse_old.status_code == 401

    # Logout revokes current access and refresh tokens
    logout_res = await client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": rotated["refresh_token"]},
        headers={"Authorization": f"Bearer {rotated['access_token']}"},
    )
    assert logout_res.status_code == 204

    me_after_logout = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {rotated['access_token']}"},
    )
    assert me_after_logout.status_code == 401


@pytest.mark.asyncio
async def test_business_workspace_rbac_and_tenant_isolation(client: AsyncClient) -> None:
    owner = await register_and_get_tokens(client, email="owner@biz.com", full_name="Owner User")
    agent = await register_and_get_tokens(client, email="agent@biz.com", full_name="Agent User")
    outsider = await register_and_get_tokens(client, email="outsider@other.com", full_name="Outsider")

    owner_headers = {"Authorization": f"Bearer {owner['access_token']}"}
    agent_headers = {"Authorization": f"Bearer {agent['access_token']}"}
    outsider_headers = {"Authorization": f"Bearer {outsider['access_token']}"}

    # Owner creates a Business Mode workspace
    biz_res = await client.post(
        "/api/v1/workspaces",
        json={"name": "Acme Support", "mode": "business", "timezone": "Asia/Kolkata"},
        headers=owner_headers,
    )
    assert biz_res.status_code == 201
    biz_ws_id = biz_res.json()["id"]

    # Owner adds agent to Business workspace
    add_res = await client.post(
        f"/api/v1/workspaces/{biz_ws_id}/members",
        json={"email": "agent@biz.com", "role": "agent"},
        headers=owner_headers,
    )
    assert add_res.status_code == 201

    # Agent can view workspace & members, but CANNOT patch workspace or view audit logs
    assert (
        await client.get(f"/api/v1/workspaces/{biz_ws_id}", headers=agent_headers)
    ).status_code == 200
    assert (
        await client.patch(
            f"/api/v1/workspaces/{biz_ws_id}",
            json={"name": "Hacked Name"},
            headers=agent_headers,
        )
    ).status_code == 403
    assert (
        await client.get(f"/api/v1/workspaces/{biz_ws_id}/audit-logs", headers=agent_headers)
    ).status_code == 403

    # Outsider cannot access the Business workspace at all (tenant isolation)
    assert (
        await client.get(f"/api/v1/workspaces/{biz_ws_id}", headers=outsider_headers)
    ).status_code == 403

    # Owner can read audit logs
    audit_res = await client.get(
        f"/api/v1/workspaces/{biz_ws_id}/audit-logs", headers=owner_headers
    )
    assert audit_res.status_code == 200
    actions = [entry["action"] for entry in audit_res.json()]
    assert "workspace.created" in actions
    assert "workspace.member_added" in actions


@pytest.mark.asyncio
async def test_personal_workspace_rejects_team_members(client: AsyncClient) -> None:
    user1 = await register_and_get_tokens(client, email="p1@example.com")
    await register_and_get_tokens(client, email="p2@example.com")
    headers = {"Authorization": f"Bearer {user1['access_token']}"}
    personal_ws_id = user1["default_workspace_id"]

    res = await client.post(
        f"/api/v1/workspaces/{personal_ws_id}/members",
        json={"email": "p2@example.com", "role": "agent"},
        headers=headers,
    )
    assert res.status_code == 400


def test_credential_cipher_roundtrip() -> None:
    cipher = CredentialCipher()
    secret = "whatsapp-secret-token-xyz"
    encrypted = cipher.encrypt(secret)
    assert encrypted != secret
    assert cipher.decrypt(encrypted) == secret


@pytest.mark.asyncio
async def test_change_password_and_relogin(client: AsyncClient) -> None:
    tokens = await register_and_get_tokens(client, email="pwchange@example.com")
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    bad_res = await client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "WrongPassword1", "new_password": "NewStrongPass99"},
        headers=headers,
    )
    assert bad_res.status_code == 400

    ok_res = await client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "StrongPass123", "new_password": "NewStrongPass99"},
        headers=headers,
    )
    assert ok_res.status_code == 204

    old_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "pwchange@example.com", "password": "StrongPass123"},
    )
    assert old_login.status_code == 401

    new_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "pwchange@example.com", "password": "NewStrongPass99"},
    )
    assert new_login.status_code == 200


@pytest.mark.asyncio
async def test_member_role_update_and_removal_guards(client: AsyncClient) -> None:
    owner = await register_and_get_tokens(client, email="ws_owner@example.com")
    member_user = await register_and_get_tokens(client, email="ws_member@example.com")
    owner_headers = {"Authorization": f"Bearer {owner['access_token']}"}

    biz_res = await client.post(
        "/api/v1/workspaces",
        json={"name": "Support Desk", "mode": "business"},
        headers=owner_headers,
    )
    ws_id = biz_res.json()["id"]

    add_res = await client.post(
        f"/api/v1/workspaces/{ws_id}/members",
        json={"email": "ws_member@example.com", "role": "viewer"},
        headers=owner_headers,
    )
    assert add_res.status_code == 201
    member_id = add_res.json()["id"]

    # Promote viewer -> admin
    patch_res = await client.patch(
        f"/api/v1/workspaces/{ws_id}/members/{member_id}",
        json={"role": "admin", "permissions": {"can_manage_contacts": True}},
        headers=owner_headers,
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["role"] == "admin"

    # List members and ensure owner cannot be removed
    members = (await client.get(f"/api/v1/workspaces/{ws_id}/members", headers=owner_headers)).json()
    owner_member = next(m for m in members if m["role"] == "owner")
    del_owner = await client.delete(
        f"/api/v1/workspaces/{ws_id}/members/{owner_member['id']}", headers=owner_headers
    )
    assert del_owner.status_code == 400

    # Non-owner member can be removed
    del_member = await client.delete(
        f"/api/v1/workspaces/{ws_id}/members/{member_id}", headers=owner_headers
    )
    assert del_member.status_code == 204
    assert member_user["user"]["email"] == "ws_member@example.com"


@pytest.mark.asyncio
async def test_rate_limiter_enforces_limit(client: AsyncClient) -> None:
    from app.core.rate_limit import rate_limiter

    await rate_limiter.reset()
    for _ in range(3):
        allowed, _ = await rate_limiter.check("test-bucket", limit=3, window_seconds=60)
        assert allowed is True
    allowed, remaining = await rate_limiter.check("test-bucket", limit=3, window_seconds=60)
    assert allowed is False
    assert remaining == 0

