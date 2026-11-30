# AI Connect — Testing Documentation

## Backend Pytest Suites (`backend/tests/`)

1. `test_phase1_auth_workspaces.py` (10 tests): Health readiness, user registration + Personal workspace provisioning, password complexity, duplicate email checks, JWT login/refresh rotation/logout revocation, Business RBAC & tenant isolation, Personal mode team-invite block, Fernet cipher round-trip, password change, member role/removal guards, rate limiting.
2. `test_phase2_schema_dashboard.py` (3 tests): All 14 SQLAlchemy tables & DB DDL verification, contacts CRUD + consent + tenant isolation, agent settings & analytics overview.
3. `test_phase3_langgraph_gemini.py` (2 tests): Honest `awaiting_configuration` 503 when `GEMINI_API_KEY` is missing, LangGraph multilingual (`bhojpuri`/`hinglish`) intent detection, consent gating, appointment booking tool, AI disclosure guard, and human escalation.
4. `test_phase4_whatsapp.py` (2 tests): Honest `awaiting_configuration` 503 when Meta WhatsApp credentials are missing, `X-Hub-Signature-256` verification, duplicate `wamid` prevention, human takeover suppressing AI auto-reply, and delivery status updates.
5. `test_phase5_voice.py` (3 tests): Honest `awaiting_configuration` 503 when Twilio/Exotel credentials are missing, inbound TwiML generation with AI & recording disclosures, caller identification, consent toggle, human transfer, and live WebSocket bidirectional stream (`start` -> `consent` -> `media` -> `stop` + summary).
6. `test_phase6_memory_rag.py` (2 tests): Secure file upload extension filtering, Markdown ingestion & RAG search, and cross-channel shared memory (Voice appointment retrieved during WhatsApp turn).
7. `test_phase7_8_mobile_billing_privacy.py` (2 tests): Mobile Android push token registration, 4-tier SaaS plan catalog, honest `awaiting_configuration` paid checkout, PII export, and contact data erasure.

## Running Verification

```powershell
# Backend (all 24 tests)
cd backend
.\.venv\Scripts\pytest.exe -v

# Frontend
cd frontend
npm run typecheck
npm run build

# Mobile
cd mobile
npm run typecheck
```
