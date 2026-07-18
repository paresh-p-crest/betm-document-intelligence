"""
Phase C, Task 10 (docs/6_TASKS.md): create the S3 Vectors index (dimension
matches the Titan Embed Text v2 model used in Task 11 -- see
src/embeddings.py). The vector bucket itself is assumed to already exist.

Run once (idempotent -- safe to re-run, it just confirms the index is
already there).
"""
from __future__ import annotations

from src.aws_config import load_env
from src.vectorstore import ensure_index, s3vectors_client


def main() -> None:
    config = load_env()
    client = s3vectors_client(config)
    ensure_index(client, config)


if __name__ == "__main__":
    main()
