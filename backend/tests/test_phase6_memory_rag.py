import pytest
from httpx import AsyncClient

from app.ai import gemini_client as gemini_module
from tests.test_phase1_auth_workspaces import register_and_get_tokens


@pytest.mark.asyncio
async def test_secure_knowledge_upload_validation_and_rag_search(client: AsyncClient) -> None:
    user = await register_and_get_tokens(client, email="rag_owner@example.com")
    ws_id = user["default_workspace_id"]
    headers = {"Authorization": f"Bearer {user['access_token']}"}

    # Reject disallowed executable extension
    bad_upload = await client.post(
        f"/api/v1/workspaces/{ws_id}/knowledge/upload",
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
        headers=headers,
    )
    assert bad_upload.status_code == 400

    # Accept valid markdown knowledge document
    good_upload = await client.post(
        f"/api/v1/workspaces/{ws_id}/knowledge/upload",
        files={
            "file": (
                "clinic_faq.md",
                b"Clinic Hours: Monday to Saturday 9 AM to 7 PM. Consultation fee is INR 500.",
                "text/markdown",
            )
        },
        headers=headers,
    )
    assert good_upload.status_code == 201
    chunks = good_upload.json()
    assert len(chunks) == 1

    # Search RAG retrieves matching chunk
    search_res = await client.post(
        f"/api/v1/workspaces/{ws_id}/knowledge/search",
        json={"query": "What is the consultation fee?"},
        headers=headers,
    )
    assert search_res.status_code == 200
    assert len(search_res.json()["knowledge"]) == 1
    assert "INR 500" in search_res.json()["knowledge"][0]["content"]


@pytest.mark.asyncio
async def test_shared_memory_across_voice_and_whatsapp(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = await register_and_get_tokens(client, email="cross_channel@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}

    biz = await client.post(
        "/api/v1/workspaces",
        json={"name": "Cross Channel Salon", "mode": "business"},
        headers=headers,
    )
    ws_id = biz.json()["id"]

    contact_res = await client.post(
        f"/api/v1/workspaces/{ws_id}/contacts",
        json={
            "full_name": "Rohan Mehta",
            "phone_e164": "+919877776666",
            "language_pref": "hinglish",
            "is_authorized": True,
            "consent_voice": True,
            "consent_whatsapp": True,
        },
        headers=headers,
    )
    contact_id = contact_res.json()["id"]

    # Capture prompt passed to Gemini during WhatsApp turn
    captured_prompts: list[str] = []

    async def fake_generate(*, system_prompt: str, user_prompt: str, temperature: float = 0.3) -> str:
        captured_prompts.append(user_prompt)
        return "AI Connect Assistant: Ji Rohan, aapki 5 PM haircut appointment confirmed hai."

    monkeypatch.setattr(gemini_module.gemini_client, "generate_text", fake_generate)

    # 1. Voice call books appointment -> persisted into shared agent_memory
    voice_res = await client.post(
        f"/api/v1/workspaces/{ws_id}/ai/respond",
        json={
            "message": "Book my haircut appointment for 5 PM tomorrow",
            "channel": "voice",
            "contact_id": contact_id,
        },
        headers=headers,
    )
    assert voice_res.status_code == 200

    # 2. WhatsApp inquiry for the SAME contact receives the Voice memory in context
    wa_res = await client.post(
        f"/api/v1/workspaces/{ws_id}/ai/respond",
        json={
            "message": "Meri appointment timing confirm kar do",
            "channel": "whatsapp",
            "contact_id": contact_id,
        },
        headers=headers,
    )
    assert wa_res.status_code == 200
    assert "5 PM tomorrow" in captured_prompts[-1]
