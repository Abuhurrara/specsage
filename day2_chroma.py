import chromadb
from google import genai
import os
from dotenv import load_dotenv

load_dotenv()
client_ai = genai.Client(api_key=os.environ["GEMINI_API_KEY"])


# ── Our embedding function (same idea as Day 1) ──
def embed(text: str):
    """Turn text into its address on the meaning-map."""
    result = client_ai.models.embed_content(
        model="gemini-embedding-2",
        contents=text,
    )
    return list(result.embeddings[0].values)


# ── 1. Create a persistent database ──
# This saves to a folder called "specsage_db" on your disk.
# Next run, it's still here — that's persistence.
client = chromadb.PersistentClient(path="specsage_db")

# ── 2. Create (or open) a collection ──
# A "collection" is like a table: one named bucket of addresses.
collection = client.get_or_create_collection(name="auth_notes")


# ── 3. Our small, controlled knowledge base ──
documents = [
    "To reset a password, the user requests a reset link sent to their email.",
    "The OAuth 2.0 authorization code flow exchanges a code for an access token.",
    "A JWT has three parts: header, payload, and signature, separated by dots.",
    "Refresh tokens let a client get a new access token without the user logging in again.",
    "OpenID Connect adds an identity layer on top of OAuth 2.0.",
    "The implicit flow returns the access token directly, without a code exchange.",
    "A session cookie keeps a user logged in across multiple requests.",
    "Multi-factor authentication requires a second proof of identity beyond a password.",
]


# ── 4. Add documents to the collection (embed ONCE, store forever) ──
# We only add them if the collection is empty, so re-running doesn't duplicate.
if collection.count() == 0:
    print("Embedding and storing documents for the first time...")
    for i, doc in enumerate(documents):
        collection.add(
            ids=[f"doc_{i}"],          # a unique label for each chunk
            embeddings=[embed(doc)],   # its address on the meaning-map
            documents=[doc]            # the original text, stored alongside
        )
    print(f"Stored {len(documents)} documents.\n")
else:
    print(f"Database already has {collection.count()} documents. Reusing them.\n")


# ── 5. Ask a question ──
question = "how do I stay logged in without signing in again?"

results = collection.query(
    query_embeddings=[embed(question)],   # embed the QUESTION only
    n_results=3                           # return the 3 closest chunks
)

# ── 6. Show what came back ──
print(f"Question: {question}\n")
print("Top 3 closest matches:\n")

matched_docs = results["documents"][0]
distances = results["distances"][0]

for doc, dist in zip(matched_docs, distances):
    print(f"  (distance {dist:.3f})  {doc}")
