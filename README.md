# SpecSage

Ask questions about your company documents, in English or Arabic, and get
answers with citations to the exact page.

SpecSage is an independently built product and is under active development. The
backend works today, including accounts and workspaces. The web interface and
ready-made integrations are not built yet.

## Quick start

You need Docker and a free
[Gemini API key](https://aistudio.google.com/apikey).

```bash
cp .env.example .env   # then add your GEMINI_API_KEY
docker compose up --build
```

The API runs at <http://localhost:8000>, with interactive documentation at
<http://localhost:8000/docs>.

Create an account, then an API key. The key is shown once:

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

> On Gemini's free tier, Google may use submitted content to improve its
> products. Do not upload confidential documents with a free key.

## How it works

See [How SpecSage works](docs/how-it-works.md) for the path from an uploaded file to
a cited answer.

## Security

- Passwords are hashed with Argon2. Session tokens, invitations and API keys are
  stored only as hashes.
- Sessions use an httpOnly cookie. Requests that change data need a CSRF token
  and must come from an allowed website.
- Every document and chat query is limited to one workspace on the server. Chats
  are private to the person who started them.
- Owners manage members, invitations and API keys. Members upload documents and
  delete their own.
- API keys can read documents and ask questions. They cannot upload documents,
  delete them or manage the workspace.
- Sign-in attempts, questions and uploads are limited. See `.env.example`.

There is no email service. If someone forgets their password, an administrator
sets a new one, which also signs that person out everywhere:

```bash
docker compose run --rm api python -m app.admin reset-password sara@example.com
```

## Development

```bash
docker compose up -d --wait db
cd backend
uv sync
uv run pytest
uv run ruff check .
uv run mypy
```

Tests use a separate `specsage_test` database and never call a real AI service.

## Known limitations

- Email addresses are not verified, and there is no two-factor sign-in.
- Scanned PDFs are rejected with an explanation. There is no built-in OCR.
- Word files have no fixed pages, so their citations show the section instead.
- Arabic PDFs with several text columns may be read in the wrong order.
- Arabic keyword search does not connect irregular plurals such as عقد and عقود.
  Finding those depends on vector search.

## License

MIT. See [LICENSE](LICENSE).
