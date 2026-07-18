# Run Guide — BETM Document Intelligence POC

Everything below assumes: `cd "d:\AWS\AWS Projects\BETM\BETM POC"`, a
Python 3.11 install, and a real `.env` with AWS credentials + bucket/index
names (see `.env.example`). Every command is run as a module
(`python -m ...`) from the project root so the `src` package resolves.

This whole pipeline has **already been run once** — the files it produces
are already sitting in `data/` and in AWS. You don't need to re-run the
10 stages below to use the chat (jump to "Option A"/"Option B" below).
This guide is so you can explain each stage and re-run any of it if the
source site changes.

## Option A: the professional UI (React/Next.js + FastAPI)

Two servers, in two terminals, both from the project root:

```
# Terminal 1 — backend (wraps the same src/*.py pipeline described below)
uvicorn backend.main:app --reload --port 8000

# Terminal 2 — frontend
cd frontend
npm run dev
```

Open `http://localhost:3000`. Two pages:
- **Pipeline** (`/`) — an editable list of source URLs (pre-filled with the
  PECO documents page), an **Add URL** button, and a **Run Pipeline**
  button. Below it, a live progress tracker shows all 10 stages (scrape →
  upload → record metadata → dedupe → expand zips → extract text →
  transcribe → chunk → setup index → embed) as they go from pending → running
  → done, polling the backend every 2 seconds.
- **Chat** (`/chat`) — the actual chat: sample questions to click, an input
  box, and every answer's **Sources** block shown distinctly underneath.

**TEST_MODE** (`.env`: `TEST_MODE=true`, the default) caps a fresh "Run
Pipeline" click to ~5 hand-picked documents (one PDF, one DOCX, one ZIP,
plus 2 more) and skips the slow webcast audio entirely, so a full run
finishes in about a minute instead of 20+. Set `TEST_MODE=false` in `.env`
for a real full-corpus run. A badge on the Pipeline page always shows which
mode is active.

The plain Streamlit app (below, Option B) still works unmodified as a
fallback — nothing about it changed.

## Option B: the plain Streamlit app (fallback)

```
streamlit run app.py
```

Same chat, no pipeline dashboard, one file, one command. Good if the new
frontend isn't available for some reason.

## Under the hood: the pipeline, stage by stage

This is what both Option A's "Run Pipeline" button and the commands below
actually do — useful for explaining the pipeline, or re-running a single
stage by hand instead of the whole thing.

### 1. Scrape — find the documents
```
python -m src.ingestion.scrape_documents
```
Visits the live PECO documents page and lists every file link on it (PDF,
DOCX, ZIP, the one M4A audio file). Writes `data/raw_link_manifest.json` —
just filenames + URLs, nothing downloaded yet. You'll see it print each
section it found (RFP Documents, Credit Instruments, Bidder Webcast,
Digital Signatures) and a count (31 links).

### 2. Download + upload — get the files into S3
```
python -m src.ingestion.upload_documents
```
Downloads every file from step 1 and uploads it unmodified to
`s3://betm-docs-prs/raw/`. Prints one line per file as it goes. **Heads
up:** the webcast audio file is ~24MB and this particular site serves it
slowly (~20-50 KB/s) — that one file alone can take 10-20 minutes. Safe to
re-run any time: it skips files already in S3, so a re-run only fetches
what's missing.

### 3. Record metadata — one entry per file
```
python -m src.ingestion.record_metadata
```
Reads what's actually in S3 and creates a "Document Record" for each file
(id, filename, source URL, which solicitation round, date posted) in
`data/document_records.json`. This is the master list everything else
keys off of.

### 4. Dedupe — catch same content under different filenames
```
python -m src.processing.dedupe_documents
```
Hashes every file's actual bytes and merges any that are identical,
regardless of filename. On our real documents this actually caught a real
duplicate (two "Appendix 9" files with different names, identical
content).

### 5. Expand zips — unpack the insert bundles
```
python -m src.processing.expand_zips
```
The 6 ZIP files (P1/P2 Inserts) get unzipped (recursively, including
nested subfolders) and each file inside becomes its own Document Record,
so citations point at "P1-1 Representative Insert.docx", not "the zip."
Then re-runs the same dedupe as step 4 — this caught 20 more duplicates
(the same insert boilerplate reused across different bidder-category
zips).

### 6. Extract text
```
python -m src.processing.extract_text
```
Pulls the actual readable text out of every PDF/DOCX (and PPTX/XLSX/CSV if
any ever show up — none exist among current documents). One JSON file per
document in `data/extracted/`, e.g. `data/extracted/doc_00002.json`, each a
list of "units" (a PDF's pages, a DOCX's paragraphs) with their number and
text.

### 7. Transcribe the webcast audio
```
python -m src.processing.transcribe_audio
```
Starts a real Amazon Transcribe job on the M4A file and waits for it to
finish (prints a status line every ~20s — typically a few minutes). Turns
the transcript into the same "units" shape as step 6, but with timestamp
ranges instead of page numbers.

### 8. Chunk — group units into retrieval-sized pieces
```
python -m src.processing.chunk_documents
```
Groups each document's units into ~600-word chunks (with a little overlap
between chunks) and writes `data/chunks.json` — this is the file that
actually gets embedded and searched. 419 chunks from 44 documents.

### 9. Set up the vector index (one-time)
```
python -m src.setup_vector_index
```
Creates the S3 Vectors index (dimension/distance-metric matching the
embedding model). Safe to re-run — it just confirms the index exists.

### 10. Embed + store
```
python -m src.embed_chunks
```
Sends every chunk's text to Titan Embeddings (Bedrock) and writes the
resulting vector + its metadata (filename, page/paragraph/timestamp,
solicitation round...) into S3 Vectors. Prints progress every 25 chunks.
Re-runnable: skips chunks already embedded (tracked in
`data/embedded_chunk_ids.json`).

## Just want to chat?

Steps 1-10 are already done — everything's already embedded in S3 Vectors.
Use Option A or Option B above. Either way, you'll get an answer with a
**Sources** block underneath listing exactly which document +
page/paragraph/timestamp it came from. If the documents don't contain the
answer, it says so instead of guessing — that's the citation/
no-hallucination requirement working as intended, not a bug.

To sanity-check the same thing from the terminal without any UI at all
(useful for quickly trying a few questions or when explaining the pipeline
without a browser in the way):
```
python -m src.rag
```
This runs 3 fixed test questions and prints the answer + sources for each.
Edit the `test_questions` list at the bottom of `src/rag.py` to try your
own.

## What each stage actually depends on
`scrape → upload → record_metadata → dedupe → expand_zips → extract_text
→ transcribe_audio → chunk → setup_vector_index → embed_chunks → chat`

Each stage reads a file the previous one wrote (`data/*.json`) — nothing
talks to a database. If you want to see an intermediate result, just open
the relevant `data/*.json` file directly; they're plain, readable JSON.

## If the source site changes (re-scrape)
Re-run steps 1-2 (scrape, upload) — new/changed files get picked up
automatically. Then re-run 3 onward; already-processed files are skipped
by hash/id, so only genuinely new content gets re-embedded.
