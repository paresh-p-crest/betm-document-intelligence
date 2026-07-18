# BETM Document Intelligence POC — Project Context

## What this is
A fast internal demo proving an AWS-native RAG assistant can answer questions
about BETM auction documents (from pecoprocurement.com) with citations.
Full context: `docs/1_PRD.md`. This is the demo-scope subset of a larger
5-week client POC described in `reference/BETM_Proposal_for_POC.pdf` —
don't build the full proposal scope, build the demo scope.

## Read these first, in order
1. `docs/1_PRD.md` — goal, scope, success criteria
2. `docs/2_DATA_FLOW.md` — the pipeline: scrape → dedupe → extract/transcribe
   → chunk → embed → retrieve → answer
3. `docs/3_DATA_MODEL.md` — Document Record + Chunk Record schemas
4. `docs/4_PROMPT_SPEC.md` — exact system prompts, citation format
5. `docs/5_ARCHITECTURE.md` — which AWS service to use where
6. `docs/7_UI_DESIGN.md` — chat interface layout, citation display, states
7. `docs/6_TASKS.md` — the ordered build checklist. **Work through this one
   task at a time. Do not skip ahead or combine tasks.**
8. `docs/8_RUN_GUIDE.md` — how to actually run every stage of the pipeline
   (commands, what each one produces, what you'll see happen)

## Source site (reference)
- Current documents page (demo scope): https://www.pecoprocurement.com/index.cfm?s=supplierInformation&p=documents
- Archives index (out of demo scope, real-POC item): https://www.pecoprocurement.com/index.cfm?s=background&p=archives
- Example archive document page: https://www.pecoprocurement.com/index.cfm?s=background&p=archivesDocument&archiveTypeId=38

## Stack
AWS (already provisioned): S3 (raw files), S3 Vectors (vector store — used
instead of OpenSearch since OpenSearch access in the sandbox isn't
confirmed and S3 Vectors needs no cluster to provision), Bedrock — Titan
Embed Text **v2** (`amazon.titan-embed-text-v2:0`, 1024 dims) for
embeddings, Claude **Sonnet 4.5** via the `us.anthropic.claude-sonnet-4-5-
20250929-v1:0` inference profile for chat (the newer Claude models in this
account all require an inference profile ID, not a bare model ID — the
older claude-3-* models are the only ones with direct on-demand access) —
Amazon Textract (OCR for scanned/image PDFs — not Rekognition, which is
for image/video labels), Amazon Transcribe. Python for scripts/Lambda.
Two UIs, both hitting the same `src/*.py` pipeline: a single Streamlit page
(`app.py`, the original fallback) and a React/Next.js + Tailwind frontend
(`frontend/`) talking to a thin FastAPI backend (`backend/`) that
orchestrates the pipeline and exposes chat over HTTP — see
`docs/8_RUN_GUIDE.md` for how to run either.

## Hard rules
- Every chat answer MUST include a citation per `docs/4_PROMPT_SPEC.md`
  format — no exceptions, this is the #1 success criterion.
- Don't build anything from the proposal's "Out of Scope" list
  (`docs/1_PRD.md` section 5) unless explicitly asked — no full-site
  archive crawl, no RBAC, no persistent multi-session memory, no
  Snowflake/multi-agent items.
- Config (AWS region, S3 bucket names, S3 Vectors bucket/index names, AWS
  credentials, etc.) goes in environment variables via `.env` — never
  committed, never hardcoded. See `.env.example` for the required variable
  names.
- Keep code simple and readable — this is a POC, not production.

## Current status
Update this section as you go — it's how you (or another tool/session)
resume without re-reading everything:

- Last completed task: **the whole core loop is done and working end to
  end, with two working UIs.** Phases A-D (Tasks 1-15) — scrape → S3 →
  dedupe → zip-expand → extract → transcribe → chunk → embed → S3 Vectors
  → retrieve → cited Claude answer — all verified against the live site,
  real AWS sandbox, and real Claude answers with real citations. Per direct
  client feedback ("Phase 1 MOST MOST important"), this was the priority
  and it works. Full stage-by-stage detail is in `docs/8_RUN_GUIDE.md`
  (see git history for the original blow-by-blow task notes).
  - **New this round:** a React/Next.js + Tailwind frontend (`frontend/`)
    and a thin FastAPI backend (`backend/`) were added on top of the
    already-working pipeline, at the user's request, for a more
    "professional looking" app than the plain Streamlit page. Nothing in
    `src/*.py` was rewritten — the backend just imports and calls it.
  - `backend/pipeline.py` runs all 10 pipeline stages (Tasks 1-2,
    3-4/7-9/12 in the numbering above) in a background thread per a
    `POST /api/pipeline/run { urls }` call, writing
    `data/pipeline_status.json` as it goes; `backend/main.py` also exposes
    `/api/chat` (wraps `src/rag.py` unchanged) and `/api/sample-questions`.
  - `TEST_MODE=true` (`.env`, default on) caps a fresh scrape to ~5
    hand-picked non-audio documents via `src/test_mode.py`, so a full
    pipeline run from the UI finishes in about a minute instead of 20+.
    Verified end-to-end via the API: all 10 stages reached `done` on a
    real run.
  - One required refactor to enable this: `src/ingestion/upload_documents.py`
    split into `run()` (core logic, callable directly) + a thin `main()`
    CLI wrapper — its old `main()` parsed `sys.argv` directly, which would
    have broken when called as a plain import from the backend process
    (picking up uvicorn's own argv instead). Verified the CLI path
    (`python -m src.ingestion.upload_documents`) still works identically
    after the split.
  - Found and fixed a real bug during this work: `src/test_mode.py`'s
    `is_test_mode()` initially read `os.environ` directly instead of the
    `aws_config.load_env()` dict every other config read in this project
    uses — since `.env` is never loaded into the actual process
    environment (by design, see `aws_config.py`), `TEST_MODE=true` in
    `.env` was silently invisible until fixed.
  - Frontend (`frontend/app/page.tsx` pipeline dashboard,
    `frontend/app/chat/page.tsx` chat, `frontend/lib/api.ts` fetch
    helpers): builds cleanly (`npm run build`, no TypeScript errors), both
    pages confirmed server-rendering correctly, CORS confirmed working
    between `localhost:3000` and the backend on `:8000`. **Not** verified:
    actual click-through browser interaction (no browser-automation tool
    available this session) — worth clicking through once yourself,
    especially the "Add URL" / "Run Pipeline" flow and the sample-question
    chips on the Chat page.
  - The Streamlit app (`app.py`) is untouched and still works as a
    fallback per the user's explicit request.
- **Phase E is now also done** (Tasks 16-17), per explicit user request:
  - Task 16: `compare_documents()` + `list_comparable_documents()` +
    `suggest_comparison_pair()` in `src/rag.py` — loads each of two named
    documents' full chunk set directly from `data/chunks.json` (not a
    similarity search — deliberately different from `answer_question()`,
    since we already know exactly which two documents to compare) and
    runs the comparison prompt from `docs/4_PROMPT_SPEC.md` §2. Verified
    with the real example the whole project was built around — RFP Rules
    (doc_00002) vs. its own Addendum (doc_00001) — and the output was
    genuinely good: it correctly recognized the Addendum is a
    *supplement*, not a revision (document A explicitly says an Addendum
    "will be issued" for each solicitation), rather than forcing a false
    Additions/Removals narrative. Exposed via `GET /api/documents` +
    `POST /api/compare` (backend) and a "Compare Documents" control in
    **both** UIs — Next.js chat page (dropdowns + button, result appended
    to the same message thread) and Streamlit (`st.expander`, same
    thread). Also added `react-markdown` to the Next.js chat so both
    regular answers and comparison output actually render as formatted
    markdown instead of raw `**`/`#` text.
  - Task 17: `src/processing/detect_changes.py` — re-scrapes, diffs the
    new file list against the previous run's manifest (added/removed/
    date-changed), and prints how this would become a daily EventBridge +
    Lambda job in production. Verified for real: first run's diff showed
    26 "new" files, which was correctly traced to the *last saved
    manifest* being the `TEST_MODE`-filtered 5-doc set from earlier
    testing, not an actual site change; a second run against the
    restored full 31-link baseline correctly showed "no changes." Always
    ignores `TEST_MODE` (it needs the real file list, not a fast dev
    subset).
