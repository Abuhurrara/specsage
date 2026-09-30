# SpecSage

**A hands-on RAG project:** ask questions about authentication specs (JWT) and get answers grounded in a real document — with citations.

Built as a 7-day learning path from embeddings → vector DB → chunking → retrieval → generation → citations → a Flask API.

---

## What is SpecSage?

SpecSage is a small **Retrieval-Augmented Generation (RAG)** system:

1. Load a JWT spec into a vector database (Chroma)
2. When you ask a question, find the closest passages by meaning
3. Ask Gemini to answer **only** from those passages
4. Show which chunks were used (citations)

```
spec file → chunk → embed → store in Chroma
                              ↓
question → embed → retrieve → Gemini → answer + sources
```

---

## What I learned (7 days)

| Day | File | Concept |
|-----|------|---------|
| 1 | `day1_embeddings.py` | Text becomes a vector (embedding) |
| 2 | `day2_chroma.py` | Store & search vectors with Chroma |
| 3 | `day3_chunking.py` | Split long text with overlap |
| 4 | `day4_load_spec.py` | Load a real spec: chunk → embed → store → query |
| 5 | `day5_generate.py` | Full RAG: retrieve + LLM answer |
| 6 | `day6_citations.py` | Answer with `[1]`/`[2]` + Sources list |
| 7 | `app.py` | Same RAG brain as a Flask HTTP API |

Shared helper: `embeddings.py` — one `embed()` for the whole project.

---

## Tech stack

- **Python 3.12+**
- **Google Gemini** (`google-genai`) — embeddings + generation
- **ChromaDB** — persistent vector store (`specsage_db/`)
- **Flask** — Day 7 API
- **python-dotenv** — `GEMINI_API_KEY` from `.env`

---

## Setup

```bash
git clone https://github.com/Abuhurrara/specsage.git
cd specsage
python3.12 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Create a `.env` file:

```
GEMINI_API_KEY=your_key_here
```

---

## How to run

### Lessons (terminal)

```bash
python day1_embeddings.py
python day2_chroma.py
python day3_chunking.py
python day4_load_spec.py   # loads jwt_spec.txt into Chroma
python day5_generate.py    # interactive Q&A
python day6_citations.py   # Q&A + citations
```

### Day 7 — API

```bash
python app.py
```

```bash
# Health check
curl http://localhost:5000/

# Ask a question
curl -X POST http://localhost:5000/ask \
  -H "Content-Type: application/json" \
  -d '{"question":"when should a JWT be rejected for being too old?"}'
```

Example response shape:

```json
{
  "question": "...",
  "answer": "... [1]",
  "sources": [
    {"citation": 1, "chunk_id": "chunk_3", "preview": "..."}
  ]
}
```

---

## Project layout

```
specsage/
├── embeddings.py       # shared embed() + Gemini client
├── jwt_spec.txt        # source document
├── day1_embeddings.py
├── day2_chroma.py
├── day3_chunking.py
├── day4_load_spec.py
├── day5_generate.py
├── day6_citations.py
├── app.py              # Flask API (Day 7)
├── requirements.txt
└── .env                # not committed (API key)
```

`specsage_db/` is created at runtime and gitignored.

---

## Core idea: `embed()`

`embed(text)` turns a string into a list of numbers (a **vector**).

| Benefit | Why it matters |
|---------|----------------|
| Meaning search | Match “too old” to the `exp` claim even if words differ |
| One shared function | Same model/client everywhere — no copy-paste bugs |
| Store once, ask many | Embed chunks once; only embed each new question |

Without embeddings, you only have exact keyword search. With them, you search by **meaning**.

---

## RAG in one sentence

> **Retrieve the best passages from your docs, then generate an answer from those passages — don’t invent from thin air.**

---

## License / notes

Learning / portfolio project. Requires a Gemini API key. Free-tier quotas may rate-limit if you re-embed often.
