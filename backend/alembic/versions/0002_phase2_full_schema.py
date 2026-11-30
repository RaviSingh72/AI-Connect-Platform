"""Phase 2: Full 14-table schema (contacts, agent_settings, conversations, calls, call_transcripts, whatsapp_accounts, whatsapp_messages, agent_memory, knowledge_documents, subscriptions)

Revision ID: 0002_phase2
Revises: 0001_phase1
Create Date: 2026-11-30
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.db.base import EmbeddingVectorType

revision: str = "0002_phase2"
down_revision: Union[str, None] = "0001_phase1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "contacts",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "workspace_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("full_name", sa.String(length=140), nullable=False),
        sa.Column("phone_e164", sa.String(length=32), nullable=False),
        sa.Column("whatsapp_wa_id", sa.String(length=64), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("language_pref", sa.String(length=24), nullable=False, server_default="hinglish"),
        sa.Column("is_authorized", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("consent_voice", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("consent_whatsapp", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("consent_recording", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("workspace_id", "phone_e164", name="uq_contact_workspace_phone"),
    )
    op.create_index("ix_contacts_workspace_id", "contacts", ["workspace_id"])
    op.create_index("ix_contacts_phone_e164", "contacts", ["phone_e164"])
    op.create_index("ix_contacts_workspace_wa", "contacts", ["workspace_id", "whatsapp_wa_id"])
    op.create_index("ix_contacts_workspace_authorized", "contacts", ["workspace_id", "is_authorized"])

    op.create_table(
        "agent_settings",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "workspace_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("assistant_name", sa.String(length=80), nullable=False),
        sa.Column("default_language", sa.String(length=24), nullable=False),
        sa.Column("supported_languages", sa.JSON(), nullable=False),
        sa.Column("ai_disclosure_text", sa.String(length=320), nullable=False),
        sa.Column("recording_disclosure_text", sa.String(length=320), nullable=False),
        sa.Column("require_manual_approval", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("auto_reply_whatsapp", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("auto_answer_voice", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("escalation_phone", sa.String(length=32), nullable=True),
        sa.Column("system_prompt_override", sa.Text(), nullable=True),
        sa.Column("business_profile", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("workspace_id", name="uq_agent_settings_workspace"),
    )
    op.create_index("ix_agent_settings_workspace_id", "agent_settings", ["workspace_id"])

    op.create_table(
        "conversations",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "workspace_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "contact_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("contacts.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "channel",
            sa.Enum("voice", "whatsapp", "unified", name="channel_type"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum("active", "human_takeover", "closed", name="conversation_status"),
            nullable=False,
        ),
        sa.Column(
            "assigned_member_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("workspace_members.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("language", sa.String(length=24), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("context_json", sa.JSON(), nullable=False),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_conversations_workspace_id", "conversations", ["workspace_id"])
    op.create_index("ix_conversations_contact_id", "conversations", ["contact_id"])
    op.create_index("ix_conversations_workspace_contact", "conversations", ["workspace_id", "contact_id"])
    op.create_index("ix_conversations_workspace_status", "conversations", ["workspace_id", "status"])

    op.create_table(
        "calls",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "workspace_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "contact_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("contacts.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "conversation_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("conversations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("provider_call_sid", sa.String(length=120), unique=True, nullable=True),
        sa.Column(
            "direction",
            sa.Enum("inbound", "outbound", name="call_direction"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "initiated",
                "ringing",
                "in_progress",
                "transferred",
                "completed",
                "failed",
                name="call_status",
            ),
            nullable=False,
        ),
        sa.Column("from_number", sa.String(length=32), nullable=False),
        sa.Column("to_number", sa.String(length=32), nullable=False),
        sa.Column("language", sa.String(length=24), nullable=False),
        sa.Column("ai_disclosed", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("recording_consent_granted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("transferred_to_human", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("duration_seconds", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_calls_workspace_created", "calls", ["workspace_id", "created_at"])
    op.create_index("ix_calls_workspace_status", "calls", ["workspace_id", "status"])

    op.create_table(
        "call_transcripts",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "call_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("calls.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "workspace_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "speaker",
            sa.Enum("caller", "ai", "human_agent", "system", name="transcript_speaker"),
            nullable=False,
        ),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("language", sa.String(length=24), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("sequence_index", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_call_transcripts_call_seq", "call_transcripts", ["call_id", "sequence_index"])

    op.create_table(
        "whatsapp_accounts",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "workspace_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("phone_number_id", sa.String(length=80), unique=True, nullable=False),
        sa.Column("waba_id", sa.String(length=80), nullable=False),
        sa.Column("display_phone_number", sa.String(length=32), nullable=False),
        sa.Column("verify_token_encrypted", sa.Text(), nullable=False),
        sa.Column("access_token_encrypted", sa.Text(), nullable=False),
        sa.Column("app_secret_encrypted", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_whatsapp_accounts_workspace_id", "whatsapp_accounts", ["workspace_id"])

    op.create_table(
        "whatsapp_messages",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "workspace_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "whatsapp_account_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("whatsapp_accounts.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "conversation_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("conversations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "contact_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("contacts.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("provider_message_id", sa.String(length=160), unique=True, nullable=True),
        sa.Column(
            "direction",
            sa.Enum("inbound", "outbound", name="wa_message_direction"),
            nullable=False,
        ),
        sa.Column(
            "message_type",
            sa.Enum("text", "audio", "image", "document", "template", name="wa_message_type"),
            nullable=False,
        ),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("media_url", sa.Text(), nullable=True),
        sa.Column("media_mime_type", sa.String(length=120), nullable=True),
        sa.Column("template_name", sa.String(length=120), nullable=True),
        sa.Column(
            "status",
            sa.Enum("received", "queued", "sent", "delivered", "read", "failed", name="wa_message_status"),
            nullable=False,
        ),
        sa.Column("raw_payload", sa.JSON(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_wa_messages_workspace_created", "whatsapp_messages", ["workspace_id", "created_at"])
    op.create_index("ix_wa_messages_conversation_created", "whatsapp_messages", ["conversation_id", "created_at"])

    op.create_table(
        "agent_memory",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "workspace_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "contact_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("contacts.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "conversation_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("conversations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("channel_source", sa.String(length=24), nullable=False),
        sa.Column(
            "memory_type",
            sa.Enum("fact", "preference", "lead", "appointment", "summary", name="memory_type"),
            nullable=False,
        ),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("importance", sa.Float(), nullable=False),
        sa.Column("embedding", EmbeddingVectorType(768), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_agent_memory_workspace_contact", "agent_memory", ["workspace_id", "contact_id"])

    op.create_table(
        "knowledge_documents",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "workspace_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "parent_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("knowledge_documents.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("file_hash", sa.String(length=64), nullable=True),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("embedding", EmbeddingVectorType(768), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_knowledge_docs_workspace_parent", "knowledge_documents", ["workspace_id", "parent_id"])

    op.create_table(
        "subscriptions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "workspace_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "plan_tier",
            sa.Enum("free", "personal_pro", "business_starter", "business_scale", name="plan_tier"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum("active", "trialing", "past_due", "canceled", name="subscription_status"),
            nullable=False,
        ),
        sa.Column("monthly_voice_minutes_limit", sa.Integer(), nullable=False),
        sa.Column("monthly_voice_minutes_used", sa.Integer(), nullable=False),
        sa.Column("monthly_whatsapp_messages_limit", sa.Integer(), nullable=False),
        sa.Column("monthly_whatsapp_messages_used", sa.Integer(), nullable=False),
        sa.Column("knowledge_docs_limit", sa.Integer(), nullable=False),
        sa.Column("current_period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("external_customer_id", sa.String(length=120), nullable=True),
        sa.Column("external_subscription_id", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("workspace_id", name="uq_subscription_workspace"),
    )


def downgrade() -> None:
    op.drop_table("subscriptions")
    op.drop_table("knowledge_documents")
    op.drop_table("agent_memory")
    op.drop_table("whatsapp_messages")
    op.drop_table("whatsapp_accounts")
    op.drop_table("call_transcripts")
    op.drop_table("calls")
    op.drop_table("conversations")
    op.drop_table("agent_settings")
    op.drop_table("contacts")
