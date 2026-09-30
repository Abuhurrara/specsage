import chromadb
from google import genai
import os
from dotenv import load_dotenv
from flask import Flask, request, jsonify

load_dotenv()
client_ai = genai.Client(api_key=os.environ["GEMINI_API_KEY"])


def embed(text: str):
    result = client_ai.models.embed_content(
        model="gemini-embedding-2",
        contents=text,
    )
    return list(result.embeddings[0].values)


def chunk_text(text, chunk_size=600, overlap=100):
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunk = text[start:end]
        chunks.append(chunk.strip())
        start = end - overlap
    return chunks


client = chromadb.PersistentClient(path="specsage_db")

SYSTEM_PROMPT = """You are SpecSage, an assistant that explains
authentication specs (JWT, OAuth, OIDC) in simple, clear language.

You will be given numbered passages from the real spec, like [1], [2].

Rules:
- Answer ONLY using the given passages.
- When you use a fact from a passage, add its number in brackets right
  after the sentence, like this: "A token expires based on the exp
  claim [1]."
- If the passages don't answer the question, say so honestly.
- Keep the answer short and in plain English."""


# ── Setup: build the database once, only if it's empty ──
def ensure_database_loaded():
    collection = client.get_or_create_collection(name="jwt_spec")

    if collection.count() > 0:
        print(f"Database already loaded with {collection.count()} chunks.")
        return

    print("Loading spec into database for the first time...")
    with open("jwt_spec.txt", "r") as f:
        spec_text = f.read()

    chunks = chunk_text(spec_text)
    for i, chunk in enumerate(chunks):
        collection.add(
            ids=[f"chunk_{i}"],
            embeddings=[embed(chunk)],
            documents=[chunk]
        )
    print(f"Stored {len(chunks)} chunks.")


# ── Core RAG function, same as Day 6 ──
def ask_specsage(question: str):
    collection = client.get_collection(name="jwt_spec")

    results = collection.query(
        query_embeddings=[embed(question)],
        n_results=2
    )

    chunk_ids = results["ids"][0]
    chunk_texts = results["documents"][0]

    numbered_passages = ""
    for i, text in enumerate(chunk_texts, start=1):
        numbered_passages += f"[{i}] {text}\n\n"

    prompt = f"""Passages:

{numbered_passages}
Question: {question}

Answer using only the passages above, citing [1] or [2] as needed."""

    response = client_ai.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config={"system_instruction": SYSTEM_PROMPT},
    )

    sources = [
        {"citation": i, "chunk_id": cid, "preview": text[:150].strip() + "..."}
        for i, (cid, text) in enumerate(zip(chunk_ids, chunk_texts), start=1)
    ]

    return response.text, sources


# ── Flask web server ──
app = Flask(__name__)


@app.route("/", methods=["GET"])
def home():
    return jsonify({"status": "SpecSage is running"})


@app.route("/ask", methods=["POST"])
def ask():
    data = request.json
    question = data.get("question")

    if not question:
        return jsonify({"error": "Please provide a question"}), 400

    answer, sources = ask_specsage(question)

    return jsonify({
        "question": question,
        "answer": answer,
        "sources": sources
    })


if __name__ == "__main__":
    ensure_database_loaded()
    port = int(os.getenv("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
