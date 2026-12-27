import uuid
from http import HTTPStatus
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, File, Query, Response, UploadFile

from app.api.deps import MemberDep, RateLimiterDep, ReaderDep, SessionDep, SettingsDep
from app.core.errors import AppError
from app.models import Document
from app.schemas.documents import DocumentList, DocumentOut, PassageOut
from app.services import documents
from app.services.access import Principal
from app.services.limits import HOUR

router = APIRouter(prefix="/documents", tags=["documents"])

_MEDIA_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "txt": "text/plain; charset=utf-8",
}


def _document_out(document: Document, caller: Principal) -> DocumentOut:
    result = DocumentOut.model_validate(document)
    result.can_delete = documents.can_delete(caller, document)
    return result


@router.post("", status_code=HTTPStatus.ACCEPTED)
async def upload_document(
    file: Annotated[UploadFile, File()],
    session: SessionDep,
    member: MemberDep,
    settings: SettingsDep,
    limiter: RateLimiterDep,
) -> DocumentOut:
    """Upload a PDF, DOCX or TXT file. Processing continues in the background."""
    await limiter.check((f"upload:{member.actor}", settings.uploads_per_hour, HOUR))
    data = await file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise AppError(
            "file_too_large",
            f"The file is larger than {settings.max_upload_mb} MB.",
            413,
        )
    document = await documents.create_document(session, member, settings, file.filename, data)
    return _document_out(document, member)


@router.get("")
async def list_documents(
    session: SessionDep,
    reader: ReaderDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
) -> DocumentList:
    items, total = await documents.list_documents(session, reader.workspace_id, limit, offset)
    return DocumentList(items=[_document_out(item, reader) for item in items], total=total)


@router.get("/{document_id}")
async def get_document(
    document_id: uuid.UUID, session: SessionDep, reader: ReaderDep
) -> DocumentOut:
    document = await documents.get_document(session, reader.workspace_id, document_id)
    return _document_out(document, reader)


@router.get("/{document_id}/file")
async def get_file(document_id: uuid.UUID, session: SessionDep, reader: ReaderDep) -> Response:
    """The original file. PDFs open in the browser; add #page=5 to open a cited page."""
    document, data = await documents.get_file(session, reader.workspace_id, document_id)
    disposition = "inline" if document.file_type == "pdf" else "attachment"
    return Response(
        data,
        media_type=_MEDIA_TYPES[document.file_type],
        headers={
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(document.name)}",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/{document_id}/passages/{passage_id}")
async def get_passage(
    document_id: uuid.UUID, passage_id: uuid.UUID, session: SessionDep, reader: ReaderDep
) -> PassageOut:
    """The source text behind a citation."""
    document, chunk = await documents.get_passage(
        session, reader.workspace_id, document_id, passage_id
    )
    return PassageOut(
        id=chunk.id,
        document_id=document.id,
        document_name=document.name,
        page=chunk.page,
        section=chunk.section,
        content=chunk.content,
    )


@router.delete("/{document_id}", status_code=HTTPStatus.NO_CONTENT)
async def delete_document(document_id: uuid.UUID, session: SessionDep, member: MemberDep) -> None:
    """Delete a document together with its passages and vectors.

    Owners can delete any document. Members can delete the ones they uploaded.
    """
    await documents.delete_document(session, member, document_id)
