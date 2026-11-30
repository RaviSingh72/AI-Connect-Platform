import hashlib
import math
from uuid import UUID

from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.gemini_client import GeminiNotConfiguredError, gemini_client
from app.db.models.knowledge import AgentMemory, KnowledgeDocument, MemoryType


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def chunk_text(text: str, chunk_size: int = 800, overlap: int = 120) -> list[str]:
    clean = " ".join(text.split())
    if not clean:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(clean):
        end = min(start + chunk_size, len(clean))
        chunks.append(clean[start:end])
        if end == len(clean):
            break
        start = max(end - overlap, start + 1)
    return chunks


def extract_text_from_upload(filename: str, raw_bytes: bytes) -> str:
    lower = filename.lower()
    if lower.endswith(".pdf"):
        from io import BytesIO

        reader = PdfReader(BytesIO(raw_bytes))
        return "\n".join((page.extract_text() or "") for page in reader.pages).strip()
    return raw_bytes.decode("utf-8", errors="ignore").strip()


async def try_embed(text: str) -> list[float] | None:
    if not gemini_client.is_configured():
        return None
    try:
        return await gemini_client.embed_text(text)
    except GeminiNotConfiguredError:
        return None


async def ingest_knowledge_document(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    title: str,
    source_type: str,
    raw_text: str,
    metadata: dict | None = None,
) -> list[KnowledgeDocument]:
    chunks = chunk_text(raw_text)
    if not chunks:
        return []

    file_hash = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
    created: list[KnowledgeDocument] = []
    parent_id: UUID | None = None

    for idx, chunk in enumerate(chunks):
        emb = await try_embed(chunk)
        doc = KnowledgeDocument(
            workspace_id=workspace_id,
            parent_id=parent_id,
            title=title,
            source_type=source_type,
            file_hash=file_hash,
            chunk_index=idx,
            content=chunk,
            metadata_json=metadata or {},
            embedding=emb,
        )
        db.add(doc)
        await db.flush()
        if idx == 0:
            parent_id = doc.id
        created.append(doc)
    await db.commit()
    return created


async def retrieve_shared_context(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    contact_id: UUID | None,
    query: str,
    top_k: int = 4,
) -> dict:
    """Retrieve cross-channel contact memories and workspace RAG knowledge snippets."""
    mem_stmt = select(AgentMemory).where(AgentMemory.workspace_id == workspace_id)
    if contact_id:
        mem_stmt = mem_stmt.where(AgentMemory.contact_id == contact_id)
    mem_stmt = mem_stmt.order_by(AgentMemory.importance.desc(), AgentMemory.created_at.desc()).limit(10)
    memories = list((await db.scalars(mem_stmt)).all())

    query_embedding = await try_embed(query)
    docs = list(
        (
            await db.scalars(
                select(KnowledgeDocument).where(KnowledgeDocument.workspace_id == workspace_id)
            )
        ).all()
    )

    scored_docs: list[tuple[float, KnowledgeDocument]] = []
    query_terms = {w.lower() for w in query.split() if len(w) > 2}

    for doc in docs:
        if query_embedding and doc.embedding:
            score = cosine_similarity(query_embedding, doc.embedding)
        else:
            # Lexical overlap fallback when Gemini embedding key is not configured
            doc_lower = doc.content.lower() + " " + doc.title.lower()
            matches = sum(1 for term in query_terms if term in doc_lower)
            score = matches / max(len(query_terms), 1)
        if score > 0:
            scored_docs.append((score, doc))

    scored_docs.sort(key=lambda pair: pair[0], reverse=True)
    top_docs = [doc for _, doc in scored_docs[:top_k]]

    return {
        "memories": [
            {
                "id": str(m.id),
                "channel": m.channel_source,
                "type": m.memory_type.value,
                "content": m.content,
            }
            for m in memories
        ],
        "knowledge": [
            {
                "id": str(d.id),
                "title": d.title,
                "chunk_index": d.chunk_index,
                "content": d.content,
            }
            for d in top_docs
        ],
    }


async def add_contact_memory(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    contact_id: UUID | None,
    conversation_id: UUID | None,
    channel_source: str,
    memory_type: MemoryType,
    content: str,
    importance: float = 0.75,
) -> AgentMemory:
    emb = await try_embed(content)
    mem = AgentMemory(
        workspace_id=workspace_id,
        contact_id=contact_id,
        conversation_id=conversation_id,
        channel_source=channel_source,
        memory_type=memory_type,
        content=content,
        importance=importance,
        embedding=emb,
    )
    db.add(mem)
    await db.commit()
    await db.refresh(mem)
    return mem
