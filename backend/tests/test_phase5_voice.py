import pytest
from fastapi.testclient import TestClient
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.ai import gemini_client as gemini_module
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from tests.test_phase1_auth_workspaces import register_and_get_tokens


@pytest.mark.asyncio
async def test_outbound_call_without_provider_credentials_returns_503(client: AsyncClient) -> None:
    user = await register_and_get_tokens(client, email="voice_nocreds@example.com")
    ws_id = user["default_workspace_id"]
    headers = {"Authorization": f"Bearer {user['access_token']}"}

    res = await client.post(
        f"/api/v1/workspaces/{ws_id}/voice/outbound",
        json={"to_number": "+919876512345", "language": "hinglish"},
        headers=headers,
    )
    assert res.status_code == 503
    assert res.json()["detail"]["status"] == "awaiting_configuration"


@pytest.mark.asyncio
async def test_inbound_call_twiml_transcript_and_transfer(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = await register_and_get_tokens(client, email="voice_inbound@example.com")
    ws_id = user["default_workspace_id"]
    headers = {"Authorization": f"Bearer {user['access_token']}"}

    # Add authorized contact for caller ID identification
    c_res = await client.post(
        f"/api/v1/workspaces/{ws_id}/contacts",
        json={
            "full_name": "Vikram Singh",
            "phone_e164": "+919812345678",
            "language_pref": "hinglish",
            "is_authorized": True,
            "consent_voice": True,
            "consent_recording": False,
        },
        headers=headers,
    )
    assert c_res.status_code == 201

    inbound = await client.post(
        f"/api/v1/voice/twilio/inbound?workspace_id={ws_id}",
        data={"CallSid": "CA123456", "From": "+919812345678", "To": "+14155550100"},
    )
    assert inbound.status_code == 200
    assert "<Stream" in inbound.text
    assert "AI Connect" in inbound.text

    # Call appears in call history with AI disclosure
    calls = (await client.get(f"/api/v1/workspaces/{ws_id}/calls", headers=headers)).json()
    assert len(calls) == 1
    call_id = calls[0]["id"]
    assert calls[0]["ai_disclosed"] is True

    # Consent toggle & human call transfer
    consent_res = await client.post(
        f"/api/v1/workspaces/{ws_id}/voice/calls/{call_id}/consent",
        json={"recording_consent_granted": True},
        headers=headers,
    )
    assert consent_res.status_code == 200
    assert consent_res.json()["recording_consent_granted"] is True

    transfer_res = await client.post(
        f"/api/v1/workspaces/{ws_id}/voice/calls/{call_id}/transfer",
        json={"target_phone": "+919899999999"},
        headers=headers,
    )
    assert transfer_res.status_code == 200
    assert transfer_res.json()["status"] == "transferred"
    assert transfer_res.json()["transferred_to_human"] is True


def test_bidirectional_voice_websocket_stream(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    db_path = tmp_path / "ws_voice.db"
    import app.db.session as session_mod

    # Reset engine/session factory to isolated file DB so HTTP + WS share the same tables
    prev_engine = session_mod._engine
    prev_factory = session_mod._session_factory
    temp_engine = create_async_engine(
        f"sqlite+aiosqlite:///{db_path}", connect_args={"check_same_thread": False}
    )
    session_mod._engine = temp_engine
    session_mod._session_factory = async_sessionmaker(
        bind=temp_engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
    )

    async def fake_generate(*, system_prompt: str, user_prompt: str, temperature: float = 0.3) -> str:
        return "Namaste! Main AI Connect hoon, aapki appointment note kar li hai."

    monkeypatch.setattr(gemini_module.gemini_client, "generate_text", fake_generate)

    try:
        app = create_app()
        with TestClient(app) as tc:
            reg = tc.post(
                "/api/v1/auth/register",
                json={
                    "email": "ws_voice@example.com",
                    "full_name": "Voice Owner",
                    "password": "StrongPass123",
                },
            )
            assert reg.status_code == 201
            ws_id = reg.json()["default_workspace_id"]
            token = reg.json()["access_token"]

            inbound = tc.post(
                f"/api/v1/voice/twilio/inbound?workspace_id={ws_id}",
                data={"CallSid": "CA_WS_1", "From": "+919822223333", "To": "+14155550100"},
            )
            assert inbound.status_code == 200

            calls = tc.get(
                f"/api/v1/workspaces/{ws_id}/calls",
                headers={"Authorization": f"Bearer {token}"},
            ).json()
            call_id = calls[0]["id"]

            with tc.websocket_connect(f"/api/v1/voice/stream/{call_id}") as ws:
                ws.send_json({"event": "start", "start": {"streamSid": "MZ_1"}})
                started = ws.receive_json()
                assert started["event"] == "started"

                ws.send_json({"event": "consent", "granted": True})
                consent_ack = ws.receive_json()
                assert consent_ack["granted"] is True

                ws.send_json(
                    {
                        "event": "media",
                        "transcript_text": "Namaste, mujhe service ke baare mein jaankari chahiye",
                    }
                )
                media_reply = ws.receive_json()
                assert media_reply["event"] == "media"
                assert "AI Connect" in media_reply["reply_text"]

                ws.send_json({"event": "stop", "duration_seconds": 42})
                stopped = ws.receive_json()
                assert stopped["event"] == "stopped"
                assert stopped["status"] == "completed"
                assert stopped["summary"]

            transcript = tc.get(
                f"/api/v1/workspaces/{ws_id}/calls/{call_id}/transcript",
                headers={"Authorization": f"Bearer {token}"},
            ).json()
            assert len(transcript) >= 3
    finally:
        session_mod._engine = prev_engine
        session_mod._session_factory = prev_factory
