# Using the API

The API answers questions about the documents of one workspace. This page covers what
other programs need. The full description is at `/docs` on a running installation, for
example <http://localhost:8000/docs>.

## API keys

An owner creates a key in SpecSage under Settings. It is shown once. Send it with every
request:

```
Authorization: Bearer specsage_...
```

A key belongs to one workspace and cannot reach any other. It can list and read
documents, search and ask. It cannot upload or delete documents, or manage the workspace.
Revoking a key stops it at once. Keep keys on a server, never in a web page.

## Ask a question

`POST /api/v1/ask`

```bash
curl http://localhost:8000/api/v1/ask \
  -H "Authorization: Bearer specsage_..." -H "Content-Type: application/json" \
  -d '{"question": "How many days of annual leave do I get?"}'
```

```json
{
  "conversation_id": "5f0c...",
  "message_id": "a81e...",
  "status": "answered",
  "answer": "Full-time employees receive 25 days of annual leave per year. [1]",
  "citations": [
    {
      "number": 1,
      "chunk_id": "0b7d...",
      "document_id": "c196...",
      "document_name": "policy.pdf",
      "page": 3,
      "section": "2. Annual Leave"
    }
  ],
  "duration_ms": 1840
}
```

- `status` is `not_found` when the documents do not hold the answer. `citations` is then
  empty. Check it before you use the answer.
- `page` is `null` for files without fixed pages, such as Word files.
- To ask a follow-up question, send the `conversation_id` with it.
- `POST /api/v1/ask/stream` takes the same body and sends the answer in pieces, as
  server-sent events: `progress`, `delta`, then `done` or `error`.

## Search without an answer

`POST /api/v1/search` returns the closest passages, best first. `limit` can be 1 to 10.

```bash
curl http://localhost:8000/api/v1/search \
  -H "Authorization: Bearer specsage_..." -H "Content-Type: application/json" \
  -d '{"query": "annual leave", "limit": 3}'
```

Each result has `document_name`, `page`, `section` and the passage in `content`.

## Documents

| Request | Returns |
| --- | --- |
| `GET /api/v1/documents` | Names, page counts and status. Use `limit` and `offset` for more |
| `GET /api/v1/documents/{document_id}/file` | The original file |
| `GET /api/v1/documents/{document_id}/passages/{chunk_id}` | The passage behind a citation |

## Errors and limits

Every error has the same shape:

```json
{"error": {"code": "too_many_requests", "message": "...", "request_id": "..."}}
```

| Status | Meaning |
| --- | --- |
| 401 | The key is missing, wrong or revoked |
| 403 | API keys may not do this |
| 409 | No document is ready to use yet |
| 422 | The request is not valid |
| 429 | A limit was reached. `Retry-After` says how many seconds to wait |
| 502, 503, 504 | The AI service refused, is busy or did not respond in time |

By default, a key can send 10 questions or searches a minute, and a workspace 100 a day.
Both are settings in `.env`.
