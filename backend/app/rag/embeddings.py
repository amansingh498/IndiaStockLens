from google import genai
from google.genai import types

from app.config import Settings


def _create_genai_client(api_key: str) -> genai.Client:
    return genai.Client(api_key=api_key)


async def embed_texts(texts: list[str], settings: Settings, batch_size: int = 32) -> list[list[float]]:
    """Generate vector embeddings for a list of text chunks using Gemini embeddings."""
    if not texts:
        return []
    if not settings.gemini_api_key:
        raise ValueError("GEMINI_API_KEY is required to generate embeddings.")

    client = _create_genai_client(settings.gemini_api_key)
    vectors: list[list[float]] = []

    for start in range(0, len(texts), batch_size):
        batch = texts[start : start + batch_size]
        response = await client.aio.models.embed_content(
            model=settings.embedding_model,
            contents=batch,
            config=types.EmbedContentConfig(output_dimensionality=settings.embedding_dimensions),
        )
        embeddings = getattr(response, "embeddings", None) or []
        for item in embeddings:
            vectors.append(list(item.values))

    if len(vectors) != len(texts):
        raise RuntimeError(f"Expected {len(texts)} embeddings, received {len(vectors)}.")
    return vectors


async def embed_query(text: str, settings: Settings) -> list[float]:
    """Generate a vector embedding for a single search query."""
    vectors = await embed_texts([text], settings=settings)
    return vectors[0]
