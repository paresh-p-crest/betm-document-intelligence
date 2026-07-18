# PRD — BETM Document Intelligence Assistant (POC Demo)

## 1. Purpose
Boston Energy Trading & Marketing (BETM) needs an AI assistant that can answer
natural-language questions about utility/ISO auction documents (from the PECO
procurement site), with every answer backed by a citation to the source
document. This PRD covers the **fast internal demo** (this weekend/Monday),
which is a small, real slice of the full 5-week POC already scoped in the
NuVista proposal.

## 2. Problem
BETM analysts manually read large volumes of auction documents to research
market changes and support trading decisions. This is slow, inconsistent, and
has no automated way to detect when a document changes or to compare
releases across time periods. AI tools they've tried before aren't trusted
because answers aren't traceable to a source.

## 3. Goal (for this demo)
Prove — with real BETM-relevant documents, not toy data — that we can:
1. Automatically pull documents from the PECO procurement site
2. Answer natural-language questions about them
3. Always cite the source document (and ideally page/section)
4. Compare two documents/time periods and summarize differences

## 4. In Scope (Demo)
- Documents from the **current solicitation page only** (~30 top-level
  downloads across 4 sections — RFP Documents, Credit Instruments, Bidder
  Information Webcast, Digital Signature Info — expanding to 60+ individual
  documents once ZIP archives are recursively unzipped; formats: PDF, DOCX,
  ZIP, and one M4A audio file)
- One working chat interface (simple web UI is fine)
- Citation-backed Q&A
- One comparison example (e.g., RFP Rules vs. its Addendum)
- Real AWS services: S3, S3 Vectors, Bedrock (Claude + Titan Embeddings)

## 5. Out of Scope (Demo — deferred to real 5-week POC)
- Full site crawl + archive (past solicitations)
- Scheduled/automated daily change detection
- Role-based access control, audit logging
- Multi-turn persistent memory across sessions
- Snowflake, multi-agent orchestration, custom SLMs (Phase 2-4 roadmap items)

## 6. Users
- Internal audience Monday: your manager / delivery team (validating
  feasibility before client conversation)
- End audience (real POC): BETM research analysts

## 7. Success Criteria (Demo)
| Criterion | How we'll show it |
|---|---|
| Retrieval accuracy | Ask 5 prepared questions, answers are correct |
| Citation-backed | Every answer names the source doc (+ page if possible) |
| Minimal hallucination | If answer isn't in the docs, assistant says so — doesn't invent |
| Comparison capability | One live "what changed between X and Y" example |

## 8. Why This Matters
This is a Proof of Concept, not a committed contract — BETM is validating the
idea before greenlighting the full 5-week engagement (see NuVista proposal,
v1.0). A convincing demo materially increases the odds of that next phase.

## 9. Reference
Full scope, architecture, and milestones: see the original BETM POC Proposal
(NuVista AI, June 2026) — this PRD is the fast-path subset of that document.

Source site (documents to be scraped):
- Current documents page (demo scope): https://www.pecoprocurement.com/index.cfm?s=supplierInformation&p=documents
- Archives index (out of demo scope): https://www.pecoprocurement.com/index.cfm?s=background&p=archives
