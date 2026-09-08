import chromadb
from google import genai
import os
from dotenv import load_dotenv

load_dotenv()
client_ai = genai.Client(api_key=os.environ["GEMINI_API_KEY"])


# ── Day 1: turn text into an address ──
def embed(text: str):
    result = client_ai.models.embed_content(
        model="gemini-embedding-2",
        content=text
    )
    return list(result.embeddings[0].values)


# ── Day 3: cut big text into overlapping pieces ──
def chunk_text(text, chunk_size=600, overlap=100):
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunk = text[start:end]
        chunks.append(chunk.strip())   # strip removes extra spaces at the edges
        start = end - overlap
    return chunks


# ── Step 1: read the real spec from the file ──
with open("jwt_spec.txt", "r") as f:
    spec_text = f.read()

print(f"Loaded spec: {len(spec_text)} characters\n")


# ── Step 2: chunk it ──
chunks = chunk_text(spec_text, chunk_size=600, overlap=100)
print(f"Split into {len(chunks)} chunks\n")


# ── Step 3 + 4: embed each chunk and store it in ChromaDB ──
client = chromadb.PersistentClient(path="specsage_db")

# Fresh start: delete the old collection if it exists, so we load cleanly
try:
    client.delete_collection(name="jwt_spec")
except Exception:
    pass

collection = client.get_or_create_collection(name="jwt_spec")

print("Embedding and storing chunks...")
for i, chunk in enumerate(chunks):
    collection.add(
        ids=[f"chunk_{i}"],
        embeddings=[embed(chunk)],
        documents=[chunk]
    )
print(f"Stored {len(chunks)} chunks.\n")


# ── Step 5: ask a real question ──
question = "when should a JWT be rejected for being too old?"

results = collection.query(
    query_embeddings=[embed(question)],
    n_results=2
)

print(f"Question: {question}\n")
print("Most relevant spec sections:\n")

for doc, dist in zip(results["documents"][0], results["distances"][0]):
    print(f"── (distance {dist:.3f}) ──")
    print(doc)
    print()