- **Blocked right now:** Phase F validation (Tasks 18-20 — run the 5-10
  test questions from `docs/4_PROMPT_SPEC.md` §5, confirm citations,
  confirm no hallucination) could not be completed this round — the
  `.env` `AWS_SESSION_TOKEN` expired mid-session (`ExpiredTokenException`
  calling Bedrock). This blocks **all** live AWS calls right now (chat,
  compare, embed, etc. — not just validation). Refresh the credentials in
  `.env` (re-run whatever SSO/credential-export step originally produced
  them) and re-run `python -m src.rag` or the validation question set to
  finish Tasks 18-20.
  - **Real bug found + fixed while debugging this**: the frontend was
    reporting a generic "NetworkError when attempting to fetch resource"
    instead of the actual AWS error. Root cause: an unhandled exception in
    a FastAPI route is caught by Starlette's `ServerErrorMiddleware`,
    which sits *outside* `CORSMiddleware` — so the resulting 500 has no
    `Access-Control-Allow-Origin` header, and the browser blocks the
    response from JS entirely, surfacing as a network error rather than
    the real 500. Fixed in `backend/main.py` with explicit
    `@app.exception_handler` registrations for `ClientError`,
    `NoCredentialsError`, and a catch-all `Exception` — these run inside
    the normal middleware stack, so CORS headers are attached correctly.
    Verified directly: `/api/chat` with the still-expired token now
    returns a proper `503` with `Access-Control-Allow-Origin` present and
    a clear, actionable `detail` message (tells you which `.env` vars to
    refresh) instead of an opaque network failure. This fix is
    independent of the token refresh above — it makes *any* backend
    error surface clearly to the UI from now on, not just this one.
