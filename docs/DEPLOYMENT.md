# AI Connect — Production Deployment Guide

## 1. Prerequisites

- Docker Engine & Docker Compose (`v2+`)
- Domain with TLS/HTTPS (required for Meta WhatsApp webhooks and Twilio/Exotel `wss://` audio streams)
- Credentials for:
  - `GEMINI_API_KEY` (Google AI Studio / Gemini API)
  - Meta WhatsApp Business Cloud API (`WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET`)
  - Twilio (`TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_PHONE_NUMBER`) or Exotel (`EXOTEL_SID`, `EXOTEL_API_KEY`, `EXOTEL_API_TOKEN`, `EXOTEL_CALLER_ID`)

## 2. Environment Configuration

```bash
cp .env.example .env
```

Set `APP_ENV=production`, `DEBUG=false`, strong `JWT_SECRET_KEY`, valid `ENCRYPTION_KEY`, `PUBLIC_BASE_URL=https://api.yourdomain.com`, and PostgreSQL + Redis connection strings. The backend enforces strong secrets on startup when `APP_ENV` is `staging` or `production`.

## 3. Database Migration (PostgreSQL + pgvector)

Enable `pgvector` extension on PostgreSQL before running migrations:

```sql
CREATE EXTENSION IF NOT EXISTS vector;
```

Run Alembic migrations:

```bash
cd backend
alembic upgrade head
```

## 4. Docker Compose Launch

```bash
cd infrastructure
docker compose up -d --build
```

## 5. Webhook Registration

- **Meta WhatsApp Webhook URL**: `https://api.yourdomain.com/api/v1/whatsapp/webhook`
- **Twilio Voice Inbound Webhook**: `https://api.yourdomain.com/api/v1/voice/twilio/inbound?workspace_id=<WORKSPACE_UUID>`
- **Exotel Voice Inbound Webhook**: `https://api.yourdomain.com/api/v1/voice/exotel/inbound?workspace_id=<WORKSPACE_UUID>`
