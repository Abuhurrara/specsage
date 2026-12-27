import pytest
from sqlalchemy.exc import IntegrityError

from app.models import DocumentChunk
from app.providers.fake import FakeProvider
from app.rag.retrieval import retrieve
from app.services.workspaces import LOCAL_WORKSPACE_ID


async def search(sessions, question, workspace_id=LOCAL_WORKSPACE_ID, vector_text=None, **options):
    fake = FakeProvider()
    async with sessions() as session:
        return await retrieve(
            session,
            workspace_id=workspace_id,
            question=question,
            question_vector=await fake.embed_question(vector_text or question),
            **{"embedding_model": fake.model_id, "limit": 5, **options},
        )


async def test_best_match_comes_first(sessions, add_document):
    await add_document("The office opens at nine.", "hours.txt")
    await add_document("Annual leave is 25 days.", "leave.txt")
    results = await search(sessions, "How many days of annual leave?")
    assert results[0].document_name == "leave.txt"
    assert results[0].similarity > results[-1].similarity


async def test_keyword_search_finds_exact_codes(sessions, add_document):
    await add_document("Error E4711 means the filter is blocked.", "errors.txt")
    results = await search(sessions, "E4711", vector_text="something unrelated")
    assert results[0].keyword_match


async def test_english_stemming(sessions, add_document):
    await add_document("Employees are reimbursed for travelling.", "travel.txt")
    results = await search(sessions, "reimbursement of travel", vector_text="unrelated")
    assert results[0].keyword_match


@pytest.mark.parametrize("question", ["ما هي الإجازات؟", "الاجازه", "إجازة", "بالإجازة", "٢٥"])
async def test_arabic_word_forms_match(sessions, add_document, question):
    await add_document("مدة الإجازة السنوية هي 25 يومًا.", "leave.txt")
    results = await search(sessions, question, vector_text="unrelated")
    assert results[0].keyword_match


@pytest.mark.parametrize("question", ["'; DROP TABLE documents; --", "a & | ! ( ) :*", "؟", "\\'"])
async def test_special_characters_are_safe(sessions, add_document, question):
    await add_document("Some text here.")
    assert len(await search(sessions, question)) == 1


async def test_never_returns_another_workspace(sessions, add_document, other_workspace):
    await add_document("Salary table for managers.", "secret.txt", workspace_id=other_workspace)
    await add_document("The office opens at nine.", "hours.txt")
    names = {p.document_name for p in await search(sessions, "salary table for managers")}
    assert names == {"hours.txt"}


async def test_ignores_vectors_from_another_model(sessions, add_document):
    await add_document("Annual leave is 25 days.")
    assert await search(sessions, "annual leave", embedding_model="fake:other") == []


async def test_database_refuses_chunks_in_the_wrong_workspace(
    sessions, add_document, other_workspace
):
    document = await add_document("Some text here.")
    async with sessions() as session:
        session.add(
            DocumentChunk(
                document_id=document.id,
                workspace_id=other_workspace,
                position=99,
                content="x",
                search="",
            )
        )
        with pytest.raises(IntegrityError):
            await session.commit()
