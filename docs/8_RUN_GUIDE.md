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

Open `http://localhost:3000`. Three pages:
- **Pipeline** (`/`) — an editable list of source URLs (pre-filled with the
  PECO documents page), an **Add URL** button, and a **Run Pipeline**
  button. Below it, a live progress tracker shows all 10 stages (scrape →
  upload → record metadata → dedupe → expand zips → extract text →
  transcribe → chunk → setup index → embed) as they go from pending → running
  → done, polling the backend every 2 seconds.
- **Chat** (`/chat`) — the actual chat: sample questions to click, an input
  box, a **Compare Documents** control (defaults to the RFP Rules vs.
  Addendum example), and every answer's **Sources** block shown distinctly
  underneath. History persists across navigation and page refresh
  (`localStorage`).
- **Settings** (`/settings`) — set AWS region/credentials, S3 bucket/index
  names, the source URL, and `TEST_MODE` from the browser instead of
  hand-editing `.env`. Reads and writes the backend's `.env` file directly;
  secret fields (access key, secret key, session token) never round-trip
  back to the page — only a SET/NOT SET badge — and leaving one blank keeps
  its current value. Takes effect on your very next request, no backend
  restart needed.

**TEST_MODE** (`.env`: `TEST_MODE=true`, the default; also toggleable on the
Settings page) caps a fresh "Run Pipeline" click to ~5 hand-picked documents
(one PDF, one DOCX, one ZIP, plus 2 more) and skips the slow webcast audio
entirely, so a full run finishes in about a minute instead of 20+. Set it to
`false` for a real full-corpus run. A badge on the Pipeline page always
shows which mode is active.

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

## Deploying to a free host

The repo is on GitHub at
`https://github.com/paresh-p-crest/betm-document-intelligence` — note it's
currently **public**; `reference/` contains the client proposal document,
worth making the repo private or removing that file from history if it
shouldn't be publicly visible.

**Frontend → Vercel.** Point Vercel at the repo, set the project root to
`frontend/`, and it auto-detects Next.js — zero config otherwise. Add one
environment variable in the Vercel dashboard:
`NEXT_PUBLIC_API_BASE_URL=<your deployed backend URL>` (see
`lib/api.ts`/`.env.example`).

**Backend → Render (free web service tier).** Root directory the repo
root, start command `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`,
build command `pip install -r requirements.txt`. Add all the `.env`
variables as environment variables in Render's dashboard instead of a
`.env` file (same names — `AWS_REGION`, `AWS_ACCESS_KEY_ID`, etc.). Railway
is a similar, equally easy alternative if you'd rather use that.

**Why not Replit for the backend:** two things about the current backend
design don't survive a typical free-tier host cleanly, and Replit's
combination of sleep-on-idle + limited persistent disk makes both worse
than on Render/Railway:
- `backend/pipeline.py` tracks whether a run is "in progress" with an
  in-memory Python variable and writes progress to a local
  `data/pipeline_status.json` file — fine on one long-lived process (what
  we've been running locally), but breaks if the platform recycles the
  process, scales to multiple instances, or has an ephemeral filesystem
  (a request could land on an instance that doesn't have that day's
  progress file or in-memory state).
  - Fixes: none needed for a demo used by one person at a time on a
    platform that doesn't sleep/recycle mid-run (Render/Railway's paid or
    steadily-warm tiers are fine as-is). For real robustness, swap the
    in-memory flag + local JSON file for something shared (e.g. a small
    DynamoDB table or an S3 object) — not done here since it's out of
    scope for the demo.
- The `/api/settings` endpoint writes to a local `.env` file on disk —
  works on a host with a persistent filesystem (Render/Railway do), but a
  platform that resets its disk on every redeploy/restart (some serverless
  hosts) would silently lose settings changes. Prefer the platform's own
  environment-variable dashboard for anything that must survive restarts.

None of this blocks demoing it — it just means "one steady backend
instance, not true serverless/auto-scaling" is the right mental model for
now.
