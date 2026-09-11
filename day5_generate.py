import chromadb
from google import genai
import os
from dotenv import load_dotenv

load_dotenv()
client_ai = genai.Client(api_key=os.environ["GEMINI_API_KEY"])


def embed(text: str):
    result = client_ai.models.embed_content(
        model="gemini-embedding-2",
        contents=text
    )
    return list(result.embeddings[0].values)


# ── Open the same database you built on Day 4 ──
client = chromadb.PersistentClient(path="specsage_db")
collection = client.get_collection(name="jwt_spec")


# ── System prompt for the LLM that writes the answer ──
SYSTEM_PROMPT = """You are SpecSage, an assistant that explains
authentication specs (JWT, OAuth, OIDC) in simple, clear language.

You will be given:
1. A question
2. One or more passages retrieved from the real spec

Rules:
- Answer ONLY using the retrieved passages. Do not use outside knowledge.
- If the passages don't contain the answer, say so honestly —
  do not make something up.
- Explain in plain, simple English, like you're teaching a beginner.
- Keep the answer short and direct."""


def ask_specsage(question: str):
    # ── STEP 1: Retrieve — find the relevant spec passages ──
    results = collection.query(
        query_embeddings=[embed(question)],
        n_results=2
    )
    retrieved_chunks = results["documents"][0]

    # ── STEP 2: Build "the paper" — combine retrieved text + question ──
    context = "\n\n---\n\n".join(retrieved_chunks)

    prompt = f"""Retrieved spec passages:

{context}

Question: {question}

Answer using only the passages above."""

    # ── STEP 3: Generate — the LLM writes the real answer ──
    response = client_ai.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config={"system_instruction": SYSTEM_PROMPT},
    )

    return response.text, retrieved_chunks


# ── Try it ──
if __name__ == "__main__":
    print("SpecSage — ask a question about JWT (type 'exit' to quit)\n")

    while True:
        question = input("You: ")
        if question.lower() == "exit":
            break

        answer, sources = ask_specsage(question)

        print(f"\nSpecSage: {answer}\n")
        print("─" * 60 + "\n")