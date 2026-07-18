"""
Thin wrapper around the Amazon S3 Vectors API (boto3 service name
"s3vectors") -- create/confirm the index (Task 10), write chunks (Task 12),
and query for top-K similar chunks (Task 13).

API shapes below were confirmed directly against this account's boto3/
botocore (1.42.x) rather than assumed, since S3 Vectors is a new service:
CreateIndex takes `metadataConfiguration.nonFilterableMetadataKeys` (a
non-filterable list -- everything else is filterable by default, the
inverse of what docs/3_DATA_MODEL.md originally assumed). PutVectors takes
`vectors=[{key, data: {float32: [...]}, metadata: {...}}]`. QueryVectors
takes `queryVector={float32: [...]}` and an optional `filter`.
"""
from __future__ import annotations

from botocore.exceptions import ClientError

from src.aws_config import client as aws_client
from src.aws_config import require
from src.embeddings import EMBEDDING_DIMENSIONS

DISTANCE_METRIC = "cosine"
NON_FILTERABLE_METADATA_KEYS = ["text"]


def s3vectors_client(config: dict[str, str | None]):
    return aws_client("s3vectors", config)


def ensure_index(client, config: dict[str, str | None]) -> None:
    """Create the vector index if it doesn't already exist. The vector
    bucket itself is assumed to already exist (Task 10 note: provisioning
    a bucket is a one-time console/CLI step, not something to automate
    away silently for a POC)."""
    bucket_name = require(config, "S3_VECTORS_BUCKET_NAME")
    index_name = require(config, "S3_VECTORS_INDEX_NAME")
    try:
        client.create_index(
            vectorBucketName=bucket_name,
            indexName=index_name,
            dataType="float32",
            dimension=EMBEDDING_DIMENSIONS,
            distanceMetric=DISTANCE_METRIC,
            metadataConfiguration={"nonFilterableMetadataKeys": NON_FILTERABLE_METADATA_KEYS},
        )
        print(f"Created vector index {index_name!r} in bucket {bucket_name!r}.")
    except ClientError as error:
        if error.response["Error"]["Code"] == "ConflictException":
            print(f"Vector index {index_name!r} already exists — nothing to do.")
        else:
            raise


def put_chunks(client, config: dict[str, str | None], vectors: list[dict]) -> None:
    """vectors: list of {"key": chunk_id, "embedding": [...], "metadata": {...}}"""
    bucket_name = require(config, "S3_VECTORS_BUCKET_NAME")
    index_name = require(config, "S3_VECTORS_INDEX_NAME")
    client.put_vectors(
        vectorBucketName=bucket_name,
        indexName=index_name,
        vectors=[
            {"key": v["key"], "data": {"float32": v["embedding"]}, "metadata": v["metadata"]}
            for v in vectors
        ],
    )


def query_top_k(client, config: dict[str, str | None], query_embedding: list[float], top_k: int = 5) -> list[dict]:
    bucket_name = require(config, "S3_VECTORS_BUCKET_NAME")
    index_name = require(config, "S3_VECTORS_INDEX_NAME")
    response = client.query_vectors(
        vectorBucketName=bucket_name,
        indexName=index_name,
        topK=top_k,
        queryVector={"float32": query_embedding},
        returnMetadata=True,
        returnDistance=True,
    )
    return response["vectors"]
