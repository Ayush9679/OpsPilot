
import re


def normalize_text(text: str) -> str:

    text = text.replace("\r\n", "\n")
    text = text.replace("\r", "\n")
    text = text.replace("\x00", "")

    text = re.sub(r"[ \t]+", " ", text)

    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def chunk_text(
    text: str,
    chunk_size: int = 1000,
    overlap: int = 150
) -> list[dict]:

    if type(chunk_size) is not int or chunk_size <= 0:
        raise ValueError("Invalid chunk size")

    if type(overlap) is not int:
        raise ValueError("Invalid overlap")

    if not 0 <= overlap < chunk_size:
        raise ValueError(
            "Overlap must be smaller than chunk size"
        )

    text = normalize_text(text)

    if not text:
        return []

    chunks = []

    start = 0

    while start < len(text):

        end = min(
            start + chunk_size,
            len(text)
        )

        content = text[start:end]

        if content.strip():

            chunks.append({
                "chunk_index": len(chunks),
                "text": content,
                "start_char": start,
                "end_char": end
            })

        if end == len(text):
            break

        start = end - overlap

    return chunks
