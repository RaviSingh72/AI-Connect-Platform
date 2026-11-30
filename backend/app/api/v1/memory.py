from datetime import datetime
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, get_workspace_context, require_workspace_roles
from app.db.models.knowledge import AgentMemory, KnowledgeDocument, MemoryType
from app.db.models.workspace import WorkspaceRole
from app.db.session import get_db
from app.services.audit_service import record_audit_log
from app.services.rag_service import (
    add_contact_memory,
    extract_text_from_upload,
    ingest_knowledge_document,
    retrieve_shared_context,
)

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["Memory & RAG Knowledge Base"])

ALLOWED_EXTENSIONS = {".txt", ".md", ".pdf", ".json"}
MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB


class MemoryCreateRequest(BaseModel):
    contact_id: UUID | None = None
    conversation_id: UUID | None = None
    channel_source: str = Field(default="whatsapp", pattern="^(voice|whatsapp|manual)$")
    memory_type: MemoryType = MemoryType.FACT
    content: str = Field(min_length=2, max_length=2000)
    importance: float = Field(default=0.75, ge=0.0, le=1.0)


class MemoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    contact_id: UUID | None
    conversation_id: UUID | None
    channel_source: str
    memory_type: MemoryType
    content: str
    importance: float
    created_at: datetime


class KnowledgeTextRequest(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    content: str = Field(min_length=10, max_length=50000)


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    contact_id: UUID | None = None
    top_k: int = Field(default=4, ge=1, le=20)


class KnowledgeDocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    parent_id: UUID | None
    title: str
    source_type: str
    chunk_index: int
    content: str
    created_at: datetime


@router.get("/memory", response_model=list[MemoryResponse])
async def list_memories(
    contact_id: UUID | None = Query(default=None),
    channel_source: str | None = Query(default=None),
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: AsyncSession = Depends(get_db),
) -> list[MemoryResponse]:
    stmt = select(AgentMemory).where(AgentMemory.workspace_id == ctx.workspace.id)
    if contact_id:
        stmt = stmt.where(AgentMemory.contact_id == contact_id)
    if channel_source:
        stmt = stmt.where(AgentMemory.channel_source == channel_source)
    stmt = stmt.order_by(AgentMemory.created_at.desc()).limit(100)
    rows = (await db.scalars(stmt)).all()
    return [MemoryResponse.model_validate(r) for r in rows]


@router.post("/memory", response_model=MemoryResponse, status_code=status.HTTP_201_CREATED)
async def create_memory(
    payload: MemoryCreateRequest,
    ctx: WorkspaceContext = Depends(
        require_workspace_roles(WorkspaceRole.OWNER, WorkspaceRole.ADMIN, WorkspaceRole.AGENT)
    ),
    db: AsyncSession = Depends(get_db),
) -> MemoryResponse:
    mem = await add_contact_memory(
        db,
        workspace_id=ctx.workspace.id,
        contact_id=payload.contact_id,
        conversation_id=payload.conversation_id,
        channel_source=payload.channel_source,
        memory_type=payload.memory_type,
        content=payload.content,
        importance=payload.importance,
    )
    return MemoryResponse.model_validate(mem)


@router.delete("/memory/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_memory(
    memory_id: UUID,
    ctx: WorkspaceContext = Depends(
        require_workspace_roles(WorkspaceRole.OWNER, WorkspaceRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> None:
    mem = await db.scalar(
        select(AgentMemory).where(
            AgentMemory.id == memory_id, AgentMemory.workspace_id == ctx.workspace.id
        )
    )
    if mem is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory item not found.")
    await db.delete(mem)
    await db.commit()


@router.get("/knowledge", response_model=list[KnowledgeDocumentResponse])
async def list_knowledge(
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: AsyncSession = Depends(get_db),
) -> list[KnowledgeDocumentResponse]:
    stmt = (
        select(KnowledgeDocument)
        .where(KnowledgeDocument.workspace_id == ctx.workspace.id)
        .order_by(KnowledgeDocument.created_at.desc(), KnowledgeDocument.chunk_index.asc())
        .limit(200)
    )
    rows = (await db.scalars(stmt)).all()
    return [KnowledgeDocumentResponse.model_validate(r) for r in rows]


@router.post(
    "/knowledge/text",
    response_model=list[KnowledgeDocumentResponse],
    status_code=status.HTTP_201_CREATED,
)
async def create_knowledge_from_text(
    payload: KnowledgeTextRequest,
    request: Request,
    ctx: WorkspaceContext = Depends(
        require_workspace_roles(WorkspaceRole.OWNER, WorkspaceRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> list[KnowledgeDocumentResponse]:
    docs = await ingest_knowledge_document(
        db,
        workspace_id=ctx.workspace.id,
        title=payload.title.strip(),
        source_type="text",
        raw_text=payload.content,
    )
    await record_audit_log(
        db,
        action="knowledge.text_added",
        resource_type="knowledge_document",
        resource_id=str(docs[0].id) if docs else None,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    return [KnowledgeDocumentResponse.model_validate(d) for d in docs]


@router.post(
    "/knowledge/upload",
    response_model=list[KnowledgeDocumentResponse],
    status_code=status.HTTP_201_CREATED,
)
async def upload_knowledge_file(
    request: Request,
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    ctx: WorkspaceContext = Depends(
        require_workspace_roles(WorkspaceRole.OWNER, WorkspaceRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> list[KnowledgeDocumentResponse]:
    safe_name = Path(file.filename or "upload.txt").name
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{ext}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}",
        )

    raw_bytes = await file.read()
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Uploaded file exceeds 5 MB limit.",
        )

    extracted = extract_text_from_upload(safe_name, raw_bytes)
    if not extracted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not extract readable text from uploaded file.",
        )

    docs = await ingest_knowledge_document(
        db,
        workspace_id=ctx.workspace.id,
        title=(title or safe_name)[:200],
        source_type=ext.lstrip("."),
        raw_text=extracted,
        metadata={"original_filename": safe_name, "size_bytes": len(raw_bytes)},
    )
    await record_audit_log(
        db,
        action="knowledge.file_uploaded",
        resource_type="knowledge_document",
        resource_id=str(docs[0].id) if docs else None,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    return [KnowledgeDocumentResponse.model_validate(d) for d in docs]


@router.post("/knowledge/search")
async def search_knowledge_and_memory(
    payload: KnowledgeSearchRequest,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await retrieve_shared_context(
        db,
        workspace_id=ctx.workspace.id,
        contact_id=payload.contact_id,
        query=payload.query,
        top_k=payload.top_k,
    )


@router.delete("/knowledge/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_knowledge(
    doc_id: UUID,
    ctx: WorkspaceContext = Depends(
        require_workspace_roles(WorkspaceRole.OWNER, WorkspaceRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> None:
    doc = await db.scalar(
        select(KnowledgeDocument).where(
            KnowledgeDocument.id == doc_id, KnowledgeDocument.workspace_id == ctx.workspace.id
        )
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    await db.execute(
        delete(KnowledgeDocument).where(
            KnowledgeDocument.workspace_id == ctx.workspace.id,
            (KnowledgeDocument.id == doc_id) | (KnowledgeDocument.parent_id == doc_id),
        )
    )
    await db.commit()
