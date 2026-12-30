# SpecSage

[![CI](https://github.com/Abuhurrara/specsage/actions/workflows/ci.yml/badge.svg)](https://github.com/Abuhurrara/specsage/actions/workflows/ci.yml)

Ask questions about your company documents, in English or Arabic, and get
answers with citations to the exact page.

SpecSage is an independently built product. The website, the API and the integrations
below work today.

- **Ask and check.** Answers appear as they are written. Each citation opens the
  passage it came from, with its page number and a link to that page of the PDF.
- **Say so when it is not there.** If the documents do not hold the answer,
  SpecSage says it was not found.
- **English and Arabic.** Questions, documents and the whole website, with a
  right-to-left layout for Arabic.
- **See what is missing.** The dashboard shows questions, response time, ratings
  and the questions that found no answer.
- **Use it from other tools.** A REST API, an n8n workflow with Telegram alerts, and
  an MCP server for AI assistants, all read-only.

## Quick start

You need Docker and a free
[Gemini API key](https://aistudio.google.com/apikey).

```bash
cp .env.example .env   # then add your GEMINI_API_KEY
docker compose up --build
```

Open <http://localhost:3000>, create an account, upload a document and ask about
it. Without a Gemini key the website opens, but documents cannot be processed.

> On Gemini's free tier, Google may use submitted content to improve its
> products. Do not upload confidential documents with a free key.

## Using the API

The API runs at <http://localhost:8000>, with interactive documentation at
<http://localhost:8000/docs>. Owners can create an API key under Settings. The
same from a terminal, where the key is also shown only once:

```bash
API=http://localhost:8000/api/v1

curl -c cookies.txt $API/auth/register -H "Content-Type: application/json" \
  -d '{"email": "you@example.com", "password": "choose-a-long-one"}'

# Changes made with the cookie also need this token.
CSRF=$(curl -s -b cookies.txt $API/me | sed 's/.*"csrf_token":"\([^"]*\)".*/\1/')

curl -b cookies.txt -H "X-CSRF-Token: $CSRF" -F "file=@policy.pdf" $API/documents

curl -b cookies.txt -H "X-CSRF-Token: $CSRF" $API/workspace/api-keys \
  -H "Content-Type: application/json" -d '{"name": "My script"}'
```

Ask a question with the key:

```bash
curl $API/ask -H "Authorization: Bearer specsage_..." \
  -H "Content-Type: application/json" \
  -d '{"question": "How many days of annual leave do I get?"}'
```

[Using the API](docs/api.md) covers answers, search, errors and limits.

## Integrations

| Connect | How |
| --- | --- |
| Your own program | [REST API](docs/api.md) with an API key |
| n8n and Telegram | [Workflow to import](integrations/n8n/README.md): returns cited answers, and alerts you when nothing is found |
| AI assistants such as Claude | [MCP server](docs/ai-assistants.md) with search, ask and list tools |

## How it works

See [How SpecSage works](docs/how-it-works.md) for the path from an uploaded file to
a cited answer.

## Deployment

[Deploying a free demo](docs/deployment.md) puts SpecSage online with Vercel, Render and
Neon, and explains the limits of their free plans.

## Security

- Passwords are hashed with Argon2. Session tokens, invitations and API keys are
  stored only as hashes.
- Sessions use an httpOnly cookie. Requests that change data need a CSRF token
  and must come from an allowed website.
- Every document and chat query is limited to one workspace on the server.
- Chats are private to the person who started them, with one exception: owners see
  the text of questions that found no answer, without a name, so they know which
  documents are missing.
- Owners manage members, invitations and API keys. Members upload documents and
  delete their own.
- API keys can read documents, search and ask questions. They cannot upload
  documents, delete them or manage the workspace. Integrations use the same keys.
- Sign-ups, sign-in attempts, questions and uploads are limited. See `.env.example`.

There is no email service. If someone forgets their password, an administrator
sets a new one, which also signs that person out everywhere:

```bash
docker compose run --rm api python -m app.admin reset-password sara@example.com
```

## Answer quality

A set of 44 questions in English and Arabic checks whether SpecSage finds the right page,
answers and cites correctly, and says "not found" when it should. Results with
`gemini-3.5-flash-lite`:

| Measure | Result |
| --- | --- |
| Right page found | 32 of 32 |
| Expected facts in the answer | 31 of 32 |
| Citations that point to a right page | 34 of 34 |
| "Not found" when the documents hold no answer | 12 of 12 |
| Everything right | 43 of 44 |

This is a small set of questions about four sample documents, so your own documents can
give different results. [Answer quality](docs/evals.md) lists every question, the mistake
and the limits.

To measure it yourself, add `GEMINI_API_KEY` to `.env` and run:

```bash
docker compose up -d --wait db
cd backend
uv run python -m evals --report
```

## Development

GitHub runs all checks below on every push. None of them needs an API key.

Backend:

```bash
docker compose up -d --wait db
cd backend
uv sync
uv run pytest
uv run ruff check .
uv run mypy
```

Tests use a separate `specsage_test` database and never call a real AI service.

Website, with the API running on port 8000:

```bash
cd frontend
npm ci
npm run dev
npm run lint
npm run typecheck
npm test
```

Browser tests need the whole product running with a stand-in for the AI. Stop your
own copy first, because they use the same ports:

```bash
docker compose -p specsage-test -f docker-compose.yml -f docker-compose.test.yml up -d --build --wait
cd frontend
npx playwright install chromium
npm run e2e
```

See the [changelog](CHANGELOG.md) for what works so far.

## Known limitations

- Email addresses are not verified, and there is no two-factor sign-in.
- Scanned PDFs are rejected with an explanation. There is no built-in OCR.
- Word files have no fixed pages, so their citations show the section instead.
- Arabic PDFs with several text columns may be read in the wrong order.
- Arabic keyword search does not connect irregular plurals such as عقد and عقود.
  Finding those depends on vector search.

## License

MIT. See [LICENSE](LICENSE).
