import re
from typing import Any, TypedDict
from uuid import UUID

from langgraph.graph import END, StateGraph
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.gemini_client import GeminiNotConfiguredError, gemini_client
from app.ai.prompts import build_system_prompt
from app.ai.tools import (
    book_appointment,
    capture_lead,
    lookup_authorized_contact,
    request_human_handover,
    save_memory_fact,
)
from app.db.models.agent_settings import AgentSettings
from app.db.models.conversation import Conversation, ConversationStatus
from app.db.models.knowledge import MemoryType
from app.db.models.workspace import Workspace, WorkspaceMode
from app.services.rag_service import retrieve_shared_context


class AgentState(TypedDict, total=False):
    workspace_id: str
    workspace_mode: str
    channel: str
    user_message: str
    contact_id: str | None
    conversation_id: str | None
    caller_phone: str | None
    language: str
    intent: str
    permitted: bool
    block_reason: str | None
    human_escalated: bool
    requires_manual_approval: bool
    context_memories: list[dict[str, Any]]
    context_knowledge: list[dict[str, Any]]
    tool_events: list[dict[str, Any]]
    reply_text: str | None
    status: str  # "ok" | "blocked" | "escalated" | "awaiting_configuration"
    assistant_name: str
    ai_disclosure_text: str
    business_profile: dict[str, Any]
    system_prompt_override: str | None


def detect_language(text: str, default_lang: str = "hinglish") -> str:
    lower = text.lower()
    if any("\u0900" <= ch <= "\u097f" for ch in text):
        if any(w in text for w in ["रउआ", "बा", "का हाल", "हमरा", "बानी"]):
            return "bhojpuri"
        return "hi"
    bhojpuri_markers = {"raua", "ka haal", "hamra", "bani", "kahe", "batai", "kaisen"}
    if any(m in lower for m in bhojpuri_markers):
        return "bhojpuri"
    hinglish_markers = {"namaste", "kaise", "aap", "mujhe", "chahiye", "haan", "nahi", "bhai", "madad"}
    if any(m in lower for m in hinglish_markers):
        return "hinglish"
    return default_lang if default_lang in {"en", "hi", "hinglish", "bhojpuri"} else "en"


def detect_intent(text: str) -> str:
    lower = text.lower()
    if any(k in lower for k in ["human", "agent", "person", "insaan", "manager", "transfer", "complaint"]):
        return "human_escalation"
    if any(k in lower for k in ["book", "appointment", "schedule", "meeting", "slot"]):
        return "appointment_booking"
    if any(k in lower for k in ["price", "quote", "demo", "buy", "interested", "plan", "cost"]):
        return "lead_inquiry"
    return "general_query"


