"""Document operations. Every query is limited to one workspace."""

import hashlib
import re
import uuid
from collections.abc import Sequence
from http import HTTPStatus

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.models import Document, DocumentChunk, DocumentFile
from app.rag.parsing import DocumentError, detect_file_type
from app.rag.text import clean_text
from app.services.access import Principal
from app.services.limits import use_daily_allowance

_EXTENSIONS = {"pdf": (".pdf",), "docx": (".docx",), "txt": (".txt", ".text", ".md")}


def _not_found() -> AppError:
    return AppError("document_not_found", "The document does not exist.", HTTPStatus.NOT_FOUND)


def clean_file_name(name: str | None) -> str:
    base = re.split(r"[\\/]", name or "")[-1]
    base = " ".join(re.sub(r"[\x00-\x1f\x7f]", "", clean_text(base)).split())
    if len(base) > 255:
        stem, dot, extension = base.rpartition(".")
        base = f"{stem[: 254 - len(extension)]}{dot}{extension}" if stem else base[:255]
    return base or "document"


async def create_document(
    session: AsyncSession,
    member: Principal,
    settings: Settings,
    file_name: str | None,
    data: bytes,
) -> Document:
    name = clean_file_name(file_name)
    if not data:
        raise AppError("empty_document", "The file is empty.", HTTPStatus.UNPROCESSABLE_ENTITY)
    try:
        file_type = detect_file_type(data)
    except DocumentError as exc:
        raise AppError(exc.code, exc.message, HTTPStatus.UNSUPPORTED_MEDIA_TYPE) from exc
    if not name.lower().endswith(_EXTENSIONS[file_type]):
        raise AppError(
            "file_type_mismatch",
            f"The file name does not match its content, which is {file_type.upper()}.",
            HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
        )

    # This also locks the counter, so parallel uploads are checked one after another.
    await use_daily_allowance(
        session,
        f"daily-uploads:{member.workspace_id}",
        settings.daily_uploads,
        "Your workspace has reached its upload limit for today.",
    )
    stored = await session.scalar(
        select(func.count())
        .select_from(Document)
        .where(Document.workspace_id == member.workspace_id)
    )
    if (stored or 0) >= settings.max_documents:
        raise AppError(
            "too_many_documents",
            f"A workspace can hold {settings.max_documents} documents. Delete some first.",
            HTTPStatus.CONFLICT,
        )

    document = Document(
        workspace_id=member.workspace_id,
        uploaded_by=member.user_id,
        name=name,
        file_type=file_type,
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
    )
    session.add(document)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise AppError(
            "duplicate_document", "This file has already been uploaded.", HTTPStatus.CONFLICT
        ) from exc
    session.add(DocumentFile(document_id=document.id, content=data))
    await session.commit()
    await session.refresh(document)
    return document


async def list_documents(
    session: AsyncSession, workspace_id: uuid.UUID, limit: int, offset: int
) -> tuple[Sequence[Document], int]:
    mine = Document.workspace_id == workspace_id
    total = await session.scalar(select(func.count()).select_from(Document).where(mine))
    rows = await session.scalars(
        select(Document)
        .where(mine)
        .order_by(Document.created_at.desc(), Document.id)
        .limit(limit)
        .offset(offset)
    )
    return rows.all(), total or 0


async def get_document(
    session: AsyncSession, workspace_id: uuid.UUID, document_id: uuid.UUID
) -> Document:
    document = await session.scalar(
        select(Document).where(Document.id == document_id, Document.workspace_id == workspace_id)
    )
    if document is None:
        raise _not_found()
    return document


async def get_file(
    session: AsyncSession, workspace_id: uuid.UUID, document_id: uuid.UUID
) -> tuple[Document, bytes]:
    document = await get_document(session, workspace_id, document_id)
    data = await session.scalar(
        select(DocumentFile.content).where(DocumentFile.document_id == document.id)
    )
    if data is None:
        raise _not_found()
    return document, data


async def get_passage(
    session: AsyncSession, workspace_id: uuid.UUID, document_id: uuid.UUID, chunk_id: uuid.UUID
) -> tuple[Document, DocumentChunk]:
    document = await get_document(session, workspace_id, document_id)
    chunk = await session.scalar(
        select(DocumentChunk).where(
            DocumentChunk.id == chunk_id,
            DocumentChunk.document_id == document_id,
            DocumentChunk.workspace_id == workspace_id,
        )
    )
    if chunk is None:
        raise AppError("passage_not_found", "The passage does not exist.", HTTPStatus.NOT_FOUND)
    return document, chunk


def can_delete(caller: Principal, document: Document) -> bool:
    """Owners can delete any document. Members can delete the ones they uploaded."""
    return caller.user_id is not None and (
        caller.is_owner or document.uploaded_by == caller.user_id
    )


async def delete_document(session: AsyncSession, member: Principal, document_id: uuid.UUID) -> None:
    """Delete the file, its chunks and its vectors. The database cascades from the document."""
    document = await get_document(session, member.workspace_id, document_id)
    if not can_delete(member, document):
        raise AppError(
            "not_allowed",
            "Only an owner or the person who uploaded a document can delete it.",
            HTTPStatus.FORBIDDEN,
        )
    await session.delete(document)
    await session.commit()
