# How SpecSage works

A document is prepared once, after upload. Every question then searches the
prepared passages and answers only from what it finds.

```mermaid
flowchart LR
  subgraph Upload
    A[File] --> B[Read text and pages] --> C[Split into passages] --> D[Create vectors] --> E[(PostgreSQL)]
  end
  subgraph Question
    Q[Question] --> V[Create vector] --> S[Search by meaning and by words]
    E --> S --> R[Score passages] --> G[Write answer] --> K[Check citations]
    R -- nothing relevant --> N[Not found]
    K -- no valid citation --> N
  end
```

## Preparing a document

1. **Upload.** The API checks the file, stores it and queues it. A separate
   worker does the rest, so the upload returns at once.
2. **Read.** The worker extracts headings and paragraphs with their page numbers.
3. **Split.** Text is split into passages of up to 1,400 characters. A passage
   never crosses a section, and is cited on the page where it starts.
4. **Create vectors.** Each passage is sent to the embedding model as
   `title: <document name> - <section> | text: <passage>`, 16 at a time. The model
   returns 1,536 numbers that represent its meaning.
5. **Store.** PostgreSQL keeps the passage, its page, its section, its vector and
   a word index. The document is then ready.

## Answering a question

1. **Check access.** The caller, the workspace and the usage limits are checked.
2. **Complete the question.** In a longer chat, "How do I request it?" is
   rewritten as "How do I request annual leave?".
3. **Create a vector.** The question goes to the same embedding model.
4. **Search twice.** One search compares vectors to find similar meaning. The
   other looks for the same words, which suits codes and names. The two rankings
   are merged into up to 20 candidates from this workspace only.
5. **Score.** A small model scores each candidate from 0 to 10. At most six, with
   a score of 4 or higher, are kept. If none are left, the answer is "not found".
6. **Write.** The main model receives only those numbered passages and must cite
   one after every fact.
7. **Check.** Citations to passages that were not provided are removed. An answer
   without a valid citation is replaced with "not found".

## Changing the embedding model

Vectors from different models cannot be compared. Each document records the model
that created its vectors, and questions are refused until documents made with
another model are re-indexed:

```bash
docker compose run --rm api python -m app.reindex
```

## Where to find it

| Step | Code |
| --- | --- |
| Reading files | `backend/app/rag/parsing.py`, `pdf_text.py` |
| Splitting | `backend/app/rag/chunking.py` |
| Processing uploads | `backend/app/services/ingestion.py` |
| Embedding and AI models | `backend/app/providers/` |
| Search | `backend/app/rag/retrieval.py` |
| Scoring | `backend/app/rag/rerank.py` |
| Citation checks | `backend/app/rag/citations.py` |
| Question flow | `backend/app/services/answering.py` |
| Access and limits | `backend/app/api/deps.py`, `backend/app/services/limits.py` |
| Website | `frontend/src/` |
| Tools for AI assistants | `backend/mcp_server/` |
