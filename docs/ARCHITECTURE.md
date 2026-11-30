# AI Connect — System Architecture

## 1. High-Level Components

- **Web SaaS Dashboard (`frontend/`)**: Next.js 15 App Router, React 19, Tailwind CSS v4. Connects via REST (`/api/v1/*`) and real-time WebSocket (`/api/v1/ws/workspaces/{id}/events`).
- **Mobile App (`mobile/`)**: React Native / Expo (Android-first) with SecureStore JWT storage and Expo/FCM push notifications (`/api/v1/auth/device-token`).
- **API & Realtime Engine (`backend/`)**: FastAPI + SQLAlchemy 2.0 Async + Alembic + PyJWT + Argon2id + Fernet encryption + Sliding-Window Rate Limiter.
- **Shared AI Brain (`backend/app/ai/`)**: LangGraph `StateGraph` backed by Google Gemini (`google-genai`) supporting English, Hindi, Hinglish, and Bhojpuri with explicit AI self-disclosure, consent/permission gating, structured tool execution (`book_appointment`, `capture_lead`, `save_memory_fact`, `request_human_handover`), and cross-channel RAG retrieval.
- **Channels**:
  - **Official Meta WhatsApp Business Cloud API**: `GET/POST /api/v1/whatsapp/webhook` with `X-Hub-Signature-256` HMAC verification, duplicate message ID prevention, multimodal media analysis, approved outbound templates, and human takeover.
  - **Real-Time AI Voice Calling**: Twilio / Exotel webhooks + `WS /api/v1/voice/stream/{call_id}` bidirectional audio streaming, live transcription, recording consent controls, call summary generation, and human call transfer.
- **Database (`PostgreSQL 16 + pgvector` + `Redis 7`)**: 14 tenant-isolated tables with foreign keys, composite indexes, and `EmbeddingVectorType` (`Vector(768)` on PostgreSQL, `JSON` fallback on SQLite).

## 2. Shared Cross-Channel Memory & RAG

Both Voice Calling and WhatsApp read/write to `agent_memory` and `conversations` scoped by `(workspace_id, contact_id)`. Knowledge documents uploaded via `/knowledge/upload` or `/knowledge/text` are chunked, embedded with Gemini `text-embedding-004`, and stored in `knowledge_documents`.
