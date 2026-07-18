# Architecture — Demo Scale

Since you already have AWS access, build the real architecture at small
scale rather than faking it — it's more credible and directly reusable for
the actual 5-week POC.

| Layer | Service | Demo-scale note |
|---|---|---|
| Storage | Amazon S3 | One bucket, raw files + extracted text (config via env vars — see `.env.example`) |
| Extraction/Chunking | AWS Lambda (Python) | Simple script is fine; run manually, not scheduled yet |
| OCR (scanned/image PDFs) | Amazon Textract | Purpose-built for document text/form extraction — not Rekognition, which is for image/video labels and isn't the right tool here |
| Audio/Video Transcription | Amazon Transcribe | Needed for MP3/M4A/Windows Media files; runs before chunking, separate branch from document extraction |
| Embeddings | Amazon Bedrock — Titan Embeddings | Standard, no changes needed at small scale |
| Vector store | Amazon S3 Vectors | No cluster to provision — OpenSearch access in the sandbox isn't confirmed, and S3 Vectors fits the POC timeline better. Bucket/index names via env vars. Note: the full 5-week proposal calls for evaluating OpenSearch specifically across retrieval accuracy/latency/cost/scalability — revisit that evaluation if the engagement is greenlit; this demo substitutes S3 Vectors purely for expediency |
| Chat / generation | Amazon Bedrock — Claude | Use Claude via Bedrock exactly as the real POC would |
| Orchestration | A simple Python script or small FastAPI app | No need for Step Functions / full agent orchestration yet |
| UI | Basic chat web page (or even a notebook-style interface) | Doesn't need to be polished — functional and clear is enough for Monday |
| Scheduling (change detection) | Amazon EventBridge + Lambda | Can be described/shown as "would run daily" without necessarily being live for the demo |

## What to explicitly skip for the demo (and say so out loud Monday)
- IAM role-based access control / audit logging — mention as "planned for
  Milestone 3-5," don't build now
- Full multi-cloud portability testing — not relevant to proving the concept
- Persistent multi-session memory — one working session is enough to prove
  the pattern

## One key credibility point for Monday
Since this demo actually runs on Bedrock + S3 Vectors (not a local
toy stack), you can honestly say: "this isn't a mockup — it's the real
architecture from the proposal, just scoped down to a handful of documents."
That's a stronger position than a fully local/offline demo.
