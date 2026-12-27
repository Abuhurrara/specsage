# SpecSage

Ask questions about your company documents, in English or Arabic, and get
answers with citations to the exact page.

SpecSage is an independently built product and is under active development. The
backend works today. Sign-in, the web interface and integrations are not built
yet, so run it on your own machine only.

## Quick start

You need Docker and a free
[Gemini API key](https://aistudio.google.com/apikey).

```bash
cp .env.example .env   # then add your GEMINI_API_KEY
docker compose up --build
```

The API runs at <http://localhost:8000>, with interactive documentation at
<http://localhost:8000/docs>.

```bash
curl -F "file=@policy.pdf" http://localhost:8000/api/v1/documents

curl http://localhost:8000/api/v1/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "How many days of annual leave do I get?"}'
```

> On Gemini's free tier, Google may use submitted content to improve its
> products. Do not upload confidential documents with a free key.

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

- Scanned PDFs are rejected with an explanation. There is no built-in OCR.
- Word files have no fixed pages, so their citations show the section instead.
- Arabic PDFs with several text columns may be read in the wrong order.
- Arabic keyword search does not connect irregular plurals such as عقد and عقود.
  Finding those depends on vector search.

## License

MIT. See [LICENSE](LICENSE).
