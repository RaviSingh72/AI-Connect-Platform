# AI Connect – Smart AI Voice Calling & WhatsApp Platform (`AI-Connect-Platform`)

An AI-powered platform that automates voice calls, WhatsApp conversations, business communication, and customer support using Gemini AI and LangGraph.

**AI Connect** is a production-oriented SaaS communication platform supporting **Personal AI Assistant** and **Business AI Assistant** modes across two exclusive channels:
1. **AI Voice Calling** (Twilio / Exotel WebSocket bidirectional audio streaming)
2. **AI WhatsApp Chatting & Automatic Replies** (Official Meta WhatsApp Business Cloud API only)

---

## Implementation Status (All 8 Phases Complete)

| Phase | Scope | Status |
| :--- | :--- | :--- |
| **Phase 1** | Monorepo structure, JWT auth (Argon2id, refresh rotation, JTI revocation), RBAC, audit logs | **Completed & Tested** |
| **Phase 2** | Full 14-table PostgreSQL schema, Alembic migrations (`0001`, `0002`), live WebSocket dashboard | **Completed & Tested** |
| **Phase 3** | Gemini API & LangGraph shared AI brain (`en`, `hi`, `hinglish`, `bhojpuri`), tool calling | **Completed & Tested** |
| **Phase 4** | Official Meta WhatsApp Cloud API webhooks, HMAC verification, deduplication, human takeover | **Completed & Tested** |
| **Phase 5** | Real-time AI Voice Calling (Twilio/Exotel webhooks, WS bidirectional audio stream, transfer) | **Completed & Tested** |
| **Phase 6** | Shared cross-channel memory (`agent_memory`) & `pgvector` RAG (`knowledge_documents`) | **Completed & Tested** |
| **Phase 7** | React Native (Expo / Android-first) mobile app with FCM push notifications | **Completed & Checked** |
| **Phase 8** | SaaS subscriptions, PII export/deletion controls, Docker/Nginx deployment & docs | **Completed & Tested** |

---

## Repository Structure

```text
ai-connect/
├── .env.example                 # Root environment template
├── .gitignore
├── README.md
├── backend/                     # Python 3.12 + FastAPI + SQLAlchemy 2.0 + LangGraph
├── frontend/                    # Next.js 15 + React 19 + Tailwind CSS v4 (13-section SaaS UI)
├── mobile/                      # React Native / Expo Android-first mobile application
├── infrastructure/              # Docker Compose (Postgres+pgvector, Redis), Dockerfiles, Nginx
└── docs/                        # Architecture, API Reference, Testing & Deployment guides
```

---

## Quick Start

### 1. Environment Variables
```powershell
Copy-Item .env.example .env
```
Configure `JWT_SECRET_KEY`, `ENCRYPTION_KEY`, `DATABASE_URL`, and external API credentials (`GEMINI_API_KEY`, `WHATSAPP_*`, `TWILIO_*` / `EXOTEL_*`). Missing external credentials are reported honestly as `awaiting_configuration` on `GET /api/v1/health`.

### 2. Backend (FastAPI)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

### 3. Frontend (Next.js Dashboard)
```powershell
cd frontend
npm install
npm run dev
```

### 4. Mobile App (Android-First)
```powershell
cd mobile
npm install
npm run android
```

### 5. Production Stack (Docker Compose)
```powershell
cd infrastructure
docker compose up -d --build
```

---

## Documentation Index

- [Architecture Guide](docs/ARCHITECTURE.md)
- [API Reference](docs/API.md)
- [Testing Guide](docs/TESTING.md)
- [Deployment Guide](docs/DEPLOYMENT.md)
- [Implementation Plan](docs/IMPLEMENTATION_PLAN.md)