- **Settings page added** (`frontend/app/settings/page.tsx` +
  `GET`/`POST /api/settings` in `backend/main.py`): set AWS region/
  credentials, S3 bucket/index names, source URL, and `TEST_MODE` from the
  browser. Writes straight to `.env` via a new `update_env_file()` helper
  in `src/aws_config.py` (preserves comments/formatting, updates in place
  or appends). Secret fields never round-trip back to the page — `GET`
  only returns a SET/NOT SET boolean per credential — and leaving a secret
  field blank on save keeps the existing value. Verified end-to-end:
  round-tripped a real settings change and confirmed `.env`'s comments and
  every other value were untouched. Takes effect on the *next* request,
  no backend restart, since `load_env()` already re-reads `.env` fresh on
  every call (no caching) — this also means an earlier status note here
  claiming a restart was needed for `.env` changes was wrong; fixed.
- **Pushed to GitHub**: `https://github.com/paresh-p-crest/betm-document-intelligence`
  (branch `main`). `.env` and `.claude/settings.local.json` confirmed
  excluded before pushing (scanned the rest of the tree for stray AWS
  keys first — none found). **The repo is public** — `reference/BETM
  Proposal for POC.docx.pdf` (the client's proposal) is now publicly
  visible on GitHub; flagged to the user, not yet resolved either way
  (make the repo private, or strip that file from history, are the two
  options if it needs to come down).
  `frontend/lib/api.ts`'s backend URL is now configurable via
  `NEXT_PUBLIC_API_BASE_URL` (was hardcoded to `localhost:8000`, which
  would've silently broken the moment frontend/backend are hosted
  separately) — see `.env.example` and `docs/8_RUN_GUIDE.md`'s new
  "Deploying to a free host" section (Vercel for frontend, Render/Railway
  for backend; Replit specifically not recommended for the backend —
  `backend/pipeline.py`'s in-memory run-tracking + local
  `pipeline_status.json` file don't survive an ephemeral/recycled
  instance, which free serverless-style hosts are more likely to do).
- **Deployed to Railway (backend) + Vercel (frontend) — hit and fixed two
  real config bugs, both root-caused by direct code inspection:**
  1. CORS: `allow_origins` in `backend/main.py` was hardcoded to
     `http://localhost:3000` — the deployed Vercel origin was never in the
     allow-list, so the browser blocked every request from the live
     frontend. Fixed: it now reads `ALLOWED_ORIGINS` (comma-separated)
     through `load_env()`, defaulting to `http://localhost:3000` so local
     dev needs no config change. **Railway needs
     `ALLOWED_ORIGINS=<your vercel URL>` set in its Variables tab.**
  2. Config loading: `src/aws_config.py`'s `load_env()` read **only** a
     literal `.env` file — correct for local dev, but `.env` is gitignored
     and never deployed, so on Railway (no `.env` file at all) every AWS
     credential/bucket/index var was silently empty regardless of what was
     set in Railway's Variables tab. Fixed: `load_env()` now falls back to
     real `os.environ` for any key the file doesn't provide — `.env` still
     wins when present (verified: local behavior and the original
     anti-shadowing guarantee are both unchanged), so this only actually
     activates on a host with no `.env` file. Verified both paths directly
     (local default, and a simulated no-`.env` / env-vars-only run).
  - Both fixes verified locally before pushing; Railway/Vercel still need
    the actual env vars set (see `docs/8_RUN_GUIDE.md`) and a redeploy.
- Known issues / blockers: none blocking the demo beyond the expired
  token above. Things worth remembering:
  - Retrieval is plain top-5 vector search, no re-ranking/hybrid search —
    a comparison-style question can miss a relevant document if it's not
    in the top 5 (seen for real during Task 14 testing). The system
    correctly says "not enough information" rather than hallucinating in
    that case, which satisfies the hard rule, but it's worth knowing this
    is a retrieval-recall limitation, not a citation-accuracy one, if a
    question seems to get an incomplete answer Monday.
  - Never infer duplicate-vs-distinct from filenames (confirmed real: the
    live site appends what looks like a CMS revision counter on re-upload,
    e.g. `P1 Inserts_DS9.zip`, `...MAR 20261.docx`) — only the content hash
    decides.
  - OCR (Textract) and PPTX/XLSX/CSV extraction paths are implemented but
    not yet exercised against a real file of that kind — re-verify if/when
    one actually shows up on a re-scrape.
  - Claude model IDs for the newer Anthropic models on Bedrock need an
    inference profile ID (e.g. `us.anthropic.claude-sonnet-4-5-...`), not
    the bare `anthropic.claude-sonnet-4-5-...` model ID — that's what
    `CHAT_MODEL_ID` in `src/rag.py` uses.
  - The backend runs a single global pipeline at a time (`backend/
    pipeline.py`'s `_running` flag) — clicking "Run Pipeline" twice
    concurrently returns a 409, it doesn't queue or run in parallel. Fine
    for a solo demo, not for multiple simultaneous users.

## Samples
Real sample files (representative of what's on the live site) are in
`samples/` — use these to test extraction/chunking logic before running
against the live scrape.