def build_ai_graph(db: AsyncSession):
    """Build the workspace-aware LangGraph workflow bound to an async DB session."""

    async def detect_intent_and_language(state: AgentState) -> AgentState:
        wid = UUID(state["workspace_id"])
        settings_row = await db.scalar(
            select(AgentSettings).where(AgentSettings.workspace_id == wid)
        )
        workspace = await db.scalar(select(Workspace).where(Workspace.id == wid))

        default_lang = settings_row.default_language if settings_row else "hinglish"
        detected_lang = state.get("language") or detect_language(
            state["user_message"], default_lang=default_lang
        )
        intent = detect_intent(state["user_message"])

        return {
            "workspace_mode": workspace.mode.value if workspace else "personal",
            "language": detected_lang,
            "intent": intent,
            "assistant_name": settings_row.assistant_name if settings_row else "AI Connect Assistant",
            "ai_disclosure_text": (
                settings_row.ai_disclosure_text
                if settings_row
                else "Hello, I am AI Connect, an AI assistant."
            ),
            "requires_manual_approval": (
                settings_row.require_manual_approval if settings_row else False
            ),
            "business_profile": settings_row.business_profile if settings_row else {},
            "system_prompt_override": settings_row.system_prompt_override if settings_row else None,
            "tool_events": [],
        }

    async def validate_permissions(state: AgentState) -> AgentState:
        wid = UUID(state["workspace_id"])
        conv_id = UUID(state["conversation_id"]) if state.get("conversation_id") else None
        contact_id = UUID(state["contact_id"]) if state.get("contact_id") else None

        if conv_id:
            conv = await db.scalar(
                select(Conversation).where(
                    Conversation.id == conv_id, Conversation.workspace_id == wid
                )
            )
            if conv and conv.status == ConversationStatus.HUMAN_TAKEOVER:
                return {
                    "permitted": False,
                    "human_escalated": True,
                    "status": "escalated",
                    "block_reason": "Conversation is currently under human takeover.",
                }

        if not contact_id and state.get("caller_phone"):
            contact = await lookup_authorized_contact(
                db, workspace_id=wid, phone_e164=state["caller_phone"]
            )
            if contact:
                contact_id = contact.id
                if not contact.is_authorized:
                    return {
                        "contact_id": str(contact.id),
                        "permitted": False,
                        "status": "blocked",
                        "block_reason": "Contact is not authorized for AI automation.",
                    }
                if state["channel"] == "voice" and not contact.consent_voice:
                    return {
                        "contact_id": str(contact.id),
                        "permitted": False,
                        "status": "blocked",
                        "block_reason": "Contact has not granted voice calling consent.",
                    }
                if state["channel"] == "whatsapp" and not contact.consent_whatsapp:
                    return {
                        "contact_id": str(contact.id),
                        "permitted": False,
                        "status": "blocked",
                        "block_reason": "Contact has not granted WhatsApp consent.",
                    }

        return {
            "contact_id": str(contact_id) if contact_id else None,
            "permitted": True,
            "human_escalated": False,
        }

    async def retrieve_context(state: AgentState) -> AgentState:
        if not state.get("permitted", False):
            return {}
        wid = UUID(state["workspace_id"])
        cid = UUID(state["contact_id"]) if state.get("contact_id") else None
        ctx = await retrieve_shared_context(
            db, workspace_id=wid, contact_id=cid, query=state["user_message"]
        )
        return {
            "context_memories": ctx["memories"],
            "context_knowledge": ctx["knowledge"],
        }

    async def execute_tools_and_generate(state: AgentState) -> AgentState:
        if not state.get("permitted", False):
            return {}

        wid = UUID(state["workspace_id"])
        cid = UUID(state["contact_id"]) if state.get("contact_id") else None
        conv_id = UUID(state["conversation_id"]) if state.get("conversation_id") else None
        tool_events = list(state.get("tool_events", []))

        # Handle human escalation directly with deterministic safety
        if state.get("intent") == "human_escalation":
            res = await request_human_handover(
                db,
                workspace_id=wid,
                conversation_id=conv_id,
                reason=f"User requested human assistance: {state['user_message'][:120]}",
            )
            tool_events.append({"tool": "request_human_handover", "result": res})
            await db.commit()
            return {
                "human_escalated": True,
                "status": "escalated",
                "tool_events": tool_events,
                "reply_text": (
                    f"{state['ai_disclosure_text']} I am transferring you to a human team member now."
                ),
            }

        # Execute structured business/personal tools when intent matches
        if state.get("intent") == "appointment_booking" and not state.get("requires_manual_approval"):
            res = await book_appointment(
                db,
                workspace_id=wid,
                contact_id=cid,
                conversation_id=conv_id,
                channel_source=state["channel"],
                requested_slot="To be confirmed",
                purpose=state["user_message"][:160],
            )
            tool_events.append({"tool": "book_appointment", "result": res})
        elif state.get("intent") == "lead_inquiry":
            res = await capture_lead(
                db,
                workspace_id=wid,
                contact_id=cid,
                conversation_id=conv_id,
                channel_source=state["channel"],
                summary=state["user_message"][:200],
            )
            tool_events.append({"tool": "capture_lead", "result": res})
        elif cid:
            await save_memory_fact(
                db,
                workspace_id=wid,
                contact_id=cid,
                conversation_id=conv_id,
                channel_source=state["channel"],
                memory_type=MemoryType.FACT,
                content=f"[{state['channel']}] User message: {state['user_message'][:220]}",
                importance=0.5,
            )

        mode_enum = (
            WorkspaceMode.BUSINESS
            if state.get("workspace_mode") == "business"
            else WorkspaceMode.PERSONAL
        )
        system_prompt = build_system_prompt(
            assistant_name=state.get("assistant_name", "AI Connect Assistant"),
            mode=mode_enum,
            channel=state["channel"],
            language=state.get("language", "hinglish"),
            ai_disclosure_text=state.get("ai_disclosure_text", ""),
            business_profile=state.get("business_profile"),
            system_prompt_override=state.get("system_prompt_override"),
        )
        user_prompt = (
            f"Shared Contact Memory: {state.get('context_memories', [])}\n"
            f"Knowledge Base Snippets: {state.get('context_knowledge', [])}\n"
            f"Executed Tools: {tool_events}\n"
            f"Manual Approval Required: {state.get('requires_manual_approval', False)}\n"
            f"Incoming User Message: {state['user_message']}"
        )

        try:
            reply = await gemini_client.generate_text(
                system_prompt=system_prompt, user_prompt=user_prompt
            )
        except GeminiNotConfiguredError:
            await db.commit()
            return {
                "status": "awaiting_configuration",
                "tool_events": tool_events,
                "reply_text": None,
                "block_reason": "GEMINI_API_KEY is not configured.",
            }

        await db.commit()
        return {
            "status": "ok",
            "tool_events": tool_events,
            "reply_text": reply,
        }

    async def enforce_safety_and_escalation(state: AgentState) -> AgentState:
        reply = state.get("reply_text")
        if state.get("status") == "ok" and reply:
            has_disclosure = bool(
                re.search(
                    r"\b(ai assistant|ai connect|artificial intelligence)\b",
                    reply.lower(),
                )
            )
            if not has_disclosure:
                reply = f"[{state.get('assistant_name', 'AI Connect')} - AI Assistant] {reply}"
            return {"reply_text": reply}
        return {}

    graph = StateGraph(AgentState)
    graph.add_node("detect_intent_and_language", detect_intent_and_language)
    graph.add_node("validate_permissions", validate_permissions)
    graph.add_node("retrieve_context", retrieve_context)
    graph.add_node("execute_tools_and_generate", execute_tools_and_generate)
    graph.add_node("enforce_safety_and_escalation", enforce_safety_and_escalation)

    graph.set_entry_point("detect_intent_and_language")
    graph.add_edge("detect_intent_and_language", "validate_permissions")
    graph.add_edge("validate_permissions", "retrieve_context")
    graph.add_edge("retrieve_context", "execute_tools_and_generate")
    graph.add_edge("execute_tools_and_generate", "enforce_safety_and_escalation")
    graph.add_edge("enforce_safety_and_escalation", END)

    return graph.compile()


async def run_shared_ai_agent(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    channel: str,
    user_message: str,
    contact_id: UUID | None = None,
    conversation_id: UUID | None = None,
    caller_phone: str | None = None,
    language: str | None = None,
) -> AgentState:
    compiled = build_ai_graph(db)
    initial_state: AgentState = {
        "workspace_id": str(workspace_id),
        "channel": channel,
        "user_message": user_message,
        "contact_id": str(contact_id) if contact_id else None,
        "conversation_id": str(conversation_id) if conversation_id else None,
        "caller_phone": caller_phone,
    }
    if language:
        initial_state["language"] = language
    return await compiled.ainvoke(initial_state)
