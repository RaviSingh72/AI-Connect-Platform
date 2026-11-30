import pytest
from httpx import AsyncClient
from sqlalchemy import inspect

from app.db.base import Base
from tests.test_phase1_auth_workspaces import register_and_get_tokens


@pytest.mark.asyncio
async def test_all_14_tables_exist_in_metadata(db_session) -> None:
    expected_tables = {
        "users",
        "workspaces",
        "workspace_members",
        "contacts",
        "calls",
        "call_transcripts",
        "whatsapp_accounts",
        "whatsapp_messages",
        "conversations",
        "agent_memory",
        "knowledge_documents",
        "agent_settings",
        "subscriptions",
        "audit_logs",
    }
    assert expected_tables.issubset(set(Base.metadata.tables.keys()))

    conn = await db_session.connection()
    actual_tables = await conn.run_sync(lambda sync_conn: set(inspect(sync_conn).get_table_names()))
    assert expected_tables.issubset(actual_tables)


@pytest.mark.asyncio
async def test_contacts_crud_consent_and_tenant_isolation(client: AsyncClient) -> None:
    user1 = await register_and_get_tokens(client, email="c1@example.com")
    user2 = await register_and_get_tokens(client, email="c2@example.com")
    ws1 = user1["default_workspace_id"]
    ws2 = user2["default_workspace_id"]
    h1 = {"Authorization": f"Bearer {user1['access_token']}"}
    h2 = {"Authorization": f"Bearer {user2['access_token']}"}

    create_res = await client.post(
        f"/api/v1/workspaces/{ws1}/contacts",
        json={
            "full_name": "Ananya Verma",
            "phone_e164": "+919811112222",
            "language_pref": "hindi",
            "is_authorized": True,
            "consent_voice": True,
            "consent_whatsapp": True,
            "consent_recording": False,
            "tags": ["vip"],
        },
        headers=h1,
    )
    assert create_res.status_code == 201
    contact_id = create_res.json()["id"]

    # Search works in owner workspace
    list_res = await client.get(
        f"/api/v1/workspaces/{ws1}/contacts?search=Ananya", headers=h1
    )
    assert list_res.status_code == 200
    assert len(list_res.json()) == 1
    assert list_res.json()[0]["consent_recording"] is False

    # Update recording consent
    patch_res = await client.patch(
        f"/api/v1/workspaces/{ws1}/contacts/{contact_id}",
        json={"consent_recording": True, "language_pref": "bhojpuri"},
        headers=h1,
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["consent_recording"] is True
    assert patch_res.json()["language_pref"] == "bhojpuri"

    # Cross-tenant access blocked
    assert (
        await client.get(f"/api/v1/workspaces/{ws1}/contacts", headers=h2)
    ).status_code == 403
    assert (
        await client.get(f"/api/v1/workspaces/{ws2}/contacts", headers=h2)
    ).json() == []


@pytest.mark.asyncio
async def test_agent_settings_and_overview_analytics(client: AsyncClient) -> None:
    user = await register_and_get_tokens(client, email="settings_user@example.com")
    ws_id = user["default_workspace_id"]
    headers = {"Authorization": f"Bearer {user['access_token']}"}

    get_res = await client.get(f"/api/v1/workspaces/{ws_id}/settings", headers=headers)
    assert get_res.status_code == 200
    assert get_res.json()["require_manual_approval"] is True  # personal mode default

    patch_res = await client.patch(
        f"/api/v1/workspaces/{ws_id}/settings",
        json={
            "assistant_name": "Priya AI",
            "default_language": "bhojpuri",
            "require_manual_approval": False,
        },
        headers=headers,
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["assistant_name"] == "Priya AI"
    assert patch_res.json()["default_language"] == "bhojpuri"

    overview_res = await client.get(
        f"/api/v1/workspaces/{ws_id}/analytics/overview", headers=headers
    )
    assert overview_res.status_code == 200
    assert overview_res.json()["mode"] == "personal"
    assert overview_res.json()["contacts"] == 0
    assert overview_res.json()["calls"] == 0
