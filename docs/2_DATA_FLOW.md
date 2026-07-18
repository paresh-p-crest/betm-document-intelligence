# Data Flow — BETM Document Intelligence Assistant

This is the "App Flow" equivalent for a RAG project: instead of user screens,
it's the path data takes from source website to chat answer.

## High-Level Flow

```
[PECO Procurement Site]
        |  (1) SCRAPE
        v
[Raw Files in S3]  (pdf, docx, zip, etc.)
        |  (2) EXTRACT + CHUNK
        v
[Text Chunks + Metadata]
        |  (3) EMBED
        v
[Vectors in S3 Vectors]
        |
        |  (4) RETRIEVE  <---- user question comes in here
        v
[Top-K Relevant Chunks]
        |  (5) GENERATE (Bedrock / Claude)
        v
[Answer + Citations] ---> shown in chat UI
```

## Step-by-Step Detail

### 1. Scrape
- Script visits the PECO Documents page, finds file links (pdf/doc/docx/zip)
- Downloads each file, uploads to an S3 bucket (e.g. `betm-poc-raw/`)
- Stores basic metadata: filename, source URL, date posted, solicitation round
- **Demo scope:** current solicitation page only, not the full archive
- **Note:** respect the site's terms of use / robots.txt and keep request
  rate low — this becomes a scheduled daily job in the real POC, not a
  one-time bulk scrape

### 1b. Deduplicate (before extraction)
- Confirmed real-world issue: near-identical filenames on the source site do
  **not** reliably indicate identical content — e.g. sample files
  `...MAR 20251.docx` vs `...MAR 2026.docx` look like a re-download artifact
  from the filename alone, but a text diff shows they're genuinely different
  revisions (an updated Expiration Date and an added defined term). The
  reverse case (true duplicate content under two filenames) is equally
  possible. Filename similarity must **never** be used as a dedup signal —
  only a content hash can decide this safely
- After download, compute a content hash for each file **before**
  processing it
- If the hash matches an already-ingested document, skip re-processing and
  link the new filename as an alias of the existing `document_id`, rather
  than creating a duplicate entry
- This prevents the chat assistant from citing two different filenames for
  what is actually the same source text — which looks like a bug during a
  demo even though it's technically harmless
- Note: the source site can also link the *same-titled* document from two
  different sections of the page (confirmed: "Appendix 9 - Pre-Bid Letter of
  Credit" appears under both RFP Documents and Credit Instruments) — treat
  these as two independent scraped links and let the content hash decide
  whether they're the same document, don't assume same-title-in-two-places
  means same file

### 2. Extract + Chunk
- PDFs: extract text (OCR fallback for scanned/image pages via **Amazon
  Textract** — purpose-built for document text/form extraction, not
  Rekognition, which is for image/video labels)
- DOCX: extract text directly
- PPTX: extract text from each slide (slide number = the citation unit,
  like page number for PDFs)
- XLSX/CSV: convert each sheet/table into readable text (e.g. row-by-row
  "Field: Value" format) rather than raw cell dumps — raw grids don't chunk
  or retrieve well
- ZIPs: unzip **recursively** (a zip can contain another zip, or nested
  **subfolders 2+ levels deep** mixed with top-level files — confirmed from
  real sample files, e.g. `Inserts.zip` → `Additional Inserts/` →
  more files). Extraction must do a full recursive directory walk, not a
  flat file list, and process every file found through the matching branch
  above regardless of how deep it's nested
- Split extracted text into chunks (~500-800 tokens, with overlap) — this
  keeps each piece small enough for accurate retrieval but large enough to
  keep context intact
- Attach metadata to every chunk: source filename, page/slide number (if
  available), section heading (if available), document date

### 2b. Transcribe (audio/video only — separate sub-step before chunking)
- MP3/M4A audio and Windows Media video files go through **Amazon
  Transcribe** first to produce a text transcript with timestamps
- The transcript is then chunked the same way as extracted document text
  (step 2), except the citation unit is a **timestamp range** instead of a
  page number (e.g. "[Source: Bidder Info Webcast, 04:12-05:30]")
- This is a materially different pipeline branch from document extraction —
  budget it as its own task, not a quick add-on

### 3. Embed
- Each chunk's text is converted into a vector using **Amazon Titan
  Embeddings** (via Bedrock)
- Vector + metadata is written into **Amazon S3 Vectors** as one indexed
  vector per chunk (no cluster to provision — a vector bucket + vector
  index, unlike OpenSearch)

### 4. Retrieve
- User asks a question in the chat UI
- Question is embedded the same way (Titan Embeddings)
- S3 Vectors returns the top-K most similar chunks (e.g. top 5)

### 5. Generate (Answer)
- The retrieved chunks + the user's question are sent to **Claude on Amazon
  Bedrock**
- Claude is instructed (via the system prompt — see `4_PROMPT_SPEC.md`) to
  answer only from the provided chunks and cite the source document for
  every claim
- Answer + citations are returned to the chat UI

## Comparison Flow (variant of the above)
Same steps 1-3 happen once. For a comparison question:
- Retrieve relevant chunks from **both** documents/time periods being compared
- Pass both sets to Claude with a comparison-specific prompt
- Claude returns a structured diff summary (what's new / removed / changed),
  citing both source documents

## Change Detection Flow (stub for demo, real job for full POC)
- Re-run the scrape step on a schedule (e.g. daily Lambda + EventBridge
  trigger)
- Compare newly scraped file list/hashes against the previous run
- Flag new or modified files
- **Demo scope:** show this conceptually with a manual "before/after" run
  rather than a live scheduled job
