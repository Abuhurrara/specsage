import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    file_type: Literal["pdf", "docx", "txt"]
    size_bytes: int
    page_count: int | None
    status: Literal["queued", "processing", "ready", "failed"]
    error_code: str | None
    error_message: str | None
    created_at: datetime
    processed_at: datetime | None
    can_delete: bool = False  # for the caller


class DocumentList(BaseModel):
    items: list[DocumentOut]
    total: int


class PassageOut(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    document_name: str
    page: int | None
    section: str | None
    content: str
