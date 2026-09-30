import numpy as np
from embeddings import embed


def similarity(vec_a, vec_b):
    """
    Cosine similarity: how close two vectors point in the same direction.
    Returns a number between -1 and 1. Higher = more similar in meaning.
    """
    a = np.array(vec_a)
    b = np.array(vec_b)
    return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))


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
