# A medium paragraph — pretend this is part of a spec.
text = """A JSON Web Token, or JWT, is a compact way to share information between two parties. It has three parts. The header says which algorithm is used. The payload holds the actual data, called claims. The signature makes sure no one changed the token. To create the signature, you sign the header and payload with a secret key. Anyone can read the header and payload, so never put secrets in them. Only the signature needs the secret key."""


def chunk_text(text, chunk_size, overlap):
    """
    Cut text into pieces.
    chunk_size = how many characters in each piece
    overlap    = how many characters each piece shares with the last one
    """
    chunks = []
    start = 0

    while start < len(text):
        # take a slice from 'start' up to 'start + chunk_size'
        end = start + chunk_size
        chunk = text[start:end]
        chunks.append(chunk)

        # move forward, but step back a little for the overlap
        start = end - overlap

    return chunks


# Try it with small numbers so we can SEE it
pieces = chunk_text(text, chunk_size=150, overlap=30)

print(f"Original text length: {len(text)} characters")
print(f"Number of chunks: {len(pieces)}\n")

for i, piece in enumerate(pieces):
    print(f"── Chunk {i} ({len(piece)} chars) ──")
    print(piece)
    print()
