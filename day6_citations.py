import chromadb
from google import genai
import os
from dotenv import load_dotenv

load_dotenv()
client_ai = genai.Client(api_key=os.environ["GEMINI_API_KEY"])


def embed(text: str):
    result = client_ai.models.embed_content(
        model="gemini-embedding-2",
        contents=text,
    )
    return list(result.embeddings[0].values)


client = chromadb.PersistentClient(path="specsage_db")
collection = client.get_collection(name="jwt_spec")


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


def ask_specsage(question: str):
    results = collection.query(
        query_embeddings=[embed(question)],
        n_results=2
    )

    chunk_ids = results["ids"][0]
    chunk_texts = results["documents"][0]

    # Build the numbered passages the AI will see, like [1], [2]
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

    return response.text, chunk_ids, chunk_texts


if __name__ == "__main__":
    print("SpecSage — ask a question about JWT (type 'exit' to quit)\n")

    while True:
        question = input("You: ")
        if question.lower() == "exit":
            break

        answer, chunk_ids, chunk_texts = ask_specsage(question)

        print(f"\nSpecSage: {answer}\n")
        print("Sources:")
        for i, (cid, text) in enumerate(zip(chunk_ids, chunk_texts), start=1):
            preview = text[:100].strip() + "..."
            print(f"  [{i}] ({cid}) {preview}")
        print()
        print("─" * 60 + "\n")
