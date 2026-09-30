"""
Shared embedding helper for SpecSage.

One place to turn text into vectors, so Day 1–7 scripts and app.py
all use the same model and API client.
"""

import os
from dotenv import load_dotenv
from google import genai

load_dotenv()

client_ai = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
EMBED_MODEL = "gemini-embedding-2"


def embed(text: str) -> list[float]:
    """
    Turn text into its address on the meaning-map (a vector of floats).

    Similar meanings → similar numbers.
    Different meanings → different numbers.
    """
    result = client_ai.models.embed_content(
        model=EMBED_MODEL,
        contents=text,
    )
    return list(result.embeddings[0].values)
