from google import genai
import numpy as np
import os
from dotenv import load_dotenv

load_dotenv()
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])


def embed(text: str):
    result = client.models.embed_content(
        model="gemini-embedding-2",
        contents=text,
    )
    return np.array(result.embeddings[0].values)


def similarity(vec_a, vec_b):
    """
    Cosine similarity: how close two vectors point in the same direction.
    Returns a number between -1 and 1. Higher = more similar in meaning.
    """
    return np.dot(vec_a, vec_b) / (np.linalg.norm(vec_a) * np.linalg.norm(vec_b))


# ── The question we want to match against ──
question = "how do I reset my password"

# ── Some candidate texts ──
candidates = [
    "password recovery and account reset flow",
    "the authorization code grant type in OAuth 2.0",
    "the weather is sunny and warm today",
    "steps to recover a forgotten login credential",
]

# Embed the question once
q_vec = embed(question)

print(f"Question: {question}\n")
print("Similarity to each candidate:\n")

# Compare against each candidate
scored = []
for text in candidates:
    score = similarity(q_vec, embed(text))
    scored.append((score, text))

# Sort highest similarity first
scored.sort(reverse=True)

for score, text in scored:
    print(f"  {score:.3f}  →  {text}")
