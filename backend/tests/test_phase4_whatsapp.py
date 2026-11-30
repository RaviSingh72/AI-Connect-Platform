import hashlib
import hmac
import json

import pytest
from httpx import AsyncClient

from app.services import whatsapp_service
from tests.test_phase1_auth_workspaces import register_and_get_tokens


def _sign_meta(body: bytes, secret: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


@pytest.mark.asyncio
async def test_whatsapp_send_without_credentials_returns_503(client: AsyncClient) -> None:
    user = await register_and_get_tokens(client, email="wa_nocreds@example.com")
    ws_id = user["default_workspace_id"]
    headers = {"Authorization": f"Bearer {user['access_token']}"}

    res = await client.post(
        f"/api/v1/workspaces/{ws_id}/whatsapp/send",
        json={"to_phone_e164": "+919876500000", "message_type": "text", "text": "Hello"},
        headers=headers,
    )
    assert res.status_code == 503
    assert res.json()["detail"]["status"] == "awaiting_configuration"


@pytest.mark.asyncio
async def test_whatsapp_webhook_signature_dedup_takeover_and_status(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = await register_and_get_tokens(client, email="wa_owner@example.com")
    ws_id = user["default_workspace_id"]
    headers = {"Authorization": f"Bearer {user['access_token']}"}

    # Connect encrypted WhatsApp Cloud API account
    acc_res = await client.post(
        f"/api/v1/workspaces/{ws_id}/whatsapp/accounts",
        json={
            "phone_number_id": "1234567890",
            "waba_id": "99887766",
            "display_phone_number": "+919800099999",
            "verify_token": "my-verify-token-123",
            "access_token": "EAAG-secret-token-for-testing",
            "app_secret": "meta-app-secret-xyz",
        },
        headers=headers,
    )
    assert acc_res.status_code == 201
    assert "access_token" not in acc_res.json()

    # Verify webhook challenge
    verify_ok = await client.get(
        "/api/v1/whatsapp/webhook",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "my-verify-token-123",
            "hub.challenge": "998811",
        },
    )
    assert verify_ok.status_code == 200
    assert verify_ok.text == "998811"

    # Mock Meta Graph outbound call and Gemini generation
    sent_calls = []

    async def fake_send_meta(**kwargs):
        sent_calls.append(kwargs)
        return {"messages": [{"id": "wamid.OUTBOUND_1"}]}

    from app.ai import gemini_client as gemini_module

    async def fake_gen(*, system_prompt: str, user_prompt: str, temperature: float = 0.3) -> str:
        return "Namaste! I am AI Connect, an AI assistant. How can I help?"

    monkeypatch.setattr(whatsapp_service, "send_meta_cloud_message", fake_send_meta)
    monkeypatch.setattr(gemini_module.gemini_client, "generate_text", fake_gen)

    webhook_payload = {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "metadata": {"phone_number_id": "1234567890"},
                            "contacts": [{"wa_id": "919811122233", "profile": {"name": "Amit"}}],
                            "messages": [
                                {
                                    "id": "wamid.INBOUND_1",
                                    "from": "919811122233",
                                    "type": "text",
                                    "text": {"body": "Namaste, help me"},
                                }
                            ],
                        }
                    }
                ]
            }
        ]
    }
    raw = json.dumps(webhook_payload).encode("utf-8")

    # Invalid signature must be rejected
    bad_sig = await client.post(
        "/api/v1/whatsapp/webhook",
        content=raw,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": "sha256=bad"},
    )
    assert bad_sig.status_code == 403

    # Valid signature processes inbound & triggers auto-reply
    valid_sig = _sign_meta(raw, "meta-app-secret-xyz")
    ok_res = await client.post(
        "/api/v1/whatsapp/webhook",
        content=raw,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": valid_sig},
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["processed_messages"] == 1
    assert len(sent_calls) == 1

    # Duplicate webhook with same wamid is skipped
    dup_res = await client.post(
        "/api/v1/whatsapp/webhook",
        content=raw,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": valid_sig},
    )
    assert dup_res.status_code == 200
    assert dup_res.json()["duplicate_skipped"] == 1
    assert len(sent_calls) == 1

    # Verify conversation created & test human takeover suppresses AI auto-reply
    convs = (
        await client.get(f"/api/v1/workspaces/{ws_id}/whatsapp/conversations", headers=headers)
    ).json()
    assert len(convs) == 1
    conv_id = convs[0]["id"]

    takeover_res = await client.post(
        f"/api/v1/workspaces/{ws_id}/whatsapp/conversations/{conv_id}/takeover",
        headers=headers,
    )
    assert takeover_res.status_code == 200
    assert takeover_res.json()["status"] == "human_takeover"

    # Send a second message while human takeover is active -> AI must NOT auto-reply
    webhook_payload["entry"][0]["changes"][0]["value"]["messages"][0]["id"] = "wamid.INBOUND_2"
    raw2 = json.dumps(webhook_payload).encode("utf-8")
    res2 = await client.post(
        "/api/v1/whatsapp/webhook",
        content=raw2,
        headers={
            "Content-Type": "application/json",
            "X-Hub-Signature-256": _sign_meta(raw2, "meta-app-secret-xyz"),
        },
    )
    assert res2.status_code == 200
    assert res2.json()["processed_messages"] == 1
    assert len(sent_calls) == 1  # still 1, AI suppressed during human takeover

    # Status webhook updates outbound message to delivered
    status_payload = {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "metadata": {"phone_number_id": "1234567890"},
                            "statuses": [{"id": "wamid.OUTBOUND_1", "status": "delivered"}],
                        }
                    }
                ]
            }
        ]
    }
    raw_st = json.dumps(status_payload).encode("utf-8")
    st_res = await client.post(
        "/api/v1/whatsapp/webhook",
        content=raw_st,
        headers={
            "Content-Type": "application/json",
            "X-Hub-Signature-256": _sign_meta(raw_st, "meta-app-secret-xyz"),
        },
    )
    assert st_res.status_code == 200
    assert st_res.json()["status_updates"] == 1
