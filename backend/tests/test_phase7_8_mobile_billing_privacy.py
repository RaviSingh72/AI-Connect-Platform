import pytest
from httpx import AsyncClient

from tests.test_phase1_auth_workspaces import register_and_get_tokens


@pytest.mark.asyncio
async def test_mobile_device_token_registration(client: AsyncClient) -> None:
    user = await register_and_get_tokens(client, email="mobile_user@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    res = await client.post(
        "/api/v1/auth/device-token",
        json={"token": "ExponentPushToken[android-test-12345]", "platform": "android"},
        headers=headers,
    )
    assert res.status_code == 204


@pytest.mark.asyncio
async def test_subscription_plans_checkout_honest_config_and_privacy_erase(
    client: AsyncClient,
) -> None:
    user = await register_and_get_tokens(client, email="billing_user@example.com")
    ws_id = user["default_workspace_id"]
    headers = {"Authorization": f"Bearer {user['access_token']}"}

    plans = (await client.get("/api/v1/billing/plans")).json()
    assert len(plans) == 4
    assert any(p["tier"] == "business_starter" for p in plans)

    sub_res = await client.get(f"/api/v1/workspaces/{ws_id}/subscription", headers=headers)
    assert sub_res.status_code == 200
    assert sub_res.json()["plan_tier"] == "free"

    # Paid checkout returns 503 awaiting_configuration without Stripe/Razorpay keys
    paid_res = await client.post(
        f"/api/v1/workspaces/{ws_id}/subscription/checkout",
        json={"plan_tier": "personal_pro"},
        headers=headers,
    )
    assert paid_res.status_code == 503
    assert paid_res.json()["detail"]["status"] == "awaiting_configuration"

    # Create contact + memory, export, then erase all contact data
    c_res = await client.post(
        f"/api/v1/workspaces/{ws_id}/contacts",
        json={"full_name": "Erase Me", "phone_e164": "+919855554444"},
        headers=headers,
    )
    contact_id = c_res.json()["id"]

    await client.post(
        f"/api/v1/workspaces/{ws_id}/memory",
        json={
            "contact_id": contact_id,
            "channel_source": "whatsapp",
            "memory_type": "fact",
            "content": "Prefers evening callbacks.",
        },
        headers=headers,
    )

    export_res = await client.get(
        f"/api/v1/workspaces/{ws_id}/privacy/contacts/{contact_id}/export",
        headers=headers,
    )
    assert export_res.status_code == 200
    assert "Prefers evening callbacks." in export_res.json()["memories"]

    erase_res = await client.delete(
        f"/api/v1/workspaces/{ws_id}/privacy/contacts/{contact_id}/erase",
        headers=headers,
    )
    assert erase_res.status_code == 200
    assert erase_res.json()["status"] == "erased"

    remaining_contacts = (
        await client.get(f"/api/v1/workspaces/{ws_id}/contacts", headers=headers)
    ).json()
    assert remaining_contacts == []
