# AI Connect — Complete API Reference

Base URL: `/api/v1`

## Health & Readiness
- `GET /health` — Service health, DB check, Redis mode, and honest integration readiness (`configured` / `awaiting_configuration`).

## Auth & Mobile Push (`/auth`)
- `POST /auth/register` — Register user, hash password (Argon2id), create Personal workspace + `AgentSettings` + `Free` `Subscription`.
- `POST /auth/login` — Authenticate & issue JWT access/refresh tokens.
- `POST /auth/refresh` — Rotate refresh token (revokes used JTI).
- `POST /auth/logout` — Revoke access & refresh JTIs.
- `GET /auth/me` — Get current user profile.
- `POST /auth/change-password` — Update password.
- `POST /auth/device-token` — Register Android/iOS push notification token.

## Workspaces, Contacts, Settings & Analytics (`/workspaces/{workspace_id}`)
- `GET/POST /workspaces`, `GET/PATCH /workspaces/{workspace_id}`, `GET/POST/PATCH/DELETE /workspaces/{workspace_id}/members`, `GET /workspaces/{workspace_id}/audit-logs`
- `GET/POST/PATCH/DELETE /workspaces/{workspace_id}/contacts`
- `GET/PATCH /workspaces/{workspace_id}/settings`
- `GET /workspaces/{workspace_id}/calls`, `GET /workspaces/{workspace_id}/calls/{call_id}/transcript`
- `GET /workspaces/{workspace_id}/analytics/overview`
- `WS /ws/workspaces/{workspace_id}/events?token=<JWT>` — Live workspace event stream.

## Shared AI Brain (`/workspaces/{workspace_id}/ai`)
- `GET /ai/status` — Gemini & LangGraph readiness.
- `POST /ai/respond` — Invoke LangGraph shared AI agent (`en`, `hi`, `hinglish`, `bhojpuri`). Returns `503 awaiting_configuration` if `GEMINI_API_KEY` is missing.

## Official Meta WhatsApp Cloud API
- `GET /whatsapp/webhook` — Meta `hub.challenge` verification.
- `POST /whatsapp/webhook` — `X-Hub-Signature-256` verified webhook for inbound text/audio/image/document, duplicate prevention, delivery statuses, and AI auto-reply.
- `GET/POST /workspaces/{workspace_id}/whatsapp/accounts` — Encrypted credential storage.
- `GET /workspaces/{workspace_id}/whatsapp/conversations` & `.../messages`
- `POST /workspaces/{workspace_id}/whatsapp/send` — Text, media, or approved template (`503 awaiting_configuration` if credentials missing).
- `POST /workspaces/{workspace_id}/whatsapp/conversations/{conversation_id}/takeover` & `/release`

## Real-Time AI Voice Calling
- `POST /voice/twilio/inbound?workspace_id=...` & `POST /voice/exotel/inbound?workspace_id=...`
- `WS /voice/stream/{call_id}` — Bidirectional audio streaming, live STT/LLM/TTS turns, recording consent updates, and call summarization.
- `POST /workspaces/{workspace_id}/voice/outbound` (`503 awaiting_configuration` if provider credentials missing)
- `POST /workspaces/{workspace_id}/voice/calls/{call_id}/consent` & `/transfer`

## Memory, RAG Knowledge Base, Billing & Privacy
- `GET/POST/DELETE /workspaces/{workspace_id}/memory`
- `GET /workspaces/{workspace_id}/knowledge`, `POST /knowledge/text`, `POST /knowledge/upload`, `POST /knowledge/search`, `DELETE /knowledge/{doc_id}`
- `GET /billing/plans`, `GET /workspaces/{workspace_id}/subscription`, `POST /workspaces/{workspace_id}/subscription/checkout`
- `GET /workspaces/{workspace_id}/privacy/contacts/{contact_id}/export`, `DELETE /workspaces/{workspace_id}/privacy/contacts/{contact_id}/erase`
