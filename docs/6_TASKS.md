# Build Task List — feed these to Codex/Claude Code/Cursor ONE AT A TIME

Point the tool at the relevant doc (PRD / DATA_FLOW / DATA_MODEL /
PROMPT_SPEC / ARCHITECTURE) when giving each task, rather than re-explaining
context every time.

## Phase A — Ingestion
- [x] 1. Write a script to fetch the PECO Documents page HTML and extract
      all file links — see DATA_FLOW.md step 1. Filter by the file-serving
      path prefix rather than a fixed extension allowlist (the live page
      includes `.m4a` alongside pdf/docx/zip, and extensions shouldn't be
      hardcoded/assumed — consistent with Task 8's "detect by content, don't
      trust extension alone")
- [x] 2. Download each linked file and upload to an S3 bucket
- [x] 3. Record basic metadata per file (filename, source URL, date) per
      the Document Record schema in DATA_MODEL.md

## Phase B — Processing
- [x] 4. Compute a content hash per downloaded file; skip re-processing
      files whose hash matches an already-ingested document (link as
      alias_filenames instead) — confirmed real issue in sample files
- [x] 5. Extract text from PDFs (OCR fallback via Amazon Textract for
      scanned/image pages — not Rekognition), DOCX, and PPTX files
      (slide number = citation unit for PPTX)
- [x] 6. Convert XLSX/CSV files into readable row-by-row text
- [x] 7. Recursively unzip and walk **all subfolders** (confirmed 2+ levels
      deep in real samples), routing each file through the matching branch
      above
- [x] 8. Transcribe MP3/M4A/Windows Media files via Amazon Transcribe
      (timestamp range = citation unit for these; note the source site
      inconsistently labels this format as m4a on the live page vs mp4 on
      archive pages — detect by content, don't trust extension alone)
- [x] 9. Chunk all extracted/transcribed text (~500-800 tokens, with
      overlap), attaching metadata per the updated Chunk Record schema in
      DATA_MODEL.md (citation_unit_type, citation_unit_value,
      section_heading)

## Phase C — Embedding & Storage
- [x] 10. Set up an S3 Vectors bucket + vector index using the
       configuration in DATA_MODEL.md
- [x] 11. Generate embeddings for each chunk via Bedrock Titan Embeddings
- [x] 12. Write chunk + embedding + metadata into S3 Vectors

## Phase D — Retrieval & Chat
- [x] 13. Build a retrieval function: embed the user question, query
       S3 Vectors for top-K similar chunks
- [x] 14. Wire retrieved chunks into the RAG system prompt (PROMPT_SPEC.md
       section 1) and call Claude via Bedrock
- [x] 15. Build a minimal chat UI (input box + answer + citation display)
       per docs/7_UI_DESIGN.md

## Phase E — Comparison & Change Detection (lighter, stub is OK)
- [x] 16. Build one comparison example using the comparison prompt
       (PROMPT_SPEC.md section 2) — e.g. RFP Rules vs. its Addendum
- [x] 17. Manually re-run the scrape once, diff the file list against the
       first run, and describe (in chat, not necessarily live) how a daily
       EventBridge trigger would automate this in production

## Phase F — Validation (do this before showing anyone)
- [ ] 18. Run the 5-10 test questions from PROMPT_SPEC.md section 5,
       including at least one question about the audio webcast transcript
- [ ] 19. Confirm every answer has a correct citation
- [ ] 20. Confirm at least one "not enough information" case doesn't
       hallucinate

## Phase G — Monday Prep
- [ ] 21. One-paragraph summary: what we understood from Manoj's feedback
       (Phase 1 priority) — see PRD.md section 9
- [ ] 22. Live or recorded demo walkthrough
- [ ] 23. One-page mapping: "this demo → the 5 real milestones" so it's
       clear this is fast validation, not the final build
