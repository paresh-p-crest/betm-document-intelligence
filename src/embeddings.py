"""
Titan Embeddings helper (Bedrock). Used by both the ingestion side (Task 11
- embed each chunk) and the query side (Task 13 - embed the user's
question the same way, per docs/2_DATA_FLOW.md step 4).

Model: Titan Embed Text **v2** (`amazon.titan-embed-text-v2:0`), not v1 --
v2 is AWS's current-generation embeddings model and its output dimension is
configurable (256/512/1024), unlike v1's fixed 1536. 1024 is plenty for a
~400-chunk POC corpus.
"""
from __future__ import annotations

import json

EMBEDDING_MODEL_ID = "amazon.titan-embed-text-v2:0"
EMBEDDING_DIMENSIONS = 1024


def embed_text(bedrock_runtime_client, text: str) -> list[float]:
    response = bedrock_runtime_client.invoke_model(
        modelId=EMBEDDING_MODEL_ID,
        body=json.dumps(
            {"inputText": text, "dimensions": EMBEDDING_DIMENSIONS, "normalize": True}
        ),
        contentType="application/json",
        accept="application/json",
    )
    body = json.loads(response["body"].read())
    return body["embedding"]
