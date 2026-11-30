import pytest
from httpx import AsyncClient

from app.ai import gemini_client as gemini_module
from tests.test_phase1_auth_workspaces import register_and_get_tokens


@pytest.mark.asyncio
async def test_ai_status_reports_awaiting_configuration_without_key(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    user = await register_and_get_tokens(client, email="ai_status@example.com")
    ws_id = user["default_workspace_id"]
    headers = {"Authorization": f"Bearer {user['access_token']}"}

    res = await client.get(f"/api/v1/workspaces/{ws_id}/ai/status", headers=headers)
    assert res.status_code == 200
    assert res.json()["status"] == "awaiting_configuration"
    assert res.json()["orchestrator"] == "langgraph"

    # Invoking /respond without GEMINI_API_KEY returns 503 awaiting_configuration (no fake reply)
    resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/ai/respond",
        json={"message": "Hello, what are your timings?", "channel": "whatsapp"},
        headers=headers,
    )
    assert resp.status_code == 503
    assert resp.json()["detail"]["status"] == "awaiting_configuration"


@pytest.mark.asyncio
async def test_langgraph_multilingual_tools_and_escalation(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = await register_and_get_tokens(client, email="langgraph@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}

    # Create a Business Mode workspace so auto appointment booking is enabled
    biz = await client.post(
        "/api/v1/workspaces",
        json={"name": "Care Clinic", "mode": "business"},
        headers=headers,
    )
    ws_id = biz.json()["id"]

    # Create a contact without voice consent to test permission validation
    contact_res = await client.post(
        f"/api/v1/workspaces/{ws_id}/contacts",
        json={
            "full_name": "Suresh Yadav",
            "phone_e164": "+919800001111",
            "language_pref": "bhojpuri",
            "is_authorized": True,
            "consent_voice": False,
            "consent_whatsapp": True,
        },
        headers=headers,
    )
    assert contact_res.status_code == 201

    # Voice channel is blocked because consent_voice=False
    blocked = await client.post(
        f"/api/v1/workspaces/{ws_id}/ai/respond",
        json={
            "message": "Pranam, raua ka haal ba?",
            "channel": "voice",
            "caller_phone": "+919800001111",
        },
        headers=headers,
    )
    assert blocked.status_code == 200
    assert blocked.json()["status"] == "blocked"
    assert blocked.json()["language"] == "bhojpuri"

    # Mock the Gemini SDK boundary to test LangGraph tool calling + disclosure guard
    async def fake_generate_text(*, system_prompt: str, user_prompt: str, temperature: float = 0.3) -> str:
        assert "Care Clinic AI" in system_prompt
        return "Namaste! Aapka appointment slot request note kar liya gaya hai."

    monkeypatch.setattr(gemini_module.gemini_client, "generate_text", fake_generate_text)

    wa_ok = await client.post(
        f"/api/v1/workspaces/{ws_id}/ai/respond",
        json={
            "message": "Namaste, mujhe kal appointment book karna hai",
            "channel": "whatsapp",
            "caller_phone": "+919800001111",
        },
        headers=headers,
    )
    assert wa_ok.status_code == 200
    body = wa_ok.json()
    assert body["status"] == "ok"
    assert body["intent"] == "appointment_booking"
    assert any(t["tool"] == "book_appointment" for t in body["tool_events"])
    assert "AI Assistant" in body["reply_text"]

    # Human escalation short-circuits safely and records escalation
    esc = await client.post(
        f"/api/v1/workspaces/{ws_id}/ai/respond",
        json={"message": "Please transfer me to a human manager", "channel": "whatsapp"},
        headers=headers,
    )
    assert esc.status_code == 200
    assert esc.json()["status"] == "escalated"
    assert esc.json()["human_escalated"] is True
