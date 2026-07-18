# Data Model — BETM Document Intelligence Assistant

This is the "Database Schema" equivalent for a RAG project. There are three
core record types.

## 1. Document Record (metadata about each source file)
Stored in S3 object metadata or a lightweight DynamoDB table.

| Field | Type | Example |
|---|---|---|
| document_id | string | `doc_00123` |
| filename | string | `0 DSP VI RFP Rules_MAR 2026.pdf` |
| source_url | string | pecoprocurement.com link |
| file_type | string | pdf / docx / zip |
| solicitation_round | string | `DSP VI - March 2026` |
| date_posted | date | `2025-12-15` |
| date_scraped | datetime | when we pulled it |
| version_hash | string | hash of file contents, used for change detection AND dedup |
| alias_filenames | list[string] | other filenames seen with this same content hash (e.g. re-download artifacts) |

## 2. Chunk Record (what actually gets embedded + searched)
Stored in **Amazon S3 Vectors** as one vector per chunk.

| Field | Type | Example |
|---|---|---|
| chunk_id | string | `doc_00123_chunk_04` |
| document_id | string | FK to Document Record |
| text | string | the actual chunk content |
| embedding | vector (float[]) | Titan embedding output |
| citation_unit_type | string | `page` / `slide` / `paragraph` / `row` / `timestamp` |
| citation_unit_value | string | `"4"`, `"7"`, `"12-18"`, `"04:12-05:30"` — a single unit, or a `first-last` range when a chunk spans more than one unit |
| section_heading | string (nullable) | sheet name for XLSX; not populated for other types yet |
| filename | string | denormalized from Document Record — needed directly for citation display without a join |
| solicitation_round | string | denormalized for easy filtering |
| date_posted | date | denormalized for time-based comparison queries |

> Note: `page_number` is replaced by the more general
> `citation_unit_type`/`citation_unit_value` pair so the same schema works
> for PDFs (page), PPTX (slide), DOCX (paragraph), XLSX/CSV (row), and
> audio/video (timestamp) without needing a separate table per file type.
> `citation_unit_type` is always the base unit name (never a `_range`
> suffix) — when a chunk spans multiple units, `citation_unit_value`
> becomes a `first-last` range instead (e.g. `page` / `"3-4"`, `timestamp` /
> `"00:10-04:41"`). Implemented in `src/processing/chunk_documents.py`.

## 3. S3 Vectors Index Configuration (simplified)
Amazon S3 Vectors organizes vectors into a **vector bucket** containing one
or more **vector indexes** — no cluster to provision, unlike OpenSearch.
Bucket/index names come from env vars (see `.env.example`), never hardcoded.

| Setting | Value |
|---|---|
| Vector bucket | via `S3_VECTORS_BUCKET_NAME` |
| Vector index | via `S3_VECTORS_INDEX_NAME` |
| Dimension | 1024 (Titan Embed Text **v2**, `dimensions=1024` — not v1's 1536; v2 is
  AWS's current-generation embeddings model, cheaper, and its output
  dimension is configurable) |
| Data type | `float32` |
| Distance metric | cosine |

Each vector is stored with its embedding plus **metadata** — key-value
pairs returned alongside search results, and usable as query filters. The
real S3 Vectors API (`CreateIndex`'s `metadataConfiguration`) takes a
**non**-filterable list rather than a per-field flag, and everything else
is filterable by default — so this only lists what's excluded:

| Non-filterable metadata field | Why |
|---|---|
| text | the actual chunk content — large, never needs to be queried as a filter |

Every other field (`chunk_id`, `document_id`, `citation_unit_type`,
`citation_unit_value`, `section_heading`, `filename`, `solicitation_round`,
`date_posted`) is filterable by default. `document_id`/`solicitation_round`/
`date_posted` are the ones retrieval actually uses — e.g. the Comparison
flow filters to one `solicitation_round`/`date_posted` per side.

> Note: S3 Vectors is a newer AWS service — confirm exact API field names,
> filter semantics, and limits against current AWS docs when implementing
> Tasks 10-13, rather than assuming this table is byte-exact.

## Why this structure matters
- **Citations** work because every chunk carries its `document_id` +
  `citation_unit_type`/`citation_unit_value` back to the original file —
  this is what makes an answer verifiable instead of a black box.
- **Comparison queries** work because `solicitation_round` and `date_posted`
  let you filter/retrieve chunks from two specific time periods separately.
- **Change detection** works because `version_hash` on the Document Record
  lets a re-scrape job detect "this file's content changed" without
  re-processing everything.
