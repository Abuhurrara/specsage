# Changelog

Nothing has been released yet. This lists what works on the development branch.

## Unreleased

### Documents and answers

- Upload PDF, Word and text files in English or Arabic. A background worker reads them
  and continues after a restart.
- Search by meaning and by exact words together, then score the passages that were found.
- Answers cite the document and page. Citations to passages that were not provided are
  removed, and an answer without a valid citation becomes "not found".
- Answers use the language of the question, even when the document is in another one.
- Gemini by default, which has a free tier, or OpenAI. Changing the embedding model
  requires re-indexing, so vectors from different models never mix.

### Accounts and security

- Accounts, workspaces, single-use invitations, and owner and member roles.
- Every document and chat query is limited to one workspace.
- CSRF and origin checks, and read-only API keys that can be revoked at any time.
  Session tokens, invitations and keys are stored only as hashes.
- Limits on sign-ups, sign-in attempts, questions and uploads.

### Website

- Landing page, sign-in, documents, chat, dashboard and settings.
- Answers appear as they are written. Each citation opens its passage and links to that
  page of the PDF.
- The dashboard shows questions, response time, ratings and unanswered questions from
  stored data.
- English and Arabic, with a right-to-left layout, on phones and computers.

### Integrations

- `POST /api/v1/search` returns passages without writing an answer.
- An n8n workflow that returns cited answers and alerts Telegram when nothing is found.
- An MCP server that lets AI assistants ask, search and list documents, but not change
  them.

### Hosting

- The API and the worker can run as one small service, for hosts with a single free
  machine. `render.yaml` and a guide describe a free demo with Render, Neon and Vercel.

### Quality checks

- An evaluation with 44 questions in English and Arabic, scored by fixed rules. It
  continues where it stopped when a free tier's limit is reached.
- GitHub checks style, types, database migrations, all tests and the Docker images on
  every push.
- A heading without text of its own is no longer stored as a separate passage.

### Not verified yet

- Answer quality with a real AI model. The evaluation is ready but has not been run.
- Alerts through the real Telegram service. Tests used a local stand-in.
- The MCP server inside a specific assistant. It was tested with a standard MCP client.
