from fastapi import APIRouter

from app.api.v1 import (
    ai,
    analytics,
    auth,
    billing,
    calls,
    contacts,
    health,
    memory,
    privacy,
    settings,
    voice,
    whatsapp,
    workspaces,
    ws,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(workspaces.router)
api_router.include_router(contacts.router)
api_router.include_router(settings.router)
api_router.include_router(calls.router)
api_router.include_router(analytics.router)
api_router.include_router(ai.router)
api_router.include_router(whatsapp.router)
api_router.include_router(voice.router)
api_router.include_router(memory.router)
api_router.include_router(billing.router)
api_router.include_router(privacy.router)
api_router.include_router(ws.router)
