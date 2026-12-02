
from functools import lru_cache

import numpy as np

from sentence_transformers import (
    SentenceTransformer
)


MODEL_NAME = (
    "sentence-transformers/all-MiniLM-L6-v2"
)

EMBEDDING_DIMENSION = 384


@lru_cache(maxsize=1)
def get_embedding_model():

    model = SentenceTransformer(
        MODEL_NAME,
        device="cpu",
        trust_remote_code=False
    )

    if (
        model.get_sentence_embedding_dimension()
        != EMBEDDING_DIMENSION
    ):

        raise RuntimeError(
            "Unexpected embedding dimension"
        )

    return model


def generate_embeddings(
    texts: list[str]
) -> np.ndarray:

    if not texts:
        raise ValueError(
            "No text provided for embedding"
        )

    if not all(
        isinstance(text, str) and text.strip()
        for text in texts
    ):

        raise ValueError(
            "Invalid embedding text"
        )

    model = get_embedding_model()

    # Prevent silent token truncation.

    for text in texts:

        token_ids = model.tokenizer(
            text,
            add_special_tokens=True,
            truncation=False
        )["input_ids"]

        if len(token_ids) > model.max_seq_length:

            raise ValueError(
                "Text exceeds embedding token limit. "
                "Use smaller document chunks."
            )

    embeddings = model.encode(
        texts,
        batch_size=32,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=False
    )

    embeddings = np.asarray(
        embeddings,
        dtype=np.float32
    )

    if embeddings.shape != (
        len(texts),
        EMBEDDING_DIMENSION
    ):

        raise RuntimeError(
            "Invalid embedding shape"
        )

    if not np.isfinite(embeddings).all():

        raise RuntimeError(
            "Invalid embedding values"
        )

    return embeddings


def embed_query(query: str) -> np.ndarray:

    return generate_embeddings(
        [query]
    )[0]


if __name__ == "__main__":

    embeddings = generate_embeddings([
        "Employee annual leave policy",
        "Vacation entitlement for employees",
        "Laptop inventory management"
    ])

    print("Model:", MODEL_NAME)

    print("Shape:", embeddings.shape)

    print(
        "Related text similarity:",
        float(embeddings[0] @ embeddings[1])
    )

    print(
        "Unrelated text similarity:",
        float(embeddings[0] @ embeddings[2])
    )

    assert (
        embeddings[0] @ embeddings[1]
        > embeddings[0] @ embeddings[2]
    )

    print("PASS: Semantic similarity")
