import uuid

import pytest
from sqlalchemy import func, select

from app.models import DocumentChunk, DocumentFile
from tests.files import make_docx, make_pdf

URL = "/api/v1/documents"


async def upload(client, data: bytes, name: str):
    return await client.post(URL, files={"file": (name, data)})


async def test_upload_is_queued(client):
    response = await upload(client, make_pdf(["Hello from page one."]), "guide.pdf")
    assert response.status_code == 202
    body = response.json()
    assert (body["name"], body["file_type"], body["status"]) == ("guide.pdf", "pdf", "queued")

    listing = (await client.get(URL)).json()
    assert listing["total"] == 1
    assert listing["items"][0]["id"] == body["id"]


@pytest.mark.parametrize(
    ("data", "name", "status", "code"),
    [
        (b"", "a.txt", 422, "empty_document"),
        (b"\x89PNG\r\n\x1a\n\x00", "a.pdf", 415, "unsupported_file_type"),
        (b"plain text", "a.pdf", 415, "file_type_mismatch"),
        (make_docx([("Normal", "x")]), "a.txt", 415, "file_type_mismatch"),
        (b"a" * (1024 * 1024 + 1), "a.txt", 413, "file_too_large"),
        (b"a" * (3 * 1024 * 1024), "a.txt", 413, "file_too_large"),
    ],
)
async def test_rejected_uploads(client, data, name, status, code):
    response = await upload(client, data, name)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert (await client.get(URL)).json()["total"] == 0


async def test_oversized_upload_without_content_length(client):
    async def body():
        for _ in range(30):
            yield b"a" * 100_000

    response = await client.post(
        URL, content=body(), headers={"content-type": "multipart/form-data; boundary=x"}
    )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "file_too_large"


async def test_same_file_twice(client):
    assert (await upload(client, b"Some policy text.", "a.txt")).status_code == 202
    response = await upload(client, b"Some policy text.", "b.txt")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "duplicate_document"


async def test_file_name_is_cleaned(client):
    response = await upload(client, b"Some text.", "../../etc/سياسة\u202e الإجازات.txt")
    assert response.json()["name"] == "سياسة الإجازات.txt"


async def test_missing_file_is_a_clean_error(client):
    response = await client.post(URL)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"


async def test_download_original(client):
    data = make_pdf(["Hello from page one."])
    document_id = (await upload(client, data, "دليل.pdf")).json()["id"]
    response = await client.get(f"{URL}/{document_id}/file")
    assert response.content == data
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"].startswith("inline; filename*=UTF-8''%D8")
    assert response.headers["x-content-type-options"] == "nosniff"


async def test_delete_removes_file_chunks_and_vectors(client, add_document, sessions):
    document = await add_document("Annual leave is 25 days.")
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(DocumentChunk)) == 1

    assert (await client.delete(f"{URL}/{document.id}")).status_code == 204
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(DocumentChunk)) == 0
        assert await session.scalar(select(func.count()).select_from(DocumentFile)) == 0
    assert (await client.get(f"{URL}/{document.id}")).status_code == 404
    assert (await client.delete(f"{URL}/{document.id}")).status_code == 404


async def test_unknown_and_malformed_ids(client):
    missing = await client.get(f"{URL}/{uuid.uuid4()}")
    assert (missing.status_code, missing.json()["error"]["code"]) == (404, "document_not_found")
    assert (await client.get(f"{URL}/not-an-id")).status_code == 422


async def test_other_workspace_is_invisible(client, add_document, other_workspace, sessions):
    document = await add_document("Secret salary table.", workspace_id=other_workspace)
    async with sessions() as session:
        chunk_id = await session.scalar(select(DocumentChunk.id))

    assert (await client.get(URL)).json() == {"items": [], "total": 0}
    for path in ("", "/file", f"/passages/{chunk_id}"):
        assert (await client.get(f"{URL}/{document.id}{path}")).status_code == 404
    assert (await client.delete(f"{URL}/{document.id}")).status_code == 404
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(DocumentChunk)) == 1